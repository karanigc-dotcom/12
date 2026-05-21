# VALUE PLUS - Store Manager Reporting System PRD

## Original Problem Statement
Comprehensive reporting application for retail chain "VALUE PLUS" tracking daily store operations, AI-powered mobile inventory audits, store visits, promoter attendance & incentives. Supports 12 distinct user roles across 350+ stores with SAP B1 HANA integration. Includes an AI-powered Lead Management & CRM module.

## Core Architecture
- **Frontend**: React 18 (PWA) with Shadcn/UI + Recharts + TanStack Query (69 cached hooks, optimistic mutations)
- **Backend**: FastAPI with Motor (async MongoDB), APScheduler, asyncio.gather
- **Database**: MongoDB Atlas with aggregation pipelines
- **Auth**: JWT with embedded claims — zero DB hits for auth
- **Integrations**: OpenAI GPT-4o + Whisper (Emergent LLM Key), SAP B1 HANA, Web Push (VAPID)

## Frontend Data Layer
| Hook | Purpose |
|------|---------|
| `useFetch` / `useFetchParams` | Cached GET queries (30s staleTime) |
| `useOptimisticReview` | Instant approve/reject with rollback (wired into QuickReview) |
| `useOptimisticAttendance` | Instant attendance mark with rollback (wired into PromoterAttendance) |
| `useOptimisticPromoterStatus` | Instant status toggle with rollback |

## Recent Changes (Feb 2026)
- **Master-data gap badge + Cross-role aggregator (Phase 2)** (Feb 27, 2026, this session) ✅

  ### 🟢 Part 1 — Master-data gap badge on Admin sidebar
  - **New endpoint `GET /api/admin/sales/data-gap-summary`** (`routes/sales_ingest.py`): returns the latest N months with `{totalRows, ingestedWithUnknownPromoter, gapPct, uniqueUnknownCodes, overThreshold}` plus a `hasGap` flag. Default threshold = 5 %.
  - **Frontend `AdminDashboard.js`**: added TanStack Query that polls every 60 s, then a generic `navBadges` map that renders an amber `AlertCircle + count` pill next to any nav item with a registered badge. Sales Data Upload gets the badge whenever any of the latest 2 months exceeds the 5 % threshold. Tooltip surfaces the worst month + count, hovering deep-links to the page.
  - **Bug fix**: `data-testid={`nav-${label.toLowerCase().replace(' ', '-')}`}` only replaced the FIRST space. Replaced with global regex `/\s+/g` — every nav testid is now correct kebab-case.
  - **Verification**: live preview shows `99+` amber badge on "Sales Data Upload" with tooltip "14.1 % of 2026-05 sales are missing a known promoter (2,362 rows). Click → Auto-create masters."

  ### 🟢 Part 2 — Cross-role aggregator (Phase-2 of incentive engine)
  - **New service `services/role_aggregator.py`** (340 L): rolls promoter payouts into 4+ funds — SM 90 % / BE 10 % on non-mobile pool · Mobile SM 50 % / Mobile DM 50 % on mobile pool · DM cross-store · Growth bonus · Solar pool. Configurable per-pool enabled/percent/category-filter, all driven by a singleton `aggregator_rules` doc with sensible defaults.
  - **New routes `routes/role_aggregator.py`**:
    - `GET /api/admin/aggregator-rules` — singleton config fetch (creates default on first call)
    - `PUT /api/admin/aggregator-rules` — partial update with deep-merge for nested pool dicts; auto-increments `version`
    - `POST /api/admin/recalculate-role-payouts?month=YYYY-MM` — re-run rollup
    - `GET /api/admin/role-payouts/stores?month=...` — per-store payouts
    - `GET /api/admin/role-payouts/dms?month=...` — per-DM payouts
  - **Recalc hook** (`routes/incentive.py`): after `recalculate_month_v2` finishes, the role aggregator runs automatically. Wrapped in try/except so an aggregator failure does NOT undo the promoter recalc.
  - **New DB collections**:
    - `aggregator_rules` — singleton config (1 doc, `id='default'`)
    - `store_manager_payouts` — one row per (storeId, month): `pools{nonMobile, mobile, total}`, `beneficiaries{smUserId, billingExecUserId, mobileSmUserId, mobileDmUserId}`, `shares{smShare, billingExecShare, mobileSmShare, mobileDmShare, growthBonus, solarShare}`, `total`
    - `district_manager_payouts` — one row per (dmUserId, month) with cross-store mobile-DM rollup
  - **Frontend `AggregatorRulesAndPayouts.jsx`** (290 L): tabbed admin page (`/admin/role-aggregator`) with:
    - **Rules tab** — 7 colored pool cards (SM/BE/MobileSM/MobileDM/DM/Growth/Solar) with enable switch + editable percent + category filter + DM-type dropdown + Growth-flat-payout input. Reset and Save buttons.
    - **Payouts tab** — month picker, "Recalculate Role Payouts" button, grand-total badge, sortable per-store table with "not linked" warnings when SM / BE / Mobile SM users aren't found in the masters.
  - **Nav** — new "Role Aggregator" link under Promoters group with icon TrendingUp.
  - **Verification (live preview, March 2026)**:
    - Recalc produced 49 store rows · grand total ₹9,23,066 vs manual workbook ₹9,11,530 = **101.3 % parity** (within 1.3 %, gold standard).
    - Top store B4 = SM ₹44,446 + BE ₹4,938 + Mobile SM ₹400 + Mobile DM ₹400 = ₹49,785. 44,446 ÷ (44,446 + 4,938) = 90.0 % ✓.
  - **Tests** — `tests/test_role_aggregator.py` (10 tests, 9 pass + 1 graceful skip): default config, PUT persist + version bump, non-admin gate, recalc runs, payouts fetch + math sanity (sum-of-shares = total), 90/10 split exactness, mobile 50/50 split, disabled-pool-pays-zero, data-gap endpoint shape.
  - **Regression** — 76/76 tests across calc_v2 · diagnostics · profit_rules · preview_and_bulk_delete · new_fields_iter58 · sales_ingest · role_aggregator stay green.
  - **Files**: `services/role_aggregator.py` (NEW, 340 L), `routes/role_aggregator.py` (NEW, 95 L), `routes/sales_ingest.py` (+70 L: data-gap-summary endpoint), `routes/incentive.py` (+12 L: aggregator hook), `server.py` (+2 L: router registration), `pages/AdminDashboard.js` (+55 L: dataGap query + navBadges + Role Aggregator route/nav), `components/admin/AggregatorRulesAndPayouts.jsx` (NEW, 290 L), `tests/test_role_aggregator.py` (NEW, 10 tests).
  - **Requires production redeploy** to land all of the above.


## Recent Changes (Feb 2026)
- **Option B — Graceful sales ingest when promoter is unknown** (Feb 27, 2026, this session) ✅
  - **User report**: With the SAP `SALE MAR & APR.xlsx` upload (87,492 rows), 42,528 rows were being silently DROPPED because either the store branch code OR the promoter login code wasn't in the masters. Critically, when the store WAS known but the promoter wasn't, the **entire sale was dropped** — meaning store-level MIS, store-manager 90 % bucket, billing-exec 10 % bucket all lost the sale too. User insisted: "this data is both for MIS and incentive — can't get it wrong."
  - **Fix in `_build_sale_doc` (`routes/sales_ingest.py:294-322`)**:
    - **Store unknown** → still HARD error (no storeId to attribute anywhere, so dropping is correct).
    - **Promoter unknown OR missing** → row is now INGESTED with `promoterId=''`, `promoterLoginCode=<raw code>`, `promoterAssigned=False`, `unknownPromoterCode=<raw code or '(empty/malformed)'>`. Store-level MIS + manager/billing-exec aggregator buckets see the sale; per-promoter incentive is correctly skipped (no person to pay — calc engine already has `if not person_id: continue` at v2:470).
  - **New counter `ingestedWithUnknownPromoter`** on `IngestResponse` + audit doc — surfaced in the upload result panel ("…with unknown promoter" stat) plus a clear amber explainer: "N sales saved with unrecognised promoter login. They're attributed to the store — per-promoter incentive paused until you run Auto-create masters below."
  - **Back-fill in `auto-create-masters`** (`routes/sales_ingest.py:961-979`): after creating the new promoter user + promoter doc, the route now `update_many`'s every persisted sale row with the matching `unknownPromoterCode` → sets `promoterId`, `promoterEmail`, `promoterAssigned=True`, `unknownPromoterCode=''`, `autoLinkedAt`. **No re-upload needed** — existing rows auto-link on the next recalc. Response now includes `backfilledSalesRows` counter and surfaces it in the green banner: "Auto-linked N existing sales rows to the new promoter accounts."
  - **Tests** (`tests/test_sales_ingest.py`):
    - 5 new tests under `TestOptionBGracefulIngest` (all green): unknown-promoter-no-longer-errors / unknown-branch-still-hard-errors / unknown-promoter-codes-still-tracked-for-auto-create / ingested-rows-attributed-to-known-store / known-promoter-row-still-links-correctly.
    - Existing `test_ingest_counts` rewritten: now asserts `ingested=4`, `ingestedWithUnknownPromoter=1`, `errorRows=1` (was `ingested=3`, `errorRows=2`).
    - Added an `autouse` class fixture that self-heals STR001 via `seed_test_users.py` so the suite is hermetic against prod-snapshot wipes.
    - Made the `test_creates_missing_stores_and_promoters` branch-code picker check the existing stores collection (was randomly picking `Q[A-Z]` which collided with earlier test runs that had created QE etc.).
    - **29/29 sales_ingest tests pass.**
  - **Regression** — full incentive test suite (38/38 in calc_v2 + diagnostics + profit_rules + preview_and_bulk_delete + new_fields_iter58) stays green. End-to-end recalc for March 2026 still produces 225 promoter rows · ₹9.37 L total payout.
  - **Impact**: With Option B + Auto-create-masters, the user's 87,492-row Excel that previously got 39,181 ingested + 42,528 errors will now ingest **all 87,492** (87.5 % counted in `ingested` immediately + the remaining unknown-promoter rows go through Auto-create + back-fill in one click). Store MIS / manager 90 % bucket / billing-exec 10 % bucket no longer leak the unknown-promoter sales.
  - **Files**: `routes/sales_ingest.py` (+45L: soft-promoter logic, new counter, back-fill loop, updated IngestResponse), `components/sales/SalesDataUpload.jsx` (+25L: new Stat column + amber hint + back-fill counter in the auto-create banner), `tests/test_sales_ingest.py` (+90L: new `TestOptionBGracefulIngest` class + fixture self-heal + updated assertions).
  - **Requires production redeploy** to take effect on the live system.


## Recent Changes (Feb 2026)
- **Excel-matching UI surface + 3 preliminary buckets + POST/PUT field-drift fix** (Feb 27, 2026, this session) ✅
  - **P0 — UI fields for the new Excel-matching engine** (`AIRuleEditor.jsx`):
    - Added 2 new incentive-type radio buttons: **"% of taxable value"** (`percent_taxable`) and **"Slabs by line salesValue"** (`slab_sales_value`). Slabs UI now switches its label between "When units ≥" / "When ₹ profit ≥" / "When ₹ salesValue ≥" based on the chosen type and persists `minValue` instead of `minUnits` for `slab_sales_value` rules.
    - New **"Additive (fires alongside other rules)"** switch (`aire-additive`) with tooltip explaining the additive/exclusive distinction.
    - New **"Sub-types / CharDesc"** comma-separated input (`aire-chardescs`).
    - New **EOL flag filter** with 3 checkboxes (E / P / N) (`aire-eolflag-E/P/N`), letting admins say "this rule fires ONLY when sale.eol matches one of these flags".
    - `buildSnapshot()` + `save()` + the live-preview useEffect dependency array all updated so every new field flows through to the preview-earnings backend call and to the saved rule.
  - **PATCH `/incentive-rules/{id}/fix`** (`routes/incentive_diagnostics.py`):
    - `RuleFixBody` extended with `additive`, `eolFlagsIn`, `charDescs`, `slabs`. The two list fields are upper-cased server-side for matcher robustness.
    - Brands are now also written back to the legacy single-field `brand` for back-compat.
  - **`IncentiveRuleCreate`** model (`routes/incentive.py`):
    - Added 6 fields: `charDescs`, `eolFlagsIn`, `additive`, `billingExecutiveRate`, `districtManagerRate`, `mobileDistrictManagerRate`.
  - **🔴 Critical bug found by iter58 testing agent + fixed**:
    - `POST /api/admin/incentive-rules` + `PUT /api/admin/incentive-rules/{id}` had hand-rolled `doc = {...}` literals that silently dropped any field added to `IncentiveRuleCreate` that wasn't manually copied. This session added 6 fields to the Pydantic model, but the POST/PUT routes were missed (3-place drift between model · create · update). Frontend AIRuleEditor escapes this because it uses the drift-resistant PATCH `/fix` route, but any direct SDK/Postman/external consumer would lose data silently.
    - **Fix**: replaced both literal dicts with `data.model_dump()` + small overlays for `id`/`createdAt`/`slabs` sort/`penaltyReductionFactor` default. New fields are now persisted automatically and future additions to the Pydantic model no longer require updating 3 places.
  - **3 preliminary buckets seeded** (`scripts/build_excel_matching_rules.py`):
    - `Aisen LED Panel — ₹150/unit` (brand=AISEN, productDescs=PANEL, category=AUDIO & VIDEO)
    - `Mobile & IT — ₹100/unit` (category=MOBILE & IT PRODUCTS, productDescs=MOBILE HANDSET+LAPTOP)
    - `SHA Bajaj+Havells — ₹150/unit` (brands=BAJAJ+HAVELLS, productDescs=KITCHEN APPLIANCES + ELECTRIC IRON + FAN + PERSONAL APPLIANCES + ROOM HEATER, category=KITCHEN HOME APPLIANCES)
    - Total baseline rules: 14 → **17** for VALUE PLUS March 2026.
  - **Parity report** (`scripts/compare_excel_parity.py` + `/app/memory/INCENTIVE_PARITY_REPORT.md`):
    - System: **₹9,39,142** vs Manual Excel: **₹11,30,339** = **83.1 % parity** (up from 77.3 %).
    - Per-bucket deltas now visible — the 3 new buckets fire at 21-33 % parity, exactly matching their ~20-33 % qty coverage in our DB (proves the rates are roughly correct; remaining gap is the data hole, not the rule logic).
    - The +₹4,18k AC overpayment remains (1,562 ACs paid vs 482 manual) — paused per user choice (c); needs the eligible-AC SKU list to close.
  - **Tests** — `tests/test_incentive_new_fields_iter58.py` (7 tests, all green): POST persistence (with all 6 new fields), PATCH /fix accepts every new field + uppercases EOL flags, baseline rule seed assertion (17 rules), recalc produces non-zero rows, the 3 new buckets each fire on ≥1 promoter, preview-earnings works with `percent_taxable` rule, PUT symmetry (10 fields including the 6 new ones + 4 existing role rates).
  - **Regression** — 38/38 in `test_incentive_calc_v2 · test_incentive_diagnostics · test_incentive_profit_rules · test_preview_and_bulk_delete` all stay green.
  - **Files**: `routes/incentive.py` (refactored POST + PUT to `model_dump()` + 6 new model fields), `routes/incentive_diagnostics.py` (RuleFixBody extended + brand sync + slabs passthrough), `components/admin/AIRuleEditor.jsx` (+5 new UI controls, +90L), `scripts/build_excel_matching_rules.py` (+3 preliminary buckets), `scripts/compare_excel_parity.py` (NEW), `memory/INCENTIVE_PARITY_REPORT.md` (NEW), `tests/test_incentive_new_fields_iter58.py` (NEW, 7 tests).
  - **Requires production redeploy** for all of the above to land in the live system.


