# Data Mapping Plan — AI Incentive Calculator

**Date:** Feb 26, 2026
**Scope:** Wire the two newly-uploaded raw files into the existing incentive infrastructure, then layer an AI-driven rule engine on top.

---

## 1. What already exists in the codebase (NOT to rebuild)

The previous architect already shipped a complete deterministic incentive system. We will **EXTEND, not replace** it.

| Asset | Location | What it does |
|---|---|---|
| `sales_transactions` collection | MongoDB | Per-bill line items (billNo, storeId, promoterId, sku, brand, category, qty, salesValue, mop1, mop3) |
| `incentive_rules` collection | MongoDB | Rule defs — per_unit / slab, flat / percent, price gates (at_mop1, mop1_less_pct, at_mop3, mop3_less_pct), validFrom/To, applicableTo (promoter / store_manager) |
| `promoter_monthly_incentives` | MongoDB | Per-promoter-per-month aggregates with categoryBreakdown, totalIncentive, manualAdjustment, finalAmount, status (Projected/Approved/Locked) |
| `routes/incentive.py` (615L) | Backend | SAP push, manual Excel upload, rule CRUD, calc engine (`recalculate_month_incentives`), head approval / lock / manual adjustment, role-specific views (promoter/manager/head/admin) |

**Current usage**: only 5 rules + 1 sample sales row + 1 sample incentive. The system is built but unused with real data.

---

## 2. Source File A — `/tmp/sale_mar_apr.xlsx` (14 MB)

**Type:** Per-line invoice transactions — THE primary input for incentive calculation.

| Sheet | Rows | Columns |
|---|---|---|
| MAR | 35,676 | 28 |
| APR | 51,816 | 27 |

### Column mapping → existing `sales_transactions` schema

| New Excel column | Maps to existing field | Notes |
|---|---|---|
| `InvNo` | `billNo` | Direct rename |
| `InvDate` | `billDate` | Direct, store as `YYYY-MM-DD` string |
| `Branch` | `storeId` | 2-char store code — needs lookup against `stores.storeId` |
| `BranchName` | (info) | "AGRA (CROSS ROAD MALL)" — store name for fallback / store seeding |
| `CustomerGroup` | (new) `customerGroup` | "Customers" / "TRADE RECEIVABLES - SOLAR CUSTOMER" — useful for excluding solar customers from incentive |
| `CusCode` | (new) `customerCode` | C115349 |
| `CusName` | (new) `customerName` | For audit / receipts only |
| `Brand` | `brand` | Direct |
| `ItemGroup` | `category` | COOLING PRODUCTS / HOME APPLIANCES / etc. (13 unique values) |
| `Itemcode` | `sku` | Direct rename — VP0008713 etc. |
| `Dscription` | (new) `itemDescription` | Free-text SKU description |
| `ProdDesc` | (new) `productDesc` | "AIR CONDITIONER" / "REFRIGERATOR" — finer-grained category |
| `CharDesc` | (new) `productSubDesc` | "INVERTER SPLIT AC" / "SBS" — useful for incentive rules that target sub-cat |
| `Capacity` | (new) `capacity` | "1.3T TO 1.7T" — important for AC incentive slabs |
| `Specification` | (new) `specification` | INVERTER INDOOR / OUTDOOR UNIT |
| `EOL` | (new) `eol` | E/N/P → important: EOL items typically get higher incentive (clear stock) |
| `Quantity` | `quantity` | Negative for returns |
| `TaxableValue` | (new) `taxableValue` | Pre-GST |
| `Sales Value` | `salesValue` | Sales total incl. GST — what we calculate incentive on |
| `VSP Price` / `VSPPrice` | (new) `vspPrice` | List/MRP price |
| `MOP2 Price` / `MOP2Price` | (new) `mop2Price` | New MOP tier |
| `MOP3 Price` / `MOP3Price` | `mop3` | EXISTING — direct ✅ |
| `MOP4 Price` / `MOP4Price` | (new) `mop4Price` | New MOP tier |
| `MOP6 Price` / `MOP6Price` | (new) `mop6Price` | Lowest MOP — useful for "qualifies if sold at MOP6 or higher" rules |
| `Type` | (derived) `billStatus` | "Sales" → Active, else Cancelled |
| `SlpName` | (new) `salespersonName` | "VIKAS KUMAR-100500588" — name dash brand-suffix |
| `Remarks` (MAR) / `SlpCode` (APR) | `promoterId` | **THE KEY** — login code (`ADVPS06`), needs lookup against `users.email` prefix |

### CRITICAL: MAR vs APR have minor schema drift
- **MAR**: uses `MOP6Price %` + `MOP6Price` columns; promoter code lives in **`Remarks`**.
- **APR**: drops `MOP6Price %`, has explicit **`SlpCode`** column.
- Ingester must normalise both into one consistent shape.

### Excel value distributions

| Metric | Value |
|---|---|
| Unique branches | **67** (AD, AG, AU, B4, BB, BC, BL, …) |
| Unique brands | **70** (VOLTAS, HAIER, REALME, SAMSUNG, LG, WHIRLPOOL, …) |
| Unique categories (ItemGroup) | **13** (COOLING PRODUCTS 40,415 rows top) |
| Unique promoter login codes | **504** (e.g., ADVPS06, A5VPS03, B4SMS01) |

### 🚨 PRODUCTION-DB GAPS (preview only — production may differ)

| Check | Preview DB | Sales File | Action |
|---|---|---|---|
| Stores | 3 | 67 branches | **Bulk-create stores** from `Branch` + `BranchName` (OR confirm prod has them) |
| Promoters | 308 (mostly test) | 504 codes | **Bulk-create promoter users** OR resolve at runtime |
| Brands | n/a | 70 | Add brand list to a config; tie to `Brand Cat.` sheet from File B |
| Categories | n/a | 13 | Direct enum |

### Code-pattern observations
- `ADVPS06` / `B4VPS11` — standard pattern `[BRANCH_PREFIX]VPS[N]` (Retail Promoter)
- `ADSMS01` / `B4SMS01` — `SMS` variant — Mobile Salesperson?
- `A5VPS03` / `G2VPS01` — branches starting with a digit (Aligarh, Gorakhpur split codes)
- `100500588` (in SlpName "VIKAS KUMAR-100500588") — appears once, looks like SAP emp ID, not a promoter login

---

## 3. Source File B — `/tmp/store_performance.xlsb` (33 MB)

**Type:** Auxiliary / reporting — store-level targets and brand profitability.

| Sheet | Rows | Use case |
|---|---|---|
| `Report` | 64 stores × 105 cols | Store-level H-1 targets vs achievement, GP%, per-category breakdown (CEHA, Mobile, Solar, EW, AV, Cooling, HA, KHA), brand-profitability bands. Useful for **admin dashboards & target visibility** — NOT for incentive calc directly. |
| `2026 Sale & GP Raw` | 149,610 rows | 2026 calendar-year sales with GP%, brand profitability classification. Largely duplicates Sales File but with GP context. **Useful for showing GP-aware analytics** to admins. |
| `Stock` | 35,893 rows | Per-store-per-item stock + bin location. Could power "stock-aware incentive" (incentive only if stock-on-hand > 0). |
| `2025 Raw` | 204,515 rows | Last-year sales — for YoY comparison in dashboards. Not for incentive calc. |
| **`Brand Cat.`** | 36 rows | **🌟 Brand → Profitability classification** (High / Low / Other Profit Brands). **DIRECTLY drives incentive rule slabs.** |
| `Link` | 51 rows | Google Sheets links per store — operational ref only. |

### Key takeaways from File B
1. **`Brand Cat.` sheet** is the most actionable artifact — it gives a clean brand → profit-band lookup for ALL 36 SAP brands. We'll persist this as a `brand_profitability` collection so incentive rules can reference "High Profit Brands" as a shorthand.
2. **`Report` sheet** is a mega-pivot best left as a periodic dashboard import (not for live calc).
3. **`Stock` sheet** could later inform "do not pay incentive if zero stock on day-1 of month" — phase 2.
4. **`2025 Raw`** is reference data for YoY trend cards — phase 2.

---

## 4. Recommended ingestion architecture