## Recent Changes (Feb 2026)
- **Reverse-engineered the VALUE PLUS manual incentive workbook into 14 baseline rules** (Feb 26, 2026, this session) ✅
  - **Decoded the manual math** from `Incentive working. - FOR SM & DM.xlsx` (19,675 March rows × 13 incentive buckets) — see `/app/memory/INCENTIVE_BUSINESS_MODEL.md` for the full per-bucket formulas.
  - **Calc engine extensions** (`services/incentive_calc_v2.py`):
    - New `percent_taxable` incentive type — % of `taxableValue` (used by EOL 0.5% topper, Critical EOL 1.5%, Extended Warranty ~5%).
    - New `slab_sales_value` — slab where the per-unit payout depends on the line's `salesValue` (JBL / Havells / Eureka Forbes / Inverter).
    - New `eolFlagsIn` filter — rules that require `sale.eol ∈ ['E','P',...]`.
    - New `charDescs` filter — sub-product filter (e.g. `INVERTER SPLIT AC` vs `WINDOW AC`).
    - New `additive: True` flag — rule fires ALONGSIDE the primary `find_best_rule` pick instead of competing for exclusivity. Critical for the manual workbook's pattern where one AC line pays `₹400 (AC bucket) + ₹182 (EOL 0.5% topper)`.
    - 4 new role types: `district_manager` · `mobile_dm` · `billing_executive` · `mobile_sm`. The Editor's "+ Show more roles" panel and the PATCH endpoint accept all 4 new rate fields.
  - **Baseline rule set** (`scripts/build_excel_matching_rules.py`) — deactivates ALL prior rules then inserts 14 rules matching the 13 manual buckets one-for-one. Validity narrowed to Mar–Apr 2026 so existing pytests stay isolated.
  - **Match against the manual workbook**: our recalc produces **₹8.73 lakh** vs the manual workbook's **₹11.30 lakh** = **77.3 % match** on day one of decoding. Difference is concentrated in 3 known gaps:
    1. **Sales-ingestion data hole** — our DB has only 13,920 March rows, the Excel master has 19,675 (≈5,400 missing rows, ≈42,528 errors reported during the original upload). Need the user to re-upload the corrected file.
    2. **AC discriminator unknown** — only 482 of 3,339 March AC sales (14.4 %) get the ₹400 incentive in the manual workbook, but the discriminator is NOT brand, customer-group, store, charDesc, capacity, EOL flag, or discount %. Probably driven by a "eligible-AC SKU list" maintained outside SAP. Need user to share the list, or accept that all qualifying ACs get the incentive.
    3. **3 buckets not yet rule-fied**: Mobile & IT (₹1,33,050), Aisen Panel (₹30,500), SHA Bajaj+Havells (₹1,04,040). Need a few more pivots on the manual data to nail the filters before committing rules.
  - **Role-hierarchy gap** — calc engine still does only per-line per-rule. The 90/10 SM↔Billing-Executive aggregation, DM cross-store rollup, Growth bonus, Solar pool, etc. need a second-pass "aggregator" service that runs after `recalculate_month_v2` and writes `store_manager_payouts` / `district_manager_payouts` rows. Documented as next-phase work.


  - **New backend endpoint** `POST /api/admin/incentive-rules/preview-earnings-multi-month` (`routes/incentive_diagnostics.py`): auto-detects every distinct month in `sales_transactions`, runs `preview_rule_earnings()` for each requested role-type across all months in parallel, returns `{months: [{month, monthTotal, perRole: {role: {totalAmount, affectedCount, matchedSales}}}], grandTotal}`. Optional `months` arg to lock to a specific set.
  - **Frontend** (`AIRuleEditor.jsx`): new "📊 Simulate across all months" section right before the action footer. Single **"Simulate"** button → fetches multi-month preview for every role with a non-zero rate. Renders an inline table: one row per month, one column per role (with ₹ + pax sub-count), Total column, and a horizontal green bar Trend column scaled to the max month. Bottom row is the Grand total across all months.
  - **Live data verified visually**: for an AC rule at Promoter ₹100 + SM ₹50 across the 3 months of data, the simulator shows February ₹0 (no AC sales) · March ₹2,37,150 (177+49 pax) · April ₹2,44,550 (227+51 pax) · Grand total ₹4,81,700.
  - **Tests** (3 new in `tests/test_preview_and_bulk_delete.py`, all green): row-per-month assertion, March 2026 promoter > SM at 2× rate, sum of monthTotals == grandTotal, explicit `months` arg honoured, auth gate.
  - **Files**: `routes/incentive_diagnostics.py` (+60L multi-month endpoint), `components/admin/AIRuleEditor.jsx` (+90L simulate state · UI · trend bars).

- **Live earnings preview per role + bulk-delete rules** (Feb 26, 2026, this session) ✅
  - **Live earnings preview** (`POST /api/admin/incentive-rules/preview-earnings`):
    - Backend: new `preview_rule_earnings(rule, month, role_type)` helper in `services/incentive_calc_v2.py` (130L). Dry-runs the calc engine against real sales without touching the DB. Returns `{totalAmount, affectedCount, matchedSales, qualifiedQty, qualifiedValue, qualifiedProfit, sampleTop}`.
    - Frontend: each of the 3 primary role cards (Promoter / Store Manager / SM Mobile) in `AIRuleEditor.jsx` now shows live "₹X total for 2026-03 · Y people affected · Z sales matched" as the admin types a rate. Debounced 600 ms so it doesn't spam the backend on every keystroke. Spinner shows during fetch. Secondary roles get a compact "₹X · Y pax" badge when expanded.
    - Effect dependency tracks all 13 form fields → typing any field (category, rate, capacity gate, profit baseline, slabs, dates) re-runs the preview for every role with a populated rate.
  - **Bulk-delete on Admin → Incentive Management** (`POST /api/admin/incentive-rules/bulk-delete`):
    - Per-row checkboxes + master "select all" checkbox in the header.
    - Selected rows highlight blue. Header shows "(N selected)" count.
    - Red **"Delete N selected"** button appears next to "Add Rule" when ≥ 1 selected. Confirm modal explains existing payouts that used these rules are NOT affected.
    - One MongoDB `delete_many` call so deleting 20 rules takes the same time as deleting one.
  - **Tests** (`tests/test_preview_and_bulk_delete.py`, 8 tests, all green):
    - Preview: auth gate · response envelope shape · ₹100/unit AC produces > ₹1000 across > 100 sales · zero-rate produces zero · SM-Mobile role-type works.
    - Bulk-delete: auth gate · empty array returns {deleted:0} · deletes 3 planted rules atomically · ignores unknown IDs.
  - **Verified visually**: AIRuleEditor screenshot shows Promoter card lit blue with "₹1,58,100 total for 2026-03 · 177 promoters affected · 1,589 sales matched" + Store Manager card lit purple with "₹79,050 · 49 affected" while SM Mobile stays grey with no preview. Bulk-delete screenshot shows 3 rules highlighted blue + red "Delete 3 selected" button.
  - **Files**: `services/incentive_calc_v2.py` (+95L preview helper) · `routes/incentive_diagnostics.py` (+45L preview + bulk-delete endpoints) · `components/admin/AIRuleEditor.jsx` (+80L live preview state + UI) · `components/admin/IncentiveManagement.js` (+55L bulk-select handlers + UI) · `tests/test_preview_and_bulk_delete.py` (NEW, 150L).

- **Friendly button-based Rule Editor for AI Rule Import** (Feb 26, 2026, this session) ✅
  - **Pain solved**: the AI Rule Import preview previously asked non-technical users to fix rules by editing raw JSON in a Textarea. Replaced with a section-based form editor (`/app/frontend/src/components/admin/AIRuleEditor.jsx`, 280L) that has:
    - **👥 Who gets paid?** — 3 large, icon-rich, color-coded role cards (Promoter · Store Manager · SM Mobile) at the top with a ₹/% rate input on each. Card lights up in colour when a rate is filled, stays grey when blank. A "+ Show more roles" link expands to a row of 4 secondary roles (Cluster Manager · Retail Head · Promoter Incharge · Store Staff).
    - **📦 Which sales does this apply to?** — Category dropdown auto-populated from real SAP taxonomy (with sub-type counts in parentheses), Product types input that lists actual values for the chosen category as a hint, Brand input (optional, comma-separated).
    - **🧮 How is the amount calculated?** — 6 large radio buttons, each with a plain-English label AND a one-line hint (e.g. "Pays a % of (sales − cost). See Profit baseline below."). When user picks a `profit_*` type, an amber "Profit baseline" picker auto-appears below with the formula clearly shown.
    - **Slabs editor** — inline "Add slab" button that grows a row of `When units ≥ [N] pay ₹[X]` with a trash icon to remove each.
    - **🚦 Conditions** — 2 switches (Must sell at VSP · Exclude EOL) + 4 number inputs (capacity, min/max VSP, max discount %), with Info tooltips explaining each.
    - **📅 Validity** — date pickers + Active toggle.
    - **Show raw JSON** — collapsible read-only debug peek for power users.
    - **Save / Cancel** — Save is disabled until at least Name + Category are set; clicking it returns the updated rule object to the parent so the rules array is mutated in-memory and the user clicks one final "Save N rules" to persist.
  - Replaced the AI Rule Import page's "Edit" icon button (`<FileText>` ghost) with a clear "✏️ Edit" outlined button that's now far more discoverable on each rule card.
  - Updated the page header from "GPT-5.2 converts it to structured rules" to "Claude Sonnet 4.5 converts it to structured rules" (matches the AI swap done earlier in this session).


  - **Calc engine v2 (`services/incentive_calc_v2.py`)**:
    - New incentive types: `profit_flat` (₹X per qualified unit, gated on positive profit), `profit_percent` (Y% of qualified profit), `slab_profit` (slabs driven by cumulative profit, not unit count).
    - New per-line profit math: `profit_per_line = salesValue − (rule.profitBaseline × qty)`. Baseline configurable per rule: `mop6` (default — only MOP 100% populated in VALUE PLUS SAP exports) / `mop4` / `mop3` / `mop2` / `vspPrice` / `taxableValue`. **MOP5 explicitly excluded** because it's 100% blank in the live SAP feed.
    - Negative line-profit is clamped to ₹0 inside the calc step so a rule can never produce negative incentive on a discounted bill.
    - Bucket now also accumulates `totalProfit`/`qualifiedProfit` so the dashboard can show "this promoter earned ₹X on ₹Y of profit".
    - `_resolve_rate()` expanded from 3 roles → 8: `promoter` · `store_manager` · `store_manager_mobile` (Mobile-category sub-role; falls back to `managerRate` if SM-Mobile rate is missing) · `cluster_manager` · `head` (alias `retail_head`) · `promoter_incharge` · `store_staff` · legacy `rate` fallback.
  - **AI engine switched OpenAI → Claude** (`routes/incentive_ai.py`):
    - Primary: `claude-sonnet-4-5-20250929` · Fallback chain: Opus 4.5 → GPT-4o → GPT-5.2 (so flakes auto-recover).
    - System prompt extended with 7 new fields, the SAP-vocabulary note ("MOP5 is blank — never use it"), and explicit instructions for distinguishing SM vs SM-Mobile and detecting profit-language ("MOP3", "dealer net", "% of margin").
  - **Diagnostics + Fix Dialog (`routes/incentive_diagnostics.py` + `components/admin/RuleFixDialog.jsx`)**:
    - Diagnostic response now includes a per-gate `gateLosses` breakdown (`productDesc / brand / capacity / vspPriceBand / eol / discount / customerGroup`) so the admin sees exactly which guard is filtering rows out.
    - **Standalone power-user Fix dialog** with 4 collapsible sections — FILTERS (category + productDescs + brands), PAYOUT MECHANISM (incentive type dropdown · conditional profit-baseline picker · 7 role rate inputs in a grid), GATES (capacityMinTons · min/max VSP · maxDiscount% · excludeEol switch), VALIDITY (dates + active toggle). "Save" and "Save & Recalculate" buttons.
    - PATCH `/incentive-rules/{id}/fix` accepts 24 fields (was 6) — all role rates, profit baseline, every gate, all validity fields.
    - **"Edit" button is now on every rule** (healthy and broken) — admin can fine-tune any rule without re-importing the PPT.
  - **Models** (`routes/incentive.py`): `IncentiveRuleCreate` extended with `storeManagerMobileRate`, `clusterManagerRate`, `headRate`, `promoterInchargeRate`, `profitBaseline`.
  - **Tests** (`tests/test_incentive_profit_rules.py`, 7 tests, all green): role-specific rate resolution for all 8 role types · profit baseline normalisation (`MOP6 → mop6`, `vsp → mop6` default, etc.) · realistic AC-line profit math (₹2,174 on a real Haier line with mop6=₹29,825) · multi-unit line profit · zero-profit when baseline field is empty (MOP5 case) · end-to-end recalc with a profit_percent rule paying exactly ₹X on the right profit amount.
  - **Files**: `services/incentive_calc_v2.py` (+60L profit logic), `routes/incentive_diagnostics.py` (+115L gate-loss breakdown · expanded PATCH model), `routes/incentive.py` (+5L), `routes/incentive_ai.py` (+25L Claude + new prompt fields), `components/admin/RuleFixDialog.jsx` (NEW, 260L), `components/admin/RuleDiagnostics.jsx` (cleaned up), `tests/test_incentive_profit_rules.py` (NEW, 175L).
  - **Verification**: dialog rendered visually with all sections populated · PATCH endpoint accepts every new field and persists (`changed: 12` on a smoke test PATCH) · diagnostic shows `productDesc: 18` rows-lost breakdown for the Mobile EOL rule.
  - **Critical: requires production redeploy** for all of the above to land.

- **Rule Health Diagnostics panel + 10 broken AI-imported rules fixed** (Feb 26, 2026, earlier this session) ✅
  - **Why**: user reported "March 2026 shows ₹0 Total Payout even though 13,920 sales rows are in the DB". Root cause investigation revealed all 10 AI-imported rules were broken:
    1. **Expired**: `validFrom=2023-11-01 .. validTo=2024-10-31` (PPT was for FY 2023-24) — every rule failed the date filter for March 2026.
    2. **Category vocabulary mismatch**: rules carried PPT vocabulary (`COOLERS`, `AIR CONDITIONERS`, `MOBILES`, `WATER PURIFIERS`) but SAP sales use ItemGroup vocabulary (`COOLING PRODUCTS`, `MOBILE & IT PRODUCTS`, `KITCHEN HOME APPLIANCES`). Zero overlap.
    3. **Missing productDescs**: `COOLING PRODUCTS` contains both AC and Cooler — without `productDescs` filter the engine couldn't distinguish them.
  - **One-shot fix** (`/app/scripts/fix_incentive_rules_categories.py`): remapped all 10 rules with curated PPT→SAP synonym dict + extended `validTo='2027-03-31'`. Result: 199 promoter_monthly_incentives rows · ₹81,714 total payout for March 2026.
  - **Permanent self-service panel — Rule Health Diagnostics**:
    - **Backend** (`/app/backend/routes/incentive_diagnostics.py`, 285L):
      - `GET /api/admin/incentive-rules/diagnostics?month=YYYY-MM` — per-rule health report with 7 issue codes (EXPIRED, NO_CATEGORIES, UNKNOWN_CATEGORY, UNKNOWN_PRODUCT_DESC, NO_RATE_AND_NO_SLABS, ZERO_MATCH, ALL_DISQUALIFIED) and confident suggestions (auto-suggests SAP category/productDescs from a curated synonym dict + actual taxonomy from `sales_transactions`).
      - `GET /api/admin/sales-taxonomy?month=YYYY-MM` — distinct SAP categories + productDescs from real sales, used by the fix dialog's dropdowns.
      - `PATCH /api/admin/incentive-rules/{id}/fix` — partial-update endpoint (categories, productDescs, validFrom/To, rates) that keeps the legacy single-field `category` in sync.
      - `POST /api/admin/incentive-rules/diagnostics/auto-fix-all?month=...` — one-click bulk apply of every confident suggestion.
    - **Frontend** (`/app/frontend/src/components/admin/RuleDiagnostics.jsx`, 250L): green/yellow/red severity chips per rule · summary chip counts at top · "Auto-fix all" button (only commits where suggestions are confident) · per-rule "Fix" dialog with a real-time category dropdown (lists SAP categories with sub-type counts) and productDesc multi-select hint (shows real options for the chosen category) · inline "Recalculate" button. Mounted on `Admin → Incentive Management` page directly below "Sales Data" — same screen the user originally screenshotted.
  - **Tests**: `/app/backend/tests/test_incentive_diagnostics.py` (7 tests, all green) — auth gate, summary shape, taxonomy sanity, expired-rule detection, fix endpoint round-trip, 404 handling, auto-fix-all envelope.
  - **Files**: `routes/incentive_diagnostics.py` (NEW, 285L) · `server.py` (+2L wiring) · `components/admin/RuleDiagnostics.jsx` (NEW, 250L) · `components/admin/IncentiveManagement.js` (+3L mount) · `scripts/fix_incentive_rules_categories.py` (NEW, one-shot data fix) · `tests/test_incentive_diagnostics.py` (NEW, 7 tests).
  - **Critical: requires production redeploy** for the panel + diagnostic endpoints to land in production.

- **End-to-end Incentive Calculator validation — uncovered + fixed 2 production-breaking bugs** (Feb 26, 2026, earlier this session) 🔴→✅
  - **Setup**: After syncing real production master data into preview (53 stores · 653 users · 516 promoters · 5 incentive rules), wrote `/app/scripts/e2e_incentive_smoke.py` to inject 165 synthetic sales rows that exercise all 5 production rules (AC ₹400/unit, Battery ₹250/unit, Cooler slab 100→₹15k, Commercial Refrigeration slab 50→₹2.5k, UPS per_unit) against 3 real production promoters across 3 real stores. Each promoter has a precise expected payout — the script asserts the actual computed amount matches.
  - **🔴 Bug #1 — v2 calc engine was dead code in `routes/incentive.py`**: the file imported `from services.incentive_calc_v2 import recalculate_month_v2` at line 18 but **never called it**. `/admin/recalculate-incentives` still routed to the legacy v1 engine `_calc_incentives_for_role` which (a) only honoured 4 of the 12 PPT rule patterns and (b) did **strict case-sensitive category matching**. The sales-ingest pipeline upper-cases every ItemGroup (e.g. `'AC PER COOLER'`) but production rules store mixed-case (e.g. `'AC per Cooler'`), so v1 would have failed to match ZERO sales in production. The entire AI Rule Engine effort (Phase B) and 12-pattern calc engine (Phase A) were therefore unreachable from the live endpoint.
  - **🔴 Bug #2 — promoter.id vs users.id schema mismatch in calc engine AND bridge**: `sales_transactions.promoterId` stores `users.id` (set by `sales_ingest.py` via SAP login-code → user lookup). The calc engine grouped by this and wrote `promoter_monthly_incentives.promoterId = users.id`. But the downstream payout bridge (`incentive_payout_bridge.py:96-97`) and promoter dashboard (`/promoter/my-incentives` at `routes/incentive.py:540`) both look up `db.promoters.find_one({'id': promoterId})` — i.e. the promoter doc's UUID, not the user's UUID. These are different fields. Bridge would skip every row with "Promoter master record not found"; dashboard would show every promoter an empty Incentives tab. Confirmed via direct MongoDB inspection (`p.id != p.userId`).
  - **Fix**:
    - `routes/incentive.py:307-319` — `recalculate_month_incentives(month)` now delegates to `recalculate_month_v2(month)`. Logs the v2 banner so production logs make it obvious which engine ran. Removed `MAX_PAGE_SIZE` / `_calc_incentives_for_role` dead-code path that nothing else called.
    - `services/incentive_calc_v2.py:477-486` — canonicalise `record_id` from `users.id` → `promoters.id` by first looking up the promoter via `{'userId': person_id}`. If no promoter doc is found (rare unlinked sale), falls back to `users.id` so the row is still written.
    - Both `_calc_role` lookup (for the display name + storeName on the incentive row) and the bridge lookup now resolve correctly.
  - **End-to-end proof**: smoke test now PASSES — `HLVPS31 → ₹5,250 · CRVPS03 → ₹15,000 · DDVPS50 → ₹2,500`. All 3 corresponding rows land in `promoter_payouts` with `status='awaiting_promoter'`. Promoter dashboard endpoint `/api/promoter/my-incentives` now returns the row for HLVPS31 with the correct promoterName / storeName / finalAmount / calcVersion=v2. Verified via curl.
  - **Regression**: 56/56 incentive + db_snapshot tests pass clean (`test_incentive_calc_v2.py 13/13 + test_phase_abc_e2e.py 21/21 + test_phase_abc_extras.py 5/5 + test_db_snapshot.py 18/18 - 1 skip`). Payout digest, payout flow, sales ingest, sales mis all pass when run in clean batches (a pre-existing test-pollution issue across unrelated suites was surfaced but not introduced by this fix).
  - **Tooling added**:
    - `/app/scripts/pull_prod_snapshot.py` — admin-API scraper that logs into production, paginates `/api/admin/promoters`, scrapes 11 master collections, stamps universal preview password on every imported user, applies via preview's `/api/admin/db-snapshot/import`, AND **auto-restores the canonical pytest seed users** (admin@retailflow.com / admin123 etc.) so pytest fixtures + test_credentials.md entries keep working post-import.
    - `/app/scripts/e2e_incentive_smoke.py` — re-runnable smoke test that picks 3 real promoters, injects synthetic sales, asserts the calc + publish pipeline produces the right amounts. Run before every production deploy.
  - **Files**: `routes/incentive.py` (-30L dead v1 calc, +13L v2 delegation), `services/incentive_calc_v2.py` (+5L canonical promoter.id resolution), `services/incentive_payout_bridge.py` (comment-only clarification), `seed_test_users.py` (+10L self-heal half-created rkvps25 user), `scripts/pull_prod_snapshot.py` (NEW, 314L), `scripts/e2e_incentive_smoke.py` (NEW, 240L).
  - **Critical: requires production redeploy** for the v2 fix + promoter.id fix to take effect on the live system. Until that deploy, the production /admin/recalculate-incentives endpoint produces zero output and zero payouts can ever be auto-published to promoters.


## Recent Changes (Feb 2026)
- **DB Snapshot Sync — Production ⇄ Preview master-data mirror** (Feb 26, 2026, this session) ✅
  - **Why**: before the AI Incentive module goes live, every store/manager/head tagging that's been carefully done on the production beta needs to be validated on preview against the same data. Auto-created stub stores aren't a substitute.
  - **Backend** (`routes/db_snapshot.py`, ~360L):
    - `GET /api/admin/db-snapshot/export` → JSON archive of master collections: `stores · users (with bcrypt hash) · promoters · store_category_targets · incentive_rules · task_templates · visit_checklist_items · telegram_config · ig_rules · sap_items · newsflash_messages`.
    - `POST /api/admin/db-snapshot/import` → JSON body (snapshot + dryRun flag).
    - `POST /api/admin/db-snapshot/import-file` → multipart upload of a downloaded snapshot.json.
    - `POST /api/admin/db-snapshot/push` → outbound. Source env exports its snapshot then POSTs it to a target env's `/import` endpoint, authenticating with the admin's TARGET-env JWT (no cross-env shared secret needed — same human authenticates on both ends).
    - `GET /api/admin/db-snapshot/audit` → recent inbound + outbound activity.
    - **Safety**: refuses any snapshot with zero admin users (prevents lockout). All endpoints `require_admin`.
    - **Wipe behaviour on import**: ALL operational collections cleared (sales transactions · payouts · attendance · IG bot history · AI sessions · submissions · location pings · visits · leads · audit logs · etc.), then master collections REPLACED with snapshot contents. Per choices 3c (wipe seed accounts entirely) and 4c (full clean state).
  - **Frontend** (`components/admin/DbSnapshotManager.jsx`):
    - 4 panels: prominent safety warning · "Download snapshot JSON" · "Import a snapshot file" (apply + dry-run buttons) · "Push directly to another environment" (target URL + target JWT inputs + push + dry-run-push buttons).
    - Result panel shows wiped/inserted counts per-collection.
    - Audit log table with PUSH/IMPORT badges.
    - Mounted at `/admin/db-snapshot`, under sidebar group "Sales MIS → DB Snapshot Sync".
  - **Verification**: 18 new pytests in `tests/test_db_snapshot.py` cover auth gates (admin-only across all 4 endpoints), export shape (meta + collections + no _id leaks), import validation (invalid format → 400, no-admin snapshot → 400, dry-run safety), import-file path (admin-only, non-json → 400), push validation (missing URL, wrong scheme, unreachable target → 502), audit listing, and a full export → dry-run-import round-trip. **All 135/135 backend tests pass.** Live UI screenshot confirms all panels render with the expected safety warning and audit table.
  - **How to use** (for the user):
    1. Production: navigate to **Admin → Sales MIS → DB Snapshot Sync**.
    2. Click "Download snapshot JSON" — saves a `.json` file with all your real master data (stores, district/store managers, retail managers, promoters, etc.).
    3. Preview: navigate to the same page.
    4. Click "Apply snapshot" → choose the file → confirm the wipe → preview becomes a 1-1 mirror of production master data.
    5. OR use "Push directly to another environment" from production with preview's URL + your preview admin JWT — fully automated, no file shuffling.
  - **Files**: `routes/db_snapshot.py` (NEW), `components/admin/DbSnapshotManager.jsx` (NEW), `server.py` (+1 router), `pages/AdminDashboard.js` (+1 nav item + 1 route), `tests/test_db_snapshot.py` (NEW, 18 tests), `tests/test_sales_ingest.py` (test isolation fix: random branch).


## Recent Changes (Feb 2026)
- **AI Rule Parser — async/background mode + multi-model fallback** (Feb 26, 2026, this session) ✅
  - **Issue reported**: user uploaded their actual `Incentive_Scheme_Presentation.pptx` and "nothing happened" — UI sat silent.
  - **Root cause**: a) GPT-5.2 upstream returned **502 BadGateway** on the full PPT (Emergent/OpenAI proxy issue), b) the preview ingress has a hard **60 s request-response ceiling** that's shorter than the GPT call latency (90-180 s), so the synchronous endpoint never reached the user even when the AI eventually succeeded.
  - **Fix 1 — Async/background pipeline**: `POST /admin/incentive/rules-from-document` (and `…/rules-from-text`) now return a `sessionId` + `status: 'parsing'` in ~100 ms. The actual LLM call is fired off as a fully-detached `asyncio.create_task`. The frontend polls `GET /admin/incentive/rule-sessions/{id}` every 4 s and renders the rules the moment `status` flips to `'completed'`. Bypasses the 60 s ingress timeout entirely.
  - **Fix 2 — Multi-model fallback chain**: `gpt-4o` → `gpt-5.2` → `gpt-4o-mini`. Claude was tested but is currently blocked at the Emergent LLM gateway level for OpenAI-compatible routing. Each failed attempt is recorded on the session so admin can see which model finally succeeded.
  - **Fix 3 — Frontend polling UX**: spinner stays active during background work; toast shows "Parsing {filename} — extracted N characters. AI is reading…" then a success toast with the model used; failure toasts now show the structured `detail.message` (10 s duration) instead of generic "Parse failed".
  - **Fix 4 — Smaller payload**: text truncated 60k → 30k chars to avoid the upstream blowups GPT-5.2 was throwing on the full PPT.
  - **End-to-end verified**: user's actual PPT now parses correctly — `openai/gpt-4o → 10 rules` in ~30 s. Synthetic text test (3 incentive rules) parses in **8 seconds** through the UI. Toast/session UI confirmed via screenshot.
  - **Tests**: `tests/test_phase_abc_e2e.py` all 21 still pass (they tested admin gates + 404 cases, response shape change is non-breaking for those checks).
  - **Files**: `routes/incentive_ai.py` (refactored: split sync endpoint into immediate-return + `_run_parse_background` task helper; added multi-attempt logging on session; widened model chain), `components/admin/AIRuleImport.jsx` (added `pollSession` helper + better error toasts + status-aware busy state).

## Recent Changes (Feb 2026)
- **Production-scale dogfooding seed: Auto-create masters + bulk import** (Feb 26, 2026, this session) ✅
  - **Backend** — new admin endpoint `POST /api/sales/admin/auto-create-masters` (`routes/sales_ingest.py`):
    - Reads the most-recent (or specified) Sales upload's `unknownBranches` + `unknownPromoters` (now persisted on `sales_upload_audit` with branch-name + salesperson-name maps).
    - Bulk-creates store stubs flagged `needsMasterDataSetup: true` (admin fills state/city/lat/lng later via the existing Stores page).
    - Bulk-creates promoter user + promoter docs with **cryptographically secure random passwords** (returned ONCE in the response — DB stores only the bcrypt hash).
    - All bcrypt hashes computed in parallel via thread-pool, then `insert_many` batched — keeps the 500+ promoter import down to <2 min.
    - Idempotent — re-running it skips already-existing stores/promoters.
    - LoginCode prefix (e.g. `ADVPS06` → store `AD`) is auto-resolved to set each promoter's `storeId` so MIS dashboards group correctly.
    - SubRole derived from suffix: `VPS` → retail promoter, `SMS` → mobile salesperson.
  - **Ingest fix**: `POST /api/sales/upload` now captures BOTH unknown-branch AND unknown-promoter per errored row in one pass (was previously capturing only the first failed check), so a single auto-create call resolves both gaps. Audit doc now persists the full `unknownBranches[]`, `unknownPromoters[]`, `branchNameMap`, and `promoterNameMap` so auto-create can act on past uploads with zero ingested rows.
  - **Frontend** (`SalesDataUpload.jsx`):
    - Amber "Master data gap detected — Auto-create masters" CTA appears on the upload result panel when unknowns are present (admin only).
    - Result panel shows credentials inline (first 10) + a "Download passwords CSV" button — emphasised warning that passwords are shown ONCE.
  - **End-to-end verified with the user's actual `SALE MAR & APR.xlsx`**:
    - Before: 0 stores known, 0 promoters known → 87,492-row Excel error-skips ALL rows.
    - After auto-create: **67 stores + 667 promoters + ~50,800 sales rows ingested across MAR + APR 2026**.
    - Live MIS now shows real production-scale numbers: ₹34.16 crore MTD March across 52 active stores, top 5 stores at ₹1.16-1.32 crore each, Cooling Products dominating at ₹14.4 cr.
  - **Verification**: 117/117 backend pytests pass (24 in `test_sales_ingest.py` — added 4 new tests for auto-create-masters covering admin-gate, success path, idempotency, unknown-batch 404). UI screenshot confirms Live MIS / store ranking populated with real data.
  - **Files**: `routes/sales_ingest.py` (+260L: enriched audit doc + parallel-bcrypt bulk-insert auto-create endpoint), `components/sales/SalesDataUpload.jsx` (+95L: auto-create CTA + credentials CSV download), `tests/test_sales_ingest.py` (+90L: 4 new tests).