```
┌─────────────────────────────────────────────────────────┐
│ /api/incharge/sales/upload                              │
│   • Accept sale_mar_apr.xlsx (or any month)             │
│   • Auto-detect sheets (MAR/APR/etc) → loop each        │
│   • Normalise MAR vs APR column drift                   │
│   • Resolve promoter login → users.id                   │
│   • Resolve Branch → stores.storeId                     │
│   • Upsert into sales_transactions (keyed by InvNo+SKU) │
│   • Per-row error report (unknown promoter/store)       │
│   • Auto-trigger recalculate_month_incentives           │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│ /api/admin/incentive/brand-profitability/upload         │
│   • Accept Store Performance .xlsb (Brand Cat. sheet)   │
│   • Upsert brand_profitability collection               │
│   • Use as a "tag" in incentive rules (matchBrandBand)  │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│ /api/admin/incentive/rules-from-ppt   (PHASE 3)         │
│   • Accept PPT / PDF / plain-text upload                │
│   • GPT-5.2 extracts structured rules → IncentiveRule[] │
│   • Admin previews, edits, saves                        │
│   • Triggers recalculate                                │
└─────────────────────────────────────────────────────────┘
```

---

## 5. Schema additions (minimal)

### `sales_transactions` (add fields, don't break existing)
```
+ customerGroup: str        (for excluding "TRADE RECEIVABLES - SOLAR" rows)
+ customerCode, customerName: str
+ itemDescription, productDesc, productSubDesc: str
+ capacity, specification: str
+ eol: str                  ('E', 'N', 'P')
+ taxableValue: float
+ vspPrice, mop2, mop4, mop6: float
+ salespersonName: str
+ promoterLoginCode: str    (e.g., 'ADVPS06' — for audit trail even if promoterId resolved)
+ branchCode: str           (raw 'AD' — for audit trail)
+ uploadBatchId: str
+ source: 'sale_excel_upload' | 'sap_push' | 'manual_upload'
```

### New collection `brand_profitability`
```
{ brand: 'HAIER', band: 'High Profit Brands', source: 'erp' | 'sap', updatedAt }
```

### `incentive_rules` — small additive enhancements
```
+ brandBand: 'High Profit Brands' | 'Low Profit Brands' | 'Other Brands' | null
   (matches via brand_profitability lookup → bulk apply rule to a band)
+ minMop: 'mop2' | 'mop3' | 'mop4' | 'mop6' | null
   (qualifies only if unit price >= the chosen MOP)
+ excludeEol: bool
+ excludeCustomerGroups: [str]  (default: ['TRADE RECEIVABLES - SOLAR CUSTOMER'])
```

---

## 6. Risks & open questions

1. **Promoter master sync** — preview DB doesn't have the 504 real promoters. Two options:
   - **(A) Lazy lookup** — at upload time, if a login code is unknown, log a row error; admin runs a "Create missing promoters" wizard.
   - **(B) Eager bulk-create** — when an Excel is uploaded, auto-create promoter users with default password + linked storeId from the Branch column.
2. **Store master sync** — same issue with the 67 branches. Probably **production has them already**; need user to confirm.
3. **`-No Sales Employee`** rows — File A has ~600+ SlpName values starting with `-No Sales Employee`. These should be EXCLUDED from incentive calc.
4. **Returns** — `Quantity` can be negative (returns). The calc engine must net these out per promoter-bill correctly. The existing engine treats returns as positive in `qualifiedQty` because it filters on `billStatus != 'Cancelled'`. We'll add a `Type == 'Sales'` filter (vs 'CN'/'Return').
5. **Sub-category rules** — the new `ProdDesc` (AC / Refrigerator) + `CharDesc` (INVERTER SPLIT / SBS) + `Capacity` (1.3T-1.7T) enable much finer rules than the current `category` cascade. Should we extend the rule matcher to optionally key on these?
6. **`OLD EXCHANGE STOCK` / `DUMMIES` / `Gift & Accessories`** — should be auto-excluded from incentive calc.

---

## 7. Proposed delivery order

1. **(this step — analytical, done)** Data mapping. ✅
2. **Step 2** — Backend ingestion: `/api/incharge/sales/upload`, normalize MAR/APR, resolve login→userId, upsert `sales_transactions` + brand profitability. Per-row error report.
3. **Step 3** — Frontend: New "Sales Data" tab on Incharge / Admin dashboard. Drag-drop upload, batch progress, error table, ingested-snapshot view (top brands, stores, promoters, totals).
4. **Step 4** — Brand Profitability ingest (smaller file, separate flow).
5. **Step 5** — AI Rule Engine: upload PPT/PDF/text → GPT-5.2 → structured rules → preview + save.
6. **Step 6** — Tie new rules to existing `recalculate_month_incentives` (extend the engine for the new fields above: brandBand, minMop, customerGroup exclusion).
7. **Step 7** — Push computed incentives directly into `promoter_payouts` (uses the user's already-built PayMe → Manager → Accounts → Paid pipeline).