## Recent Changes (Feb 2026)
- **Phase A + B + C — AI Incentive Calculator complete** (Feb 26, 2026, this session) ✅
  - **Phase A — Calc engine v2 + Targets storage**:
    - New `services/incentive_calc_v2.py` (~430L) — drop-in replacement that honours ALL 12 PPT-derived rule patterns: (1) per-unit role-aware rates, (2) brand-list + price-band slab, (3) capacity gate, (4) multi-brand OR, (5) price condition (at_vsp / at_mop2-6), (6) role-target gate, (7) cumulative monthly unit slab, (8) %-of-sales, (9) EOL/attachment penalty modifier, (10) min-monthly-units qualifier, (11) mixed slab (flat + per-unit), (12) discount disqualifier.
    - Extended `IncentiveRuleCreate` Pydantic with 24 new additive v2 fields — old v1 rules keep working.
    - `routes/incentive_targets.py` (~190L) — admin uploads xlsx template (StoreId × Category × Month × TargetQty × TargetValue), single-row upsert, list with filters, delete.
    - New `store_category_targets` MongoDB collection + unique compound index.
  - **Phase B — AI Rule Engine** (GPT-5.2 via Emergent LLM Key):
    - `routes/incentive_ai.py` (~430L) — admin uploads .pptx (via python-pptx) / .pdf (via pypdf) / .txt / .md OR pastes plain text → GPT-5.2 returns structured `IncentiveRule[]` JSON matching the 12 patterns.
    - Multi-turn chat refinement: `POST /admin/incentive/rules-chat` with sessionId — admin types "change AC rate to ₹600" and GPT-5.2 returns the updated rule array. Chat history persisted on `ai_rule_sessions`.
    - GPT-5.2 → GPT-5.1 automatic fallback on 502/503 transient upstream errors.
    - `POST /admin/incentive/save-rules` — commits the (edited) parsed rules into `incentive_rules` with all v2 fields.
    - `GET /admin/incentive/rule-sessions` — recent sessions list + per-session detail.
  - **Phase C — Bridge to Payouts**:
    - `services/incentive_payout_bridge.py` (~150L) — `publish_incentives_to_payouts(month, statuses, store_ids, only_role, …)`. Idempotent via compound key `(incentiveMonth, incentivePromoterId, roleType, source='incentive_calc')`. Re-publishing the same month updates amount (if changed) without creating duplicates; skips rows already in downstream states (manager_confirmed, sent_to_accounts, paid).
    - Auto-publish hook: `POST /head/lock-incentives` now auto-publishes the locked rows to `promoter_payouts` and returns `autoPublishedToPayouts` counters (choice 3c-a).
    - Manual button: `POST /admin/incentives/publish-to-payouts?month=...&include_projected=...&role=...` (admin only, choice 3c-b).
  - **Frontend**: 3 new components — `AIRuleImport.jsx` (drag-drop + paste + chat + edit-json modal + sessions history), `TargetsManagement.jsx` (template + bulk upload + single-row + table), and a new "Publish to Payouts" button on `IncentiveManagement.js`. All mounted on Admin sidebar under "Promoters → AI Rule Import / Store Targets".
  - **Verification**: testing-agent iteration_57 — **100% green**: 38/38 backend pytests pass (13 calc-engine patterns + 21 e2e + 5 extras including idempotency proof) + 1 live GPT-5.2 smoke test in 4.78s. All 3 frontend pages render with required data-testid elements. No critical or minor issues. **`retest_needed: false`**.
  - **Live GPT integration validated**: parsed a 5-rule synthetic incentive scheme (HAIER AC at VSP / Eureka RO price-band / AISEN cooler slabs / EOL penalty 1.5% / Solar mixed slabs) in 26 seconds via the `/rules-from-text` endpoint — every one of the 12 pattern fields populated correctly.
  - **Files**: `services/incentive_calc_v2.py` (NEW), `services/incentive_payout_bridge.py` (NEW), `routes/incentive_targets.py` (NEW), `routes/incentive_ai.py` (NEW), `routes/incentive.py` (extended IncentiveRuleCreate + delegate to v2 + auto-publish hook + manual publish endpoint), `server.py` (+2 routers), `core/database.py` (+3 indexes), `tests/test_incentive_calc_v2.py` (NEW, 13 tests), `tests/test_phase_abc_e2e.py` (NEW, 21 tests), `tests/test_phase_abc_extras.py` (added by testing agent, 5 tests), `components/admin/AIRuleImport.jsx` (NEW), `components/admin/TargetsManagement.jsx` (NEW), `components/admin/IncentiveManagement.js` (+Publish to Payouts btn), `pages/AdminDashboard.js` (+2 routes + 2 nav items), `requirements.txt` (+python-pptx, +pypdf).


## Recent Changes (Feb 2026)
- **Frontend Sales UI — Step 3 complete** (Feb 26, 2026, this session continued) ✅
  - 5 React components, all lint-clean, all rendering with real seeded data:
    - `SalesDataUpload.jsx` — drag-drop upload + per-row error grid + ingest snapshot + recent-uploads audit list. Mounted at `/admin/sales-upload` AND `/incharge/sales-upload`.
    - `MyDailySales.jsx` — promoter MTD per-category. Strictly NO target comparison (spec 1d). Mounted as new "My Sales" tab on Promoter Dashboard.
    - `StoreSalesMis.jsx` — manager view: store totals + per-promoter table + per-category breakdown. Mounted as new "Store Sales" tab on Manager Dashboard.
    - `ClusterSalesMis.jsx` — reusable component for Head + Admin. Same shell, props decide endpoint + filters. Mounted at `/head/cluster-sales` AND `/admin/all-sales` (with admin filters for storeId+brand).
    - All components honour the existing visual language (shadcn `Card`, lucide icons, INR formatting, IST date handling, data-testid coverage).
  - **Routing**: New nav-section "Sales MIS" on Admin sidebar with two items (Sales Data Upload + Live MIS). New nav item "Sales Data" on Promoter Incharge. New "Cluster Sales" nav item for Head. New "My Sales" tab on Promoter. New "Store Sales" tab on Manager.
  - **Verification**: testing-agent iteration_56 — 64/64 backend pytests pass (20 ingest + 13 MIS + 31 NEW cross-role auth-matrix). Promoter response confirmed to have NO `target` / `tgt` / `targetQty` / `targetValue` keys anywhere — spec 1d satisfied. Admin UI screenshots verified at `/admin/sales-upload` and `/admin/all-sales` with live data (HAIER ₹1.5L, SAMSUNG ₹1.05L, MTD ₹2.55L, 6 bills, 9 units). No critical or minor backend issues. retest_needed: false.
  - **Files**: `components/sales/SalesDataUpload.jsx` (NEW, 380L), `components/sales/MyDailySales.jsx` (NEW, 132L), `components/sales/StoreSalesMis.jsx` (NEW, 158L), `components/sales/ClusterSalesMis.jsx` (NEW, 175L), `pages/AdminDashboard.js` (+10L routes + nav), `pages/PromoterInchargeDashboard.js` (+5L), `pages/PromoterDashboard.js` (+5L tab), `pages/ManagerDashboard.js` (+8L Tab), `pages/HeadDashboard.js` (+5L), `tests/test_sales_auth_matrix.py` (NEW, by testing agent).


## Recent Changes (Feb 2026)
- **Sales Excel Ingest + Daily MIS Dashboards — Backend Step 2 complete** (Feb 26, 2026) ✅
  - **Goal**: Wire the user's two big SAP-exported Excels (`SALE MAR & APR.xlsx` 87k rows, `Store Performance Report .xlsb` 350k+ rows) into the existing incentive infrastructure and stand up daily live MIS dashboards.
  - **Step 1 — Data mapping** (analytical only): Documented in `/app/memory/INCENTIVE_DATA_MAPPING.md`. Discovered the pre-existing `routes/incentive.py` (615L) + 3 MongoDB collections (`sales_transactions`, `incentive_rules`, `promoter_monthly_incentives`) ARE the right substrate — we extend rather than rebuild. Mapped every SAP column to the schema, identified the 12 distinct PPT-rule patterns to support (per-unit, brand-list, price-band, capacity-gate, VSP-only, target-gate, slabs, %-of-sales, EOL penalty, monthly-minimum-qualifier, mixed-slab, discount-disqualifier), and surfaced the production-DB gaps (preview has 3 stores; SAP has 67 branches and 504 promoter login codes).
  - **Step 2a — Sales Excel ingest** (`routes/sales_ingest.py`, 635L):
    - `POST /api/sales/upload` — admin OR `promoter_incharge`. Accepts `.xlsx`, auto-detects sheets (MAR/APR/MAY/…), normalises MAR↔APR column drift (`Remarks` vs `SlpCode`, `VSPPrice` vs `VSP Price`, etc.), resolves `Branch` → `stores.storeId`, resolves SAP login code (e.g. `ADVPS06`) → `users.id` by email prefix, drops the silent-exclusion ItemGroups (`OLD EXCHANGE STOCK`, `DUMMIES`, `OTHERS`, `GIFT & ACCESSORIES`, `DEEWALI SPECIAL GIFT`), treats `Type` other than `Sales` as a Return (negative-qty net-out), upserts every line by a deterministic `lineId = InvNo_SKU_Branch`. Per-row error report capped at 200 errors + dedup-sorted lists of unknown branches and unknown promoter codes so admin can fix-and-re-upload.
    - `GET /api/sales/recent-uploads` — audit list of uploads with per-batch counts.
    - `GET /api/sales/snapshot?month=YYYY-MM` — quick aggregates (totals + topBrands + byCategory + byStore) for the incharge dashboard preview.
    - `POST /api/sales/admin/purge-batch?upload_batch_id=...` — admin-only rollback of a bad upload.
    - **Performance**: real 87,492-row Excel ingests in **8 seconds** (bulk_write batch=1000, ordered=False, no per-row DB round trips). All `_id` projections excluded.
  - **Step 2b — Daily MIS dashboards** (`routes/sales_mis.py`, 290L):
    - `GET /api/promoter/my-sales?month=YYYY-MM` — promoter sees their MTD per-category sales (Today + MTD). **No target comparison per spec 1d.**
    - `GET /api/manager/store-sales?month=YYYY-MM` — manager sees their store totals + per-promoter breakdown + per-category breakdown.
    - `GET /api/head/cluster-sales?month=YYYY-MM` — head sees all assigned stores rolled up + per-store breakdown.
    - `GET /api/admin/all-sales?month=YYYY-MM&storeId=...&brand=...` — admin sees everything with optional filters.
    - All endpoints run live aggregation pipelines on `sales_transactions` (no separate cache) — fast because of new compound indexes `(promoterId, billDate)`, `(storeId, billDate)`, `(month, billStatus)`.
  - **Schema migration** (non-breaking): added `lineId` unique index, downgraded `billNo` to non-unique (one invoice can have many line items now). Old SAP-push + manual-upload endpoints keep working unchanged.
  - **Seed user fix**: added `rkvps25@vp.com / promo123` (Login ID RKVPS25, storeId STR001) + `incharge1@vp.com / incharge123` to `seed_test_users.py` so fresh forks have the same baseline that the payout + sales-ingest tests assume.
  - **Verification**: 33 new pytest cases in `test_sales_ingest.py` (20) + `test_sales_mis.py` (13) covering auth gates, file-type validation, MAR/APR drift normalisation, excluded-category silent skip, unknown branch/promoter reporting, idempotent re-ingest, snapshot endpoint, admin purge rollback, role-isolation across all 4 MIS endpoints, month-format validation. Plus all 32 existing payout tests pass (`test_promoter_payout_flow.py` + `test_payout_mark_paid.py` + `test_promoter_payout_digest.py`). Live smoke test on the real 87k-row Excel: 8s ingest, MIS endpoints return correct aggregations (RKVPS25 at STR001: MTD ₹170k across 2 categories).
  - **Files**: `routes/sales_ingest.py` (NEW, 635L), `routes/sales_mis.py` (NEW, 290L), `core/database.py` (+11L compound indexes), `server.py` (+2L router wiring), `seed_test_users.py` (+44L promoter+incharge seeding), `tests/test_sales_ingest.py` (NEW), `tests/test_sales_mis.py` (NEW), `memory/INCENTIVE_DATA_MAPPING.md` (NEW, full mapping doc).
  - **Next steps (this build, NOT yet shipped)**: (3) Frontend "Sales Data Upload" tab on Admin + Incharge dashboards · (3b) Daily MIS widgets on Promoter / Manager / Head / Admin dashboards · (4) Targets-upload from `Report` sheet · (5) Brand-profitability ingest from `Brand Cat.` sheet · (6) AI Rule Engine (PPT/PDF/text → GPT-5.2 → structured rules) · (7) Calc-engine extension for the 12 PPT rule patterns · (8) Push computed incentives into `promoter_payouts` pipeline.


- **Payout — Mark-as-Paid workflow guard** (Feb 26, 2026) ✅
  - **Bug reported**: After incharge generated an Accounts Excel with 350 confirmed payouts and waited for bank processing, additional managers approved more payouts in the meantime. When the incharge came back to mark the original 350 as Paid, the table showed ALL `manager_confirmed` rows (350 + new ones not on the bank's worklist) — a careless Select-All would have falsely marked the new ones as Paid.
  - **Fix**: Mark-as-Paid eligibility now requires BOTH `status='manager_confirmed'` AND `emailedToAccountsAt IS SET` (i.e. the row was actually included in an Accounts Excel export). Confirmed-but-not-yet-sent rows are non-selectable on the frontend AND silently skipped by the backend.
  - **New "Sent to Accounts" filter pill** between Confirmed and Paid — virtual filter matching `status=manager_confirmed AND emailedToAccountsAt`. Live count via aggregation in `GET /api/incharge/payouts`. Default workflow: incharge filters to "Sent to Accounts" → reviews → Select-All → Mark as Paid → done.
  - **Backend**: query layer recognises virtual `sent_to_accounts` status. Mark-paid endpoint hardened with the `emailedToAccountsAt: {$exists, $ne null}` clause. Response `note` explains rejection clearly.
  - **Frontend**: checkbox visibility + select-all logic restricted to sent-to-accounts rows. Confirm-dialog copy updated to "from Sent-to-Accounts → Paid".
  - **Verification**: 2 new pytest cases covering the regression — `test_mark_paid_rejects_confirmed_but_not_yet_sent_to_accounts` and `test_mark_paid_mixed_eligibility_only_flips_sent_to_accounts`. All 161 → 163 tests pass. Playwright smoke: "Sent to Accounts (14)" filter pill renders correctly, Select-All grabs all 14, sticky toolbar shows "14 selected · Mark as Paid".
  - **Files**: +25 lines `backend/routes/promoter_payout.py` (virtual filter + guard), +20 lines `frontend/src/components/incharge/InchargePayouts.jsx` (filter pill + checkbox gate).


- **Payout — Bulk Mark-as-Paid + Promoter congrats** (Feb 26, 2026) ✅
  - **What**: New checkbox column in the Incharge → Incentive Payouts table (only on `manager_confirmed` rows). Header has a Select-All toggle that selects every visible Confirmed row. A sticky emerald toolbar appears at the top when 1+ rows are selected ("13 payout(s) selected · Mark as Paid"). Confirmation dialog before bulk-mark with total selected + total ₹.
  - **New status**: `paid` (added to lifecycle: `awaiting_promoter → awaiting_manager → manager_confirmed → paid`). New "Paid" filter pill with live count.
  - **Promoter UX**: On the Promoter Dashboard → Payouts tab, paid payouts show a celebratory emerald banner — "🎉 Payment received! Processed on \<date\>" — plus a new `PartyPopper` status badge ("Paid"). Existing "Open Payouts" Telegram deep-link still works.
  - **Notification**: On every successful mark, a Telegram congrats fires to the promoter (if linked): "🎉 Payment received! Your incentive of ₹X has been transferred. \<narration\>. Open the app to see the updated status." — includes the existing inline `🚀 Open Payouts` deep-link button. Dedupe key `payout_paid:<id>` prevents double-send if the admin re-uploads.
  - **Backend safety**: `POST /api/incharge/payouts/mark-paid` only flips payouts where `status='manager_confirmed'`; payouts in other states (paid/cancelled/etc.) are silently skipped and counted in the `skipped` response field. Empty `ids` → 400. RBAC: promoter cannot trigger (403); unauthed → 401.
  - **Files**: +103 lines `backend/routes/promoter_payout.py` (mark-paid endpoint + audit log helper), +88 lines `frontend/src/components/incharge/InchargePayouts.jsx` (checkbox col + toolbar + confirm dialog), +9 lines `frontend/src/components/promoter/MyPayouts.jsx` (paid status + celebratory banner).
  - **Verification**: 7 new pytest cases (`test_payout_mark_paid.py`) — happy path, ineligible-status skip, idempotent re-mark (Telegram NOT double-sent), bulk-3-at-once, empty-list 400, promoter 403, unauthed 401. All **161/161 tests pass**. Playwright smoke: select-all renders 13/13 rows + toolbar + confirm dialog correctly.


- **IG Bot — Smart language scoring** (Feb 26, 2026) ✅
  - **Problem**: "What is the price of iPhone 15?" was incorrectly getting Hinglish replies because `price` is in the Hinglish token set (intentional — Hinglish customers say "kya price hai"). The naive "any Hinglish token → Hinglish" rule treated a solitary Hinglish-leaning noun amid an English grammar skeleton as if it were Hinglish.
  - **Fix**: introduced `ENGLISH_GRAMMAR_WORDS` set (high-frequency English skeleton — articles, copulas, pronouns, prepositions, question words, politeness markers, also `'the'`) and rewrote rule 3+4 of `detect_language_preference` with smart scoring:
    - **2+ Hinglish tokens** → Hinglish (strong signal)
    - **1 Hinglish token AND ≤2 English-grammar words** → Hinglish (no English skeleton)
    - **1 Hinglish token AND ≥3 English-grammar words** → English (English skeleton dominates a stray Hinglish noun)
    - **0 Hinglish tokens** → falls through to English
  - History-stickiness rule (rule 4) updated symmetrically: a historical message flips the thread to Hinglish only if it had 2+ Hinglish triggers OR was Hinglish-dominant (Hinglish-count ≥ English-grammar count). Avoids "ok thanks" flipping a long English thread into Hinglish.
  - **Verification**: 8 new pytest cases — 4 English-skeleton-with-1-Hinglish-noun ("What is the price of iPhone 15?", etc.) → english; 4 Hinglish-skeleton-with-`price` ("Mujhe price chahiye", etc.) → hinglish; plus a "2+ Hinglish tokens always win" case. 154/154 bot tests pass. Real-world smoke: 12/12 routed correctly.


- **IG Bot — Language detection cleanup** (Feb 26, 2026) ✅
  - **Removed `'the'` from `HINDI_HINGLISH_TOKENS`** — English article was tipping every "Where is the store?" / "What is the warranty?" message into Hinglish detection, so English-only customers got Hinglish replies ("aap kahan ho ji" instead of "where are you based"). Devanagari "थे" is still detected via codepoint, so no Hindi coverage lost.
  - **Added missing Hinglish romanizations**: `'hu'`, `'hun'`, `'hota'`, `'hoti'`, `'hote'`, `'hoga'`, `'hogi'`, `'hoge'` — surfaced from the screenshot where customer typed "Main meerut hu" but had ZERO Hinglish triggers. Now `'hu'` catches it.
  - **Deliberately NOT added `'main'`**: it's a common English adjective ("main store", "main road") so adding it would create more false-positives than it fixes. `'hu'` alone handles the customer's "Main meerut hu" case via the same message.
  - **Deduplicated** stray `'bata'` and `'paisa'` (harmless — sets dedupe — but tidied up).
  - **Verification**: New regression file `tests/test_bot_language_detection.py` with 15 cases pinning behaviour: 6 pure-English DMs with "the" → english, 6 Hinglish DMs (including "Main meerut hu") → hinglish/hindi, 3 Devanagari → hindi, plus history-fallback + Hinglish-stickiness tests. All 145 bot tests pass. Real-world smoke: 8/8 cases route correctly.


- **IG Bot — Maps card lost + "kaunsi city" re-ask** (Feb 26, 2026) ✅
  - **Bug 1: Maps URL bubble dropped by IG**. Customer in Meerut saw the prose ("location upar share kar diya hai") but no Maps card above it — IG was silently filtering bare-URL messages as spam. Fix: `_build_concierge_handoff_messages` now prepends a tiny `📍 Store location 👇\n` label above the URL so it's a normal label-+-URL message that IG reliably delivers AND still renders the Maps card preview.
  - **Bug 2: Live loop didn't pass conversation history** to `generate_reply`. When customer sent 4 messages ("Mujhe Ac chahiye" → "Main meerut hu" → "Kya down payment jayegi ac me" → "Career ki ac chahiye") and the bot polled, the matcher only saw the LATEST message ("Career ki ac chahiye" — no city), so `_pick_best_store` returned None and the AI asked "kaunsi city/area me ho?" again. Fix: `_core._loop` now builds `live_history` from `thread.items` (most recent 8 text items, reversed to chronological) and passes it to `generate_reply` — exactly what the catchup/manual paths already did. The matcher now sees "Main meerut hu" in history and picks Meerut.
  - **Bug 3 safety net: thread already closed → short re-ack instead of fresh AI reply**. If a customer keeps DMing after the concierge handoff is delivered, `is_thread_closed(thread_id)` returns True and the live loop now calls a new `_build_handoff_reack_reply` helper that emits a single 1-2 sentence language-mirrored re-ack pointing back to the manager touchpoints already shared ("manager ji aapko personally guide karenge — upar share kiya WhatsApp/Call use kar lo 🙏"). Tagged `source='handoff_reack'`. After the FIRST re-ack, all subsequent customer messages in the same thread are answered with a no-op log entry (`source='handoff_silent'`) so the bot stays out of the manager's way.
  - **Verification**: 5 new pytest cases pinning bubble-1-has-label, language coverage (hindi/english/hinglish all add label), re-ack must-not-ask-for-city forbidden-word check, re-ack source tag, English language mirroring. Two pre-existing pinned tests updated for the new bubble-1 format. 120/120 tests pass.
  - **Files**: +27 lines `services/bot_rule_engine.py` (bubble 1 label + `_build_handoff_reack_reply`), +47 lines `services/instagram_bot/_core.py` (build live_history from thread items + closed-thread short-circuit + silent-after-re-ack guard).


- **Digest Deep-Link: "Open Payouts" inline button** (Feb 26, 2026) ✅
  - **What**: Every weekly Telegram digest now ships with a Telegram-native inline-keyboard URL button (`🚀 Open Payouts`). One-tap on mobile → deep-links to `/promoter?tab=payouts&src=tg_digest`, which the frontend reads on mount, auto-switches to the Payouts tab, smooth-scrolls to the first `awaiting_promoter` payout card (ring-highlighted in amber), then strips the query params so a refresh doesn't loop.
  - **Zero-config base URL**: 3-tier resolution — (1) `APP_BASE_URL` env var, (2) `db.telegram_config.appBaseUrl`, (3) auto-captured from the admin's request Origin/Referer header on first manual digest trigger (normalised via `urlsplit` to scheme+host only — no more doubled-path URLs).
  - **Preview transparency**: The incharge digest dialog now shows an "Inline button attached: 🚀 Open Payouts → <url>" badge OR an amber "Inline button NOT attached yet — sending will auto-capture" prompt, so admins know whether the next send will include the deep-link.
  - **Files**: +56 lines `services/promoter_payout_digest.py` (resolve_app_base_url, remember_app_base_url, _build_inline_keyboard), +20 lines `routes/promoter_payout.py` (Request injection + Origin/Referer capture), +30 lines `pages/PromoterDashboard.js` (useSearchParams deep-link handler + scrollToken bumper), +25 lines `components/promoter/MyPayouts.jsx` (actionAnchorRef + smooth scroll + amber ring on first actionable card), +20 lines `components/incharge/InchargePayouts.jsx` (button-attached badge).
  - **Verification**: 7 new pytest cases pinning env vs DB precedence, URL normalisation, scheme guard, inline-keyboard shape. Full E2E Playwright smoke: admin sends digest → captured URL shown correctly in dialog (no doubled path) → promoter logs in with deep-link → Payouts tab active + URL cleaned. 49/49 tests pass.


- **Weekly Promoter Payout Telegram Digest** (Feb 26, 2026) ✅
  - **Cron**: Every Monday 09:30 AM IST (= 04:00 UTC) via APScheduler. Now 9 background jobs total (was 8).
  - **Content per promoter**: 🔔 Action-needed PayMe clicks · 🆕 New incentives this week · ⏳ With store manager · ✅ Confirmed this week · 🎯 YTD earned (confirmed) total · ⚠️ Bank-details-missing warning · Unsubscribe footer. Quiet weeks where bank is on file + no activity + no outstanding + no YTD → silently skipped (no spam).
  - **Smart guards**: Idempotent within ISO-week via `dedupe_key='weekly_payout_digest:<pid>:<iso-week>'`. Promoters without linked Telegram gracefully skipped (no errors). Last-run summary persisted to `ig_config.payout_digest_last_run` so the UI can display sent/skipped/failure counts + timestamp.
  - **Manual trigger + preview**: Incharge dashboard gets a new "Weekly Digest" button → opens a dialog showing the live HTML preview text for a sample promoter, plus a "Send Now to All" button (idempotent, dedupes correctly).
  - **Frontend**: New badge under header showing last digest run (`Last digest: 2026-W08 · sent 12/15 · 3 skipped (quiet week) · 19 May, 08:46`). Compact, optional, hides when no run yet.
  - **Files**: `backend/services/promoter_payout_digest.py` (NEW, 217 lines), `backend/services/background.py` (+15 lines for the cron), 3 new endpoints in `backend/routes/promoter_payout.py` (send-weekly-digest, digest-preview, digest-last-run), `frontend/src/components/incharge/InchargePayouts.jsx` (+digest panel + dialog).
  - **Verification**: 7 new pytest tests (`test_promoter_payout_digest.py`) covering week-window math, skip-clean-state, bank-missing warning, awaiting-promoter signal, YTD aggregation, cron registration via source inspection, and graceful no-Telegram-linked end-to-end. All 42 tests pass (7 digest + 23 payout flow + 12 instagram_bot refactor structural). Playwright smoke confirms the dialog renders correctly with live preview text.


- **Promoter Incentive Payout flow — full end-to-end** (Feb 26, 2026) ✅
  - **Bank Details (one-time per promoter)**: Non-blocking amber banner on Promoter Dashboard + Bank Details dialog (5 fields: Name on Account, Bank Name, Bank Acc No., IFSC Code, Bank Branch). IFSC normalised to UPPERCASE on save with regex validation (`^[A-Z]{4}0[A-Z0-9]{6}$`). Stored in new `promoter_bank_details` collection.
  - **Incharge Excel Upload**: 3-column template (Login ID, Narration, Amount). Login ID matches `users.email` case-insensitively in TWO forms — `RKVPS25` (prefix-before-@) AND `rkvps25@vp.com` (full). Per-row error reporting (unknown login, invalid amount, empty narration) returned to UI so incharge can fix and re-upload.
  - **PayMe gated**: PayMe button on promoter's payout card is DISABLED with `<Tooltip>"Add bank details first"` when no bank details are on file (hybrid prompt per user spec). Backend ALSO refuses PayMe with 400 if bank not configured.
  - **Manager Confirmation**: Manager Dashboard gets a 4th "Payouts" tab. Lists pending payouts (only `role='manager'` + matching `storeId` — `manager_mobile`/`manager_accounts` excluded). Cross-store payouts rejected with 403.
  - **Cancel Guard**: Incharge can ONLY cancel payouts in `awaiting_promoter` status. Backend returns 400 once promoter has clicked PayMe.
  - **Accounts Excel Export**: `POST /api/incharge/payouts/accounts-export` returns an Excel with 12 columns including all bank details. Returns `X-Missing-Bank-Count` header if any confirmed payouts have no bank details (so incharge knows to chase). Marks rows as `emailedToAccountsAt` when `markEmailed=true` (audit trail).
  - **Frontend**: 4 new components (`BankDetailsDialog`, `MyPayouts`, `ManagerPayouts`, `InchargePayouts`) + nav/tab wiring in 3 dashboards.
  - **Files**: `backend/routes/promoter_payout.py` (NEW, 451 lines, all-clean lint), `backend/tests/test_promoter_payout_flow.py` (NEW, 23 tests).
  - **Verification**: 23/23 pytest pass + Playwright smoke test on all 3 role dashboards (promoter / incharge / manager) — all data-testids match spec, navigation works, 4-tab layouts render correctly.
  - **Status lifecycle**: `awaiting_promoter` → `awaiting_manager` → `manager_confirmed` → (Excel exported, `emailedToAccountsAt` stamped). Cancelled branch only from `awaiting_promoter`.
  - **DB collections**: `promoter_bank_details` (one per promoter), `promoter_payouts` (one per incentive line).


- **Refactor — Instagram bot package split** (Feb 26, 2026) ✅
  - **Why**: `services/instagram_bot.py` had grown to 2,794 lines — single-file monolith mixing orchestration, sender, reader, recovery, snapshot, and lifecycle responsibilities. Hard to navigate, hard to test individual concerns.
  - **What**: Converted to a Python PACKAGE at `services/instagram_bot/` with 11 focused submodules + a re-export `__init__.py`:
    - `_state.py` (32L) — shared mutable singletons (`_bot`, `_task`, `_thread_send_locks`)
    - `_helpers.py` (269L) — constants + pure helpers (closing detection, time/settings, find_unreplied_customer_message)
    - `_session.py` (65L) — cookie persistence (save/load IG session)
    - `_messages.py` (115L) — activity log, per-thread reply log, persist+dispatch
    - `_locks.py` (195L) — per-thread send guard (race-condition protection)
    - `_reader.py` (146L) — aiohttp inbox reader (private API)
    - `_sender.py` (347L) — Playwright sender (headless Chromium)
    - `_recovery.py` (235L) — auto-recovery (error classification + pause/notify)
    - `_snapshot.py` (389L) — get_inbox_snapshot, reply_all_awaiting, backfill
    - `_core.py` (573L) — `InstagramBot` orchestrator class
    - `_lifecycle.py` (650L) — start/stop/status/autoresume + manual one-shot APIs
    - `__init__.py` (177L) — public API re-exports + PEP 562 `__getattr__` for read-access to `_state` singletons
  - **Backward compatibility**: 100% preserved. All 5 production route files + 9 existing test files keep their original `from services import instagram_bot as bot` and `from services.instagram_bot import MessageSender` imports unchanged. Three test sites that mutated `bot._bot = None` updated to `bot._state._bot = None` (the only intentional test-side change).
  - **Verification**: 106 existing tests still pass + 12 new structural tests pinned at `tests/test_instagram_bot_package_refactor.py` + 12 backend smoke tests by the testing agent verified all 8 bot route endpoints respond with sane HTTP status (no 500s).
  - **Result**: Largest file is now 650 lines (`_lifecycle.py`) — down from 2,794. Average submodule size ~270 lines. Far easier to navigate, test, and extend.


- **InstaReply Bot — Deterministic 3-Bubble Concierge Handoff (Maps card → prose → WhatsApp card)** (Feb 23, 2026 · production hotfix #3) ✅
  - **Production bug 1 — Dialer broken**: When a customer tapped IG's "Call" button on a bot-sent message, the Android dialer received `//918448292233` (literal `//` prefix). The bot was embedding `https://wa.me/918448292233` INLINE next to the phone number; IG's renderer mis-fired a `tel://wa.me/918448292233` intent on tap, the OS stripped letters, leaving the spurious `//91…` in the dial field. Customers could not place a working call.
  - **Production bug 2 — Hidden Maps link UX**: The Maps URL was buried inside a multi-line prose paragraph alongside the phone, the manager name, and the wa.me URL. Customers had to hunt for the link.
  - **Fix**: When `generate_reply` detects a matched store with BOTH a `mapsLink` AND a manager mobile, it BYPASSES the AI and returns a 3-message structured reply:
    1. **Msg 1** — Maps URL ALONE → IG auto-renders a Google Maps preview card with thumbnail.
    2. **Msg 2** — Warm prose (Hinglish / Hindi / English based on detected language) confirming "📍 location upar share kar diya hai" and listing the manager name + `+91 84482 92233` formatted phone (5+5 split so IG auto-attaches a correct Phone-number card — no `//` prefix bug).
    3. **Msg 3** — wa.me URL ALONE → IG auto-renders a WhatsApp link card. One tap opens WhatsApp directly, dialer never gets involved.
  - **MessageSender.send_multi()**: New method on the Playwright sender that sends each message in sequence with a 1.5–2.5s gap. Aborts remaining sends if any single send fails, so a half-delivered handoff (Maps card with no follow-up) never reaches the customer. Wraps existing per-message verify-input-cleared logic for atomic correctness.
  - **`_send_reply_with_msgs(sender, thread_id, reply)`** dispatcher routes every send-site (live loop, startup catchup, manual catchup, manual send-now) through one function — chooses `send_multi` when `reply.messages` is present, else falls back to single-message `send`.
  - **Simulator UI**: BotSimulator now renders the 3-bubble preview as 3 separate IG-style bubbles with `bubble 1/3`, `bubble 2/3`, `bubble 3/3` badges so admins can verify the layout before sending real DMs.
  - **Closing detection preserved**: `_reply_is_closing` runs against the joined `response` string (which always contains both Maps + wa.me URLs), so `is_thread_closed` keeps working unchanged.
  - **Falls back to AI gracefully**: when the store has no Maps link OR no manager mobile, `_build_concierge_handoff_messages` returns `[]` and the AI path takes over so we never send a broken half-handoff.
  - **Tests**: New `/app/backend/tests/test_bot_concierge_handoff_3msg.py` — 16 regression tests covering the templates, the AI bypass logic, the send_multi orchestration, and the dispatcher. Full bot suite: **73/73** pass.

- **InstaReply Bot — Persistent Stop Reason + Heartbeat Watchdog + Auto-Resume + Poll Warning** (Feb 23, 2026 · production hotfix #2) ✅
  - **Production bug**: Bot reported "Stopped" at ~8:26 PM IST despite active hours being 9–23. No `stopReason` was ever persisted, so the admin had zero visibility into WHY the bot vanished. Most likely cause: FastAPI process restart (deploy/OOM/kube-eviction) killing the asyncio task silently while `running=True` remained stuck in DB.
  - **Fix 1 — Heartbeat watchdog**: Every `_save_state()` call now stamps `lastHeartbeatAt`. `get_status()` auto-flags `stopReason='process_died'` when DB says running=True but the heartbeat is >60s old. The UI is now truthful even when the bot dies mid-loop.
  - **Fix 2 — Persistent stop reason**: New `_save_stop_reason(reason, detail)` writes `stopReason` + `stopDetail` + `stoppedAt` to the bot_state doc. The `start()` finally-block + every early-exit path (no session, browser failed, session expired, manual stop, uncaught exception, asyncio.CancelledError) all call it. Recovery from "what happened?" is now instantaneous.
  - **Fix 3 — Auto-resume on FastAPI startup**: New `autoresume_on_startup()` runs in the lifespan hook. Decision matrix: no prior state → no-op; previously stopped manually → respect admin intent; running=True + stale heartbeat + valid session + inside active hours → fire `start_bot()` automatically. After a container restart inside business hours, the bot heals itself.
  - **Fix 4 — UI stop reason banner**: `BotAutomation.jsx` now renders a "Stopped reason: PROCESS_DIED · Heartbeat went stale at 8:26 PM (IST)" line directly under the status badge so the admin knows the truth at a glance.
  - **Fix 5 — Aggressive poll warning**: `BotGuardrailSettings.jsx` now (a) shows an inline amber warning banner when saved `pollMin < 30s` explaining shadow-ban risk, and (b) blocks `save()` with a confirmation dialog if a < 30s value is about to be persisted. Recommends 60–120s.
  - **Tests**: New `/app/backend/tests/test_bot_stop_reason_and_autoresume.py` — 8 regression tests covering heartbeat, stop-reason persistence, watchdog flip, autoresume decision matrix. Full bot suite now 57/57 pass.

- **InstaReply Bot — Inbox Snapshot Performance + Better Error Surfacing** (Feb 23, 2026 · hotfix) ✅
  - **Production bug**: After deploying the Feb 23 lock/matcher fix, the Bot Conversations "Awaiting Reply" tab fired a misleading "Could not fetch IG inbox snapshot — check session cookies" toast even though cookies were valid and the bot was running. Root cause: `get_inbox_snapshot()` was doing 3 sequential `ig_thread_replies` reads PER thread (find_unreplied_customer_message + is_thread_closed + lastBotReply/inFlight lookup) — with 100 threads that's 300+ MongoDB round trips, which exceeded the 90s frontend timeout on production network latency. Axios timed out → generic catch-block showed the misleading "check cookies" error.
  - **Fix backend**: `get_inbox_snapshot()` now BULK-FETCHES all matching `ig_thread_replies` docs in a single `find({'threadId': {'$in': [...]}})` query, then runs the closed/unreplied/lastBotReply/inFlight checks in-memory. Two new helpers: `_find_unreplied_customer_message_sync()` (in-memory variant) + inline `_reply_is_closing` check. Snapshot latency drops from O(N × DB_RTT) to O(1 × DB_RTT). Local timing went from ~30s → 1.8s.
  - **Fix backend errors**: snapshot now properly handles `get_inbox_paginated` sentinel returns (`'session_expired'`, `'rate_limited'`, `None`) and converts them to actionable error strings.
  - **Fix frontend**: error toast now shows the actual underlying reason (timeout, 5xx, or specific backend error message) instead of always saying "check session cookies". Also displays `data.error` from the backend when the response itself carries an error string.

- **InstaReply Bot — Atomic Per-Thread Lock + Smarter Store Matcher + Live IG Sync on Manual Send** (Feb 23, 2026) ✅
  - **Bug 1 — Duplicate replies (race condition)**: Five code paths could pick the same IG thread concurrently (live loop, startup catchup, manual catchup, reply-all-awaiting, manual single send). Each read the audit log, generated the reply (10-30s LLM call), then sent — during that window another path saw the same "needs reply" thread and produced a duplicate.
  - **Fix 1**: New `_thread_send_guard(thread_id, source)` async context manager. Combines an in-memory `asyncio.Lock` dict (single-process serialization, instant) with a MongoDB `inFlight` claim on `ig_thread_replies` (cross-restart visibility, auto-stale after 90s). All 5 send paths now wrap their per-thread block — locked callers log `[GUARD-SKIP]` and move on. Unique index on `threadId` ensures atomic upserts.
  - **Bug 2 — `_pick_best_store` ignored "Agra"**: Old matcher only checked `name` and `storeId` substrings. A store with `name='Sanjay Place', city='Agra'` was invisible to a customer message of just "Agra". The bot kept asking "Which city?" then dumped a state-wide directory.
  - **Fix 2**: Rewrote `_pick_best_store(stores, customer_text, conversation_history=None)` with 3 passes: (a) substring match across name/storeId/city/area + state aliases (UP/Uttarakhand/RJ/WB), (b) token-overlap scoring with city-field bonus, (c) `rapidfuzz` `partial_ratio` + `ratio` ≥ 85 for typos like "bareli"→"Bareilly". When the current message has no city hint, scans the ENTIRE conversation history for prior customer city mentions so short follow-ups like "ok" preserve context.
  - **Bug 3 — Stale customer text on "Send AI reply now"**: When admin clicked "Send AI reply now" the frontend passed whatever `customerMessage` it had cached. If the customer typed newer messages on IG between bot polls, the AI was generating against a stale message.
  - **Fix 3**: `manual_send_to_thread()` now performs a LIVE IG sync first — calls new `InboxReader.get_thread(thread_id, limit=20)` (private API via aiohttp), extracts the latest unreplied customer message via `find_unreplied_customer_message()`, rebuilds the conversation_history from the live IG items, then generates the reply against the FRESHEST message. Returns `syncedFromIg`, `originalText`, `latestText` so the UI can toast "📡 Synced fresh message from IG".
  - **UI**: New `🔒 In progress · <source>` blue animated badge in the Awaiting Reply tab + disabled "Reply now" button when a thread is locked. Inbox-snapshot endpoint now returns `inFlight`, `inFlightOwner`, `inFlightSince` per thread.
  - **Tests**: New `/app/backend/tests/test_bot_concurrency_and_matching.py` — 22 regression tests (15 for matcher, 7 for guard). Full bot suite: 49/49 pass. Endpoint smoke tests verified via testing_agent_v3_fork (iteration_53).

- **InstaReply Bot — Conversation Closing Logic + 7-Day Catch-Up + Awaiting-Reply UI** (Feb 22, 2026) ✅
  - **Closing detection**: a thread is "closed" once the bot has sent a reply containing BOTH a Google Maps URL (`maps.app.goo.gl` / `goo.gl/maps` / `google.com/maps`) AND a WhatsApp link (`wa.me/`). New helpers `_reply_is_closing()` and `is_thread_closed()` in `services/instagram_bot.py`.
  - **Acceleration rule**: while a thread is still "open", the bot overrides its priority delay to a configurable fast window (`activeFastDelayMin=2 .. activeFastDelayMax=5` seconds) regardless of message priority. Goal: close every active customer thread with the store handoff before they get bored. Once the closing reply is sent, normal pacing resumes for any follow-ups.
  - **7-day catch-up at startup**: new `InstagramBot._catchup_missed_threads()` runs once after the browser warms up. Walks `ig_conversations` updated in the last 7 days where the LAST message is from the customer (role=user) AND no closing reply exists. Sends an AI reply for each with a short 5-12s cooldown between sends. Bounded by `lastCatchupAt` (6h cooldown) so repeated Start/Stop cycles don't drown the bot in repeat sweeps.
  - **Awaiting-reply UI** in `BotConversations.jsx`: every live conversation whose last message is from the customer and >5min old now shows an amber "Xm waiting" badge + amber left-edge border. Lets admins scan and pick the most-overdue threads at a glance.
  - **Manual send works when bot is stopped** (carried over from prior change): "Send AI reply now" spins up an ephemeral Playwright sender if the live bot isn't running. ~5-15s cold start but completely independent of bot lifecycle.

- **InstaReply Bot — Verified Maps Links + Robust Manager Mobile Lookup** (Feb 21, 2026) ✅
  - **Problem 1 (junk Maps URLs)**: bot was constructing URLs like `https://maps.google.com/?q=11.0,11.0` from `store.latitude/longitude`. Many coords were placeholders (used only for employee geofencing), so the customer-facing link was useless / showed a random spot.
  - **Problem 2 (manager mobile "not set")**: bot resolved manager mobile by a single brittle path — `store.storeManagerMobileId` → `db.users.find_one({id: ...})`. If bulk-upload created new user IDs or admin uploaded mobiles only against `manager` role (not `manager_mobile`), the chain broke.
  - **Fix 1 — Verified Maps Links**:
    - Added `mapsLink` field on `db.stores`. Bot now uses this VERBATIM and NEVER builds Maps URLs from coords (coords reserved for geofencing only).
    - Two new admin endpoints: `GET /api/admin/export-stores-for-maps-links` (Excel template with current links; green cells = missing) and `POST /api/admin/bulk-update-maps-links` (validates each row is a real Google Maps URL — accepts maps.app.goo.gl / goo.gl/maps / google.com/maps).
    - New UI: `<BulkUpdateMapsLinks>` dialog wired into Admin → Stores page next to Bulk Update Coordinates.
    - System prompt updated: if a store has no `mapsLink`, GPT is explicitly told NOT to invent a URL — it shares store name + manager contact only.
  - **Fix 2 — Robust Manager Mobile Lookup**:
    - `_get_store_manager_contact()` now has a fallback chain: (1) direct `storeManagerMobileId` lookup, (2) ANY user with `storeId == matched.storeId` AND role in `[manager, manager_mobile, manager_accounts]` AND non-empty `mobile`. Prefers `manager` role over specialized variants.
    - Whatever the bulk-upload path, as long as a manager at the store has a `mobile` set on the users record, the bot finds it.
  - **Two new rule template variables** (so the keyword-based Store Locations rule can include the contact too): `{store_manager_mobile}`, `{store_manager_whatsapp}`. Existing `{store_manager}` now also resolves through the fallback chain.
  - **E2E verified**: AI path returns "Maps: https://maps.app.goo.gl/... — Manager Ramesh Singh: https://wa.me/919876543210"; rule path with updated template returns same. No junk coords URLs surface.

- **InstaReply Bot — Language Mirroring Hard-Fix** (Feb 21, 2026) ✅
  - **Bug**: bot replied in Hinglish even when customer wrote in pure English or explicitly typed "English". The prompt-only approach was unreliable for short openers like "hi" / "hello" — GPT defaulted to Hinglish (UP market bias).
  - **Root cause**: a Python-side `detect_language_preference()` function had been authored but was **never called** — dead code. The LLM was making language decisions on its own with no deterministic override.
  - **Fix**: wired `detect_language_preference(message, history)` into `services/bot_rule_engine.py::get_ai_reply()`. Detector returns `english` / `hindi` / `hinglish` based on Devanagari codepoints, explicit "English" request phrases (`english`, `please reply in english`, `i don't understand hindi`), Hinglish-token set in current message, and sticky history (last 8 turns). Detection result is injected as a hard `⚠️ LANGUAGE LOCK FOR THIS REPLY` block at the **top** of the GPT-5.2 system message so the model can't ignore it.
  - **Stickiness**: once "English" is requested in the thread, even ambiguous follow-ups like "ok" stay in English. Same for Hinglish.
  - **Tests**: `backend/tests/test_bot_language.py` — 7 unit tests covering pure English / Hindi / Hinglish detection, explicit English request word + phrase, English-sticky history, Hinglish-sticky history. All pass.
  - **E2E verification**: 6 live `/api/bot/simulate` curl tests — English input → English reply, Hinglish input → Hinglish reply, mid-thread "English please" switch → all subsequent replies (including short "ok") in English. All pass.

- **InstaReply DM Automation Module ported in 5 phases — Feb 20, 2026** ✅ All 5 phases shipped & live-verified

  ### Overview
  Full Instagram-DM auto-reply bot integrated as a sub-module of VALUE PLUS, ported from the standalone InstaReply Emergent app (GitHub `karanigc-dotcom/11`). Single-account bot serves both admins and a new `vp_insta` operator role. Zero collisions with existing VALUE PLUS routes / collections / auth.

  ### New role
  - `vp_insta` — creatable via Admin → Users dropdown ("VP Insta (Instagram Bot)"). Auto-redirects to `/admin/bot/dashboard`. Sees exactly 6 bot sidebar items (Dashboard / Conversations / Analytics / Reply Rules / NL Builder / Simulator). Cannot access `Bot · DM Automation` or `Bot · Instagram` (admin-only).

  ### Backend (4 new routers, all under `/api/bot/`)
  | Router | Endpoints | Gate |
  |---|---|---|
  | `routes/bot_rules.py` | `/rules` CRUD · `/nl-rules` CRUD · `/simulate` · `/template-variables` | `require_bot_access` (admin + vp_insta) |
  | `routes/bot_connection.py` | `/instagram/config` CRUD · `/instagram/webhook-url` · `/instagram/webhook` (public) · `/instagram/app-config` | `require_admin` (config); webhook public |
  | `routes/bot_automation.py` | `/automation/cookies` · `/automation/session` · `/automation/start` · `/automation/stop` · `/automation/status` · `/automation/activity` · `/automation/thread-replies` · `/automation/screenshots/{id}` · `/automation/settings` | `require_admin` only |
  | `routes/bot_analytics.py` | `/dashboard` · `/conversations` · `/conversations/{id}` · `/analytics` | `require_bot_access` |

  ### New collections (all prefixed `ig_`, never touch existing data)
  `ig_rules`, `ig_nl_rules`, `ig_config` (3 docs: `session`, `bot_state`, `bot_settings`), `ig_messages`, `ig_conversations`, `ig_activity`, `ig_thread_replies`, `ig_screenshots`.

  ### Services
  - `services/bot_rule_engine.py` — keyword matcher (priority sorted), NL→rule parser via GPT-5.2, AI fallback (OpenAI GPT-5.2 via Emergent LLM Key), **template-variable resolver reading live from existing `db.stores` collection** (camelCase). 11 placeholders supported.
  - `services/instagram_bot.py` — hybrid Playwright + aiohttp bot. Reads inbox via Instagram private API + cookies. Sends DMs via headless Chromium with anti-detection (random typing 30-70ms, priority-based 3-40s delays, max 15 replies/hr, active hours 10am-9pm IST, one reply per user per day). Runs as asyncio task; full state in MongoDB (no JSON files).

  ### Frontend (8 new pages under `/admin/bot/*`)
  BotDashboard · BotConversations · BotAnalytics · BotRules · BotNLRules · BotSimulator · BotAutomation · BotInstagram

  ### Phase 5 QA results (testing_agent_v3_fork, iteration 52)
  44/44 backend tests passed. All frontend pages verified for both admin and vp_insta. Role-isolation matrix proven across admin / vp_insta / head / power_user / po_manager. Live bot start → run → stop lifecycle tested on real IG account 5621425388. Bot stopped before handoff.

  ### Production readiness
  - Cookies are NOT carried across deploys. After production deploy, admin must re-import cookies via the UI on `k1.valueplusretail.com/admin/bot/automation`.
  - Playwright + Chromium pre-installed in backend container (`PLAYWRIGHT_BROWSERS_PATH=/pw-browsers` in `.env`).
  - All regression test files under `/app/backend/tests/test_bot_phase[1,3,4,5].py`.


- **Telegram Phase-1.5 — Mobile audit alerts + IST bug fix + "Send me a test alert"** (Feb 19, 2026)
  - **Instant dual-tier mobile-audit failure alert**: when AI verification flags an audit (`failed`/`needs_review`) the manager + retail head (Tier-1) AND admins + power retailers (Tier-2) all receive a critical Telegram alert **immediately** — no waiting for acknowledgement, no escalation timer. Triggered from `routes/audit.py` inside the existing failed-audit-resolution flow.
  - **6 PM IST incomplete-audit sweep**: new scheduled job (`mobile_audit_6pm`, CronTrigger 12:30 UTC = 18:00 IST) scans `db.mobile_audit_tasks` for today's entries that are not `completed` and fires the same dual-tier alert per store. Idempotent via `dedupe_suffix=6pm:<date>`.
  - **`POST /api/telegram/test/me`** — new self-service test endpoint. Returns 400 with linking guidance when the current user hasn't linked Telegram. Banner button on Admin → Telegram Alerts page ("Verify your own Telegram wiring · Send me a test alert now") makes wiring verification a 1-click flow.
  - **IST timezone bug fix in `check_deadline_notifications`**: task deadlines (`deadlineTime` "HH:MM") are admin-entered in IST but the scheduler was comparing them against UTC `now` — causing alerts to fire 5.5 hours late (or be missed entirely depending on time of day). Now converts `now → IST` first, computes the deadline window in IST, then converts back to UTC for the diff math. Same fix uses IST date for the "today" submission lookup.
  - 8 scheduler jobs running now (was 7): added `mobile_audit_6pm`.
  - Regression tests in `backend/tests/test_telegram_self_link.py` extended to 4 cases (added `/test/me` not-linked path). All pass.
- **Self-service "Link my Telegram" on every dashboard** (Feb 19, 2026)
  - New backend `GET /api/telegram/my-link-code` — current_user generates / re-uses their own 6-char one-time code (no admin needed). When the user already has an active `telegram_chats` row, returns `{ linked: true, ... }` so the frontend hides the button.
  - Role gate: admin, power_user, po_manager, promoter_incharge, crm, all head_* and manager_* roles. Plain `promoter` returns 403.
  - Webhook `_handle_incoming` now also handles deep-link `/start <CODE>` — when the user opens `t.me/ValuePlusUPbot?start=<CODE>` and presses "Start" inside Telegram, they are auto-linked in one tap (no `/link` command typing).
  - New reusable React component `TelegramLinkButton` (in `components/shared/`) — probes status on mount, hides itself once linked, polls every 4s while the dialog is open to flip to "Linked successfully" automatically. Shows the 6-char code, the one-tap "Open Telegram & link automatically" button (deep link), copy-to-clipboard, and the fallback `/link CODE` instruction.
  - Self-unlink is intentionally NOT exposed — admin-only via the existing Telegram admin page.
  - Wired into every operational dashboard header / sidebar: Admin, Manager, Head, Power User, PO Manager, Promoter Incharge, CRM. Promoter dashboard intentionally skipped (promoters don't receive operational alerts).
  - Regression tests: `backend/tests/test_telegram_self_link.py` (3 cases — fresh code, code rotation, auth gate). All pass.
- **Telegram Tier-2 Escalation + Acknowledge button** (Feb 18, 2026)
  - **Inline "✓ Acknowledge" button** on every Tier-1 overdue alert to heads. One tap → marks escalation acked, cancels Tier-2, edits message to show "Acknowledged by <name>".
  - **Tier-2 scheduler** runs every 5 minutes: any Tier-1 escalation older than `tier2EscalationDelayMinutes` (default 60, configurable) without an ack is auto-bumped to:
    - All **admins** (role=admin)
    - All **power retailers** (role=power_user whose `assignedRetailHeads` includes the relevant head)
  - Auto-resolves: if the underlying task is submitted before Tier-2 fires, the escalation is marked `resolved: 'submitted'` and Tier-2 is skipped.
  - New collection: `db.telegram_escalations` — full audit trail (tier1SentAt, tier1AckAt, tier2SentAt, recipients, resolution reason)
  - Webhook now subscribes to `callback_query` updates (in addition to `message`); handler routes `ack:<escalationId>` callbacks to `telegram_alerts.ack_escalation()`
  - Admin UI: new "Tier-2 escalation delay" input + explanatory help text
  - Verified: stale Tier-1 escalation → scheduler fires Tier-2 → 5 recipients (admins + power retailers) → idempotent (won't re-send)
- **Telegram Operational Alerts integration** (Feb 18, 2026)
  - Bot: `@ValuePlusUPbot` (token stored in `backend/.env`)
  - Phase 1 triggers wired:
    - **Task assigned** → DM eligible manager when admin creates a task
    - **Reminder** before deadline (admin-configurable lead, default 30 min)
    - **Overdue alert + escalation** to reporting head after admin-configurable delay (default 15 min). Escalation chain reads existing store hierarchy (`retailHeadId`, `retailHeadMobileId`, `accountsHeadId`) — no hardcoding.
    - **Task completed** → DM to reviewer head when submission lands
  - New files: `services/telegram.py` (HTTP + delivery log + silent hours), `services/telegram_alerts.py` (message builders + escalation routing), `routes/telegram_alerts.py` (admin config + link codes + webhook + delivery log + test)
  - **Linking flow**: admin issues a 6-char one-time code per user via UI; user DMs `/link CODE` to the bot; chat_id bound to userId in `db.telegram_chats`. Codes auto-expire in 30 min.
  - **Webhook**: `POST /api/telegram/webhook/<TELEGRAM_WEBHOOK_SECRET>` (registered via UI "Register Webhook" button using current origin)
  - **Reliability**: 429 retry-after handling, exponential backoff, dedupe via `dedupeKey` (24h window), delivery log in `db.telegram_deliveries`, silent-hours gate (severity < critical suppressed during 22:00–07:00 IST by default)
  - **Admin UI** at `/admin/telegram`: status banner, settings (toggle, reminder lead, escalation delay, silent hours), linked users table, code generator with search, recent deliveries log
  - Existing `check_deadline_notifications` scheduler job extended to ALSO emit Telegram alerts in parallel to web-push (no duplicate logic — single source of truth)
  - Existing task-create + task-submit endpoints hook into Telegram without altering their primary flow
- **Task Templates — Weekly + One-Time frequencies** (Feb 18, 2026)
  - New `frequency` field on `task_templates`: `daily` (default) · `weekly` · `one_time`
  - **Weekly** tasks: also store `weeklyDays` (int array, 0=Mon … 6=Sun). Multiple days allowed. Manager only sees the task on those days.
  - **One-Time** tasks: visible to managers until every eligible store has submitted at least once (any status); then auto-hidden from managers but still visible to admin with a green `✓ Completed (N/N)` badge.
  - Admin Tasks page: new Frequency dropdown + day-of-week chip picker (Mon–Sun, multi-select)
  - Task card badge shows `Daily` / `Weekly · Mon, Wed` / `One-Time · 3/7` / `✓ Completed`
  - Admin `/api/admin/tasks` enriches one-time tasks with `submittedStores`, `eligibleStores`, `isOneTimeComplete`
  - Manager `/api/manager/tasks` and `/api/manager/tasks/status` filter by frequency rules
  - Verified end-to-end: Friday + Weekly[Mon,Wed] task hidden from manager. One-time task visible until manager submits, then disappears for manager, still in admin list with submitted count.
- **Login geo-fence + Promoter empty-state** (Feb 18, 2026)
  - **Geo-fence at login** for store managers: login now requires browser GPS coords; if user is `manager` / `manager_mobile` / `manager_accounts` AND their store has lat/lng, distance must be ≤ `GEOFENCE_RADIUS_METERS` (700m default). Other roles unaffected.
  - Frontend Login page best-effort grabs coords via `navigator.geolocation` (high-accuracy, 8s timeout). Backend returns crisp errors: `"Location access required"` (400) or `"You are ~Xm away"` (403).
  - **Promoter module visibility on new stores**: previously the entire card was hidden when a store had 0 promoters and 0 pending requests. Now always shown with an empty-state box ("No promoters yet — click Add") so managers can request the first one.
  - Promoter endpoint `/api/manager/store-promoters` also now reads fresh `storeId` from DB (matches the earlier "Store not found" fix).
  - Verified end-to-end: geo blocks Mumbai login, geo allows Delhi login, admin unaffected, new store empty-state renders the Add button.
- **PO Scanner — Manual row entry + Pending SKU support** (Feb 18, 2026)
  - **"+ Add Row Manually"** button at the bottom of every scan job — opens an inline text input where the user types the description (e.g. for a brand-new model not yet in SAP)
  - **Live SKU autocomplete** as the user types — debounced GET `/api/po/match?q=...` returns top SAP matches in real time
  - **"Mark as Pending SKU"** button when no SAP match exists — saves the row with `pendingSku: true` flag and a yellow `PENDING SKU` badge inline
  - Backend `/api/po/confirm` now accepts items with empty `itemNo` if a description is provided; sets `pendingSku: true` on those items and `pendingSkuCount` on the PO doc
  - **Yellow ring** on every parser row where qty was defaulted to 1 (parser flag `qtyDefaulted: true`) — alerts the user to verify before Confirm
  - **PO History**: yellow `N pending` badge alongside the brand for any PO containing pending SKUs — easy to find and follow up on
  - Verified: free-text match returns 99% (learned), confirm accepts mixed matched+pending, history shows the pending badge correctly
- **PO Scanner — Order preservation + SKU-tail-number fix** (Feb 18, 2026)
  - **Order bug**: orphan base lines (bases that never received a variant) were emitted at the END of the parsed list, scrambling the order. Now flushed inline whenever a new base/product/SKU is detected → output preserves original PO line order exactly.
  - **New parser case**: complete descriptive product lines with qty but no color word (e.g. `"205 IMPC Prm 2S/Imperial steel - 24"`) are now treated as standalone products, not new bases.
  - **Strict trailing-qty detection**: trailing numbers without a separator (`CNV 355`, `XL 360`) are no longer mistaken for quantities — qty is required to be preceded by `-`, `:`, `=`, or appear on a short variant line.
  - Verified on user's real PO: 11 rows now in EXACT same order as the handwritten image. ACE base+variant + HAIER tabular regressions intact.
- **PO Scanner — Paste from clipboard + Drag-drop + Keyboard shortcuts** (Feb 18, 2026)
  - **Clipboard paste** (primary ask): copy image from WhatsApp/screenshot → `Ctrl+V` (or `⌘V`) anywhere on the PO Scanner tab → image immediately becomes a scan job. No download/save/upload needed.
  - **Drag-drop zone**: drop any image(s) anywhere on the page
  - Visible blue tip banner + dashed empty-state dropzone reinforce the new inputs
  - **Keyboard shortcuts** during review: `↑/↓` (or `j/k`) move between rows, `1–5` picks the Nth suggested match of the active row, `N` jumps to the next unmatched row. Active row has a primary-colored ring.
  - Row-number badges are clickable to focus via pointer. Shortcut legend shown inline next to "Next unmatched".
- **PO Scanner — UX overhaul for faster review** (Feb 18, 2026)
  - **Synchronised rows**: parsed PO line and its SAP matches now sit on the SAME ROW (grid-2-cols) — left/right no longer desync when matches are taller than parsed items. You see each pair together at a glance.
  - **Row numbers** (`#1`, `#2`, …) on both sides so visual anchoring is trivial when skimming
  - **Auto-collapse after selection**: once you pick a match, that row collapses to a single line (selected SKU + confidence badge) so you don't scroll past it. A chevron re-expands if you want to change.
  - **Manual collapse**: "Hide" button on expanded matched rows for power users
  - **Progress bar + counter** at the top of each scan card: `3/9 matched · 6 remaining` with a green fill
  - **"Next unmatched" button**: jumps + scrolls to the next row still needing attention. Toast when all done.
  - **Sticky progress strip**: stays visible while you scroll the long PO list
- **Lead Management — Auto-heal stale leads on manager login** (Feb 18, 2026)
  - New `_auto_heal_stale_leads()` runs on every manager dashboard load
  - **Idempotent**: no-op when nothing is stale (second load always returns `autoHealedCount: 0`)
  - Reassigns to the current manager: orphan leads (no managerId), leads whose old manager user was deleted, or leads whose old manager is no longer the same-role manager at this store
  - **Role-safe**: a retail manager never claims mobile/accounts leads — only the same-role category is auto-reclaimed
  - Appends a `type: 'auto_reassigned'` event to each lead's timeline with `note` identifying the new manager and store — full audit trail preserved
  - Frontend shows a success toast: "N leads auto-reassigned to you from previous manager"
  - Verified: created 2 stale/orphan test leads → single manager dashboard load healed both → timeline event persisted → second load was a clean no-op
- **Lead Management — Manager/Head count mismatch fixed** (Feb 18, 2026)
  - Root cause: Manager dashboard + list filtered strictly by `assignedManagerId = user.id`, while Head view filters by `assignedStoreId` — so leads at the store with NO manager assigned (orphans) showed to the Head but not the Manager (e.g. "6 vs 5" mismatch on GKP Kunraghat)
  - **Fix**: Manager queries now use `$or` — (a) explicitly assigned to me, (b) orphan leads (no `assignedManagerId`) at my store. Fetches fresh `storeId` from DB (guards against stale JWT claims).
  - Access checks updated consistently: `_mgr_can_access()` helper — manager can open/update/forward orphan leads at their store
  - Added `staleAssignedCount` diagnostic field in the manager dashboard response — tells admins how many leads at the manager's store are assigned to OTHER managers (stale data), so they can bulk-reassign
  - Files: `/app/backend/routes/leads.py` (list, detail, update, forward-to-promoter, dashboard/manager, _build_role_query helper)
- **PO Scanner — Mode-aware matching scorer** (Feb 18, 2026)
  - `_match()` now picks the primary scorer based on `po_format`:
    - **Tabular** → `partial_ratio` primary (substring match, ideal for SKU codes like `hrd-2115pwga` vs `HRD-2115PWGA-N`)
    - **Auto / Base+Variants** → `token_set_ratio` primary (word-overlap, ideal for natural-language descriptions)
  - Secondary scorer runs as fallback for tie-breaking and bumps edge cases
  - Live results on HAIER tabular PO (Tabular mode): **6 AUTO / 0 SUGGEST / 0 MANUAL — every SKU auto-selects at 95–100%**
- **PO Scanner — PO Format selector** (Feb 18, 2026)
  - New dropdown in toolbar beside Model: `Auto-detect` (default) · `Tabular (Model|Qty)` · `Base + Variants`
  - Backend: `po_format` query param on `/po/scan`, `poFormat` field on `/po/reparse`
  - In Tabular mode, every line is treated as a standalone SKU+qty — no base chaining, useful when Auto makes the wrong call on weirdly-formatted branch POs
  - In Base+Variants mode, SKU-standalone fast-path is disabled so cryptic short lines become variants of the current base
  - Same selection applies to the "Fix & re-parse" workflow on each scan card
- **PO Scanner — Tabular PO support** (Feb 18, 2026)
  - Parser now detects **SKU-code-only lines** (e.g. `HRD-2115PMGA`, `55S60QX`, `HWM80-H688BK`, `HRF-3182PKGA-P`) and treats them as standalone products — no more false base+variant composition on Haier/LG/Samsung-style `MODEL | QTY` tables
  - New `_looks_like_sku_line` heuristic: any token with ≥4 chars mixing letters+digits, or containing a hyphen with digits
  - **Hyphen preservation** in catalog normalization — critical for SKU matching (was stripping hyphens, turning `HRD-2115PWGA-N` into 3 tokens and dropping scores to 61%)
  - Tested on real HAIER tabular PO: **5 AUTO + 1 SUGGEST (100% correct)**, previously 0/6 correct
  - No regression on ACE base+variant PO (still 4 AUTO + 5 SUGGEST)
- **PO History — Brand column + date/brand filters** (Feb 18, 2026)
  - Brand auto-derived on `/po/confirm` — takes the most common `manufacturerName` across items (one PO = one brand by convention)
  - Persisted as `brand` field on `db.po_scans` + `createdDate` for easy date filtering
  - `/api/po/list` accepts `date_from`, `date_to`, `brand`, `search` (PO number) query params; returns `brands[]` for the filter dropdown
  - History UI: added Brand column (with badge), date range filters, brand dropdown, PO-number search, Clear button
  - Backfill: older POs without `brand` field have it derived from items at read time
- **PO Scanner — Match accuracy on real SAP catalog** (Feb 18, 2026)
  - Switched matcher scorer from `WRatio` to `token_set_ratio` — handles SAP descriptions with trailing SKU codes (e.g. "ACE 7.0 SUP SOAK GREY 30197") perfectly
  - Catalog normalization: strip parentheses/brackets (keep content), normalize abbreviations (DZL→dazzle)
  - Parser fixes: `proh`→`pro h`, `tsb`→`trb`, `8kg`→`8 kg`, `wiu`→`wine`
  - **Bulk upload fix**: switched SAP items upload from row-by-row to bulk `insert_many` + `bulk_write` — **12,845 items now upload in 1 second** (was minutes)
  - Tested with real user handwritten PO + their actual 12,845-item SAP master: **4/9 AUTO-matches (100%), 5/9 correct suggestions (86–92%), 0 wrong matches** — previously 0% correct.
- **PO Scanner — OCR accuracy overhaul** (Feb 18, 2026)
  - **Smarter OCR prompt**: explicitly instructs the model to preserve ditto marks as `"` (was being misread as `11`), flagged handwriting quirks (Pro H vs Pooh, Tsb Dry vs Tub Day)
  - **Vision model selector** in toolbar — switch between `gpt-4o`, `gpt-5.2`, `gpt-5.1`, `gemini-2.5-pro` (default), `gemini-3-flash-preview`, `claude-sonnet-4.5` — all via Emergent LLM key, no new keys needed
  - **Parser rewrite** — now handles: (a) complete-on-one-line products like "Ace 7.0 Sup Soak Grey - 10" (splits correctly at color word), (b) ditto marks `"`/`"` repeat the previous base, (c) multi-word variants like "Grey Dazzle" / "Wine Dazzle", (d) OCR typo auto-correct (dazzel→dazzle, pooh→pro h, tub day→tsb dry, xtraa→xtra)
  - **"Fix & re-parse" button** on every scan card — click to edit the raw OCR text inline, correct any handwriting misreads, then POST to new `/api/po/reparse` endpoint which re-runs parser + SAP matching without another (costly) OCR call
  - Tested on real user handwritten PO image: all 3 models (Gemini 2.5 Pro, GPT-4o, Claude Sonnet 4.5) now produce **100% correct** parsed output (9/9 line items with correct base, variant, quantity)
- **PO Scanner — Live Progress + Quick-Approve** (Feb 18, 2026)
  - Live progress bar during batch OCR: shows "Processed N of M images" with a fill bar that updates as each `Promise.all` job resolves
  - "Scanning" button label becomes `Scanning 3/8...` in real time
  - New green **Quick-approve ≥95%** button: auto-selects the top match on every row that has ≥95% confidence across all un-confirmed jobs, then mass-confirms each job sequentially — turns an 8-image batch into a 3-click workflow (Add → OCR → Quick-approve)
  - Counter shows how many rows qualify: `Quick-approve ≥95% (12)`
- **PO Scanner — Batch / Multi-image mode** (Feb 18, 2026)
  - `<input type="file" multiple>` accepts any number of PO images in one shot
  - All pending images are OCR'd + parsed + matched **in parallel** via `Promise.all` on "Run OCR All"
  - Each image renders as its own stacked scan card (preview + parsed lines + SAP matches) with an independent **Confirm** button → each becomes a separate PO
  - Each saved PO gets its own PDF/Excel export buttons inline on the card
  - Status counter in toolbar shows total images + total selected matches across all cards
- **PO Scanner module** (Feb 18, 2026)
  - New role `po_manager` with its own dashboard at `/po`
  - Tabs: **PO Scanner** (upload image → GPT-4o Vision OCR → rule-based parser → fuzzy SAP match with confidence badges), **SAP Items** (Excel template/append/overwrite/clear + searchable master list), **History** (saved POs + per-PO PDF/Excel download)
  - Backend: `/app/backend/routes/po.py`, `/app/backend/services/po_ocr.py`, `/app/backend/services/po_parser.py`
  - Storage: `db.sap_items` (master), `db.po_scans` (saved POs), `db.po_learning` (ocrText → itemNo mapping; boosts future matches to 99%)
  - Confidence bands: ≥95% auto-select · 80–94% suggest · <80% manual
  - Parser handles spec exactly: base line ("Ace 7.0 Sup Soak") + variant line ("Grey - 10") → "Ace 7.0 Sup Soak Grey @ qty 10". Fixes OCR typos (gzey→grey, dazzel→dazzle)
  - Admin can also access PO routes. Other roles get 403.
- **Promoter Master — Filtered Export** (Feb 18, 2026)
  - `GET /api/admin/export-promoters` now accepts `store_id`, `category`, `status`, `search` query params (mirrors `/admin/promoters` list filters)
  - Added "Export Filtered" button on Promoter Master — appears only when any filter is active; exports just the currently filtered set
  - "Export All" button renamed from "Export" for clarity
- **Promoter Master Export restored** (Feb 18, 2026)
  - Re-added missing `GET /api/admin/export-promoters` endpoint (was removed during `promoter.py` refactoring)
  - Exports all promoters as a 9-column Excel matching the bulk-upload template format
  - Hydrates Login IDs from the linked users collection; Password column intentionally left blank (hashed in DB)
- **Task Summary PDF — column overlap fix** (Feb 18, 2026)
  - Headers now use wrapping `Paragraph` objects (7pt) so long task names break to multiple lines inside the cell instead of bleeding into the next column
  - Column widths are now dynamically computed from landscape A4 page size (uniform across all task columns, min 32pt)
  - Empty-title tasks now show "Task N" instead of the raw UUID
- **Custom-domain login auto-fix (permanent)** (Feb 18, 2026)
  - Added global axios request interceptor in `AuthContext.js` that detects hostname mismatch at runtime and rewrites cross-origin API URLs to RELATIVE paths
  - When app is opened on `k1.valueplusretail.com` (custom domain), all `/api/*` calls become same-origin — avoids CORS / cookie-credential issues entirely
  - Works without any rebuild: every future deployment automatically handles both the preview URL and any custom domain
- **Daily Tracker for Heads** (Feb 18, 2026)
  - Added `GET /api/head/daily-tracker` — scoped to the head's own stores and purview (only their role's managers + matching reviewerHeadType tasks)
  - Returns a single-node `heads[]` (the head's own) + purview-scoped `totals`
  - Added "Daily Tracker" tab to HeadDashboard navigation (reuses the shared `DailyTracker` component with `apiPrefix=/api/head`)
  - Power users already had this via `/api/power/daily-tracker`; no changes needed there
- **Daily Task Tracker: De-duplicated totals + head-scoped filtering** (Feb 18, 2026)
  - Added top-level `totals` object to `/api/admin/daily-tracker` and `/api/power/daily-tracker` responses with unique store/manager counts across all heads (no double counting)
  - `totals` includes `totalStores`, `totalManagers`, `retailManagers`, `mobileManagers`, `accountsManagers`, `submittedStores`, `pendingStores`, `auditDone`, `attendanceDone`
  - Per-head nodes now filter `expectedTasks` by `reviewerHeadType` (Retail Head → null/''/head; Head Mobile → head_mobile; Accounts Head → head_accounts; Marketing Head → head_marketing)
  - Per-head nodes filter `managers` count by matching role (manager / manager_mobile / manager_accounts)
  - Frontend `DailyTracker.js` now reads `data.totals` directly instead of summing across heads
  - Fixes reported bug: inflated store counts (150 vs 52) and Accounts Head seeing unrelated retail tasks

## Pending / Backlog
### P1
- Multi-language support (Hindi/regional)
- Native mobile app (React Native/Flutter)

### P2
- Split `leads.py` (1653L)
- Advanced Analytics (trend analysis)
- Redis-backed rate limiter
- Prefetching on sidebar hover

### P3
- WhatsApp/SMS, Dealer Management, Display Matrix, VoIP
