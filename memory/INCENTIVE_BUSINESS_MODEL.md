# Reverse-engineered: VALUE PLUS Manual Incentive Calculation (Mar 2026)

## Source files
- `Incentive working. - FOR SM & DM.xlsx` (Working sheet — 19,680 sales rows × 46 cols)
- `Incentive working.xlsx` (similar, 54 cols — extended)
- `Weekly Incentive Dashboard.xlsx` (Promoter + SM&DM summaries)

## Working sheet — column layout (master)
| Col | Header | Meaning |
|----:|--------|---------|
| 0 | InvNo | Bill number |
| 1 | InvDate | |
| 2 | Branch | Store code |
| 3 | BranchName | |
| 4 | CustomerGroup | |
| 5-6 | CusCode/Name | |
| 7 | **Brand** | Filter key |
| 8 | **ItemGroup** | SAP category |
| 9 | Itemcode | |
| 10 | Item/Service Description | |
| 11 | **ProdDesc** | Product type (AIR CONDITIONER etc.) |
| 12 | **CharDesc** | Sub-type (INVERTER SPLIT AC etc.) |
| 13 | **Capacity** | "1.3T TO 1.7T" |
| 14 | **Specification** | "INVERTER INDOOR UNIT" |
| 15 | **EOL** | `E` = EOL, `P` = Promotion, `N` = Normal |
| 16 | Quantity | (negative for returns) |
| 17 | **TaxableValue** | base for % calcs |
| 18 | Value | salesValue (incl. tax) |
| 22 | PstGSTRate | |
| 23 | **MOP3/LSP** | Landed selling price = dealer cost |
| 24 | **MOP1/VSP** | Value selling price = list |
| 25 | Stores | |
| 26 | **Category** | Derived bucket key |
| 27 | Mobile/Other | Sub-classifier |
| **28-40** | **13 incentive buckets** (formula cols) | one ₹ value per rule |
| 41 | Total Incentive Except EOL | =SUM(28..38)+39 |
| 44 | Amount | Final |

## 13 Incentive Buckets — EXACT MANUAL FORMULAS

| # | Bucket | Mechanism | Rate | Trigger filter |
|--:|--------|-----------|-----:|----------------|
| 28 | **Mobile & CHA (Extended Warranty)** | `% × taxableValue` | **5.084 %** (avg; range 1.5%–6%) | category=EXTENDED WARRANTY, brand ∈ {ONSITE GO, LG BEST CARE, SAMSUNG CARE} |
| 29 | **Safestab** | flat per unit | **₹100/unit** | brand=SAFESTAB, productDesc=STABILIZER |
| 30 | **V-Guard Stabilizer** | flat per unit | **₹50/unit** | brand=V-GUARD, productDesc=STABILIZER |
| 31 | **JBL** | slab by salesValue | **₹100** if val<15k · **₹150** if val≥15k | brand=JBL, category=AUDIO & VIDEO |
| 32 | **Havells Water Purifier** | slab by salesValue | **₹100** if val<11k · **₹200** if val≥22k | brand=HAVELLS, productDesc=WATER PURIFIER |
| 33 | **LG Water Purifier** | flat per unit | **₹200/unit** | brand=LG, productDesc=WATER PURIFIER |
| 34 | **Eureka Forbes WP** | slab by salesValue | **₹100/₹200** | brand=EUREKA FORBES, productDesc=WATER PURIFIER |
| 35 | **Inverter & Digital UPS** | slab by salesValue | **₹100** small · **₹250** mid · **₹1000** high | brands={V-GUARD, LUMINOUS}, productDesc=INVERTER |
| 36 | **AC** | flat per unit | **₹400/unit** | productDesc=AIR CONDITIONER, brand ∉ CLOSED/EOL_AC list |
| 37 | **EOL AC** | flat per unit | **₹500/unit** | productDesc=AIR CONDITIONER, brand ∈ {MITSUBISHI ELECTRIC, PANASONIC, …} |
| 38 | **CLOSED BRAND** | per-brand flat | IFB WM=**₹1,000** · RACOLD WH=**₹500** | specific brand-product pairs |
| 39 | **CRITICAL EOL** | `% × taxableValue` | **EXACT 1.5 %** | brand ∈ {BLUESTAR, HITACHI, PANASONIC}, eol='E' |
| 40 | **EOL (universal)** | `% × taxableValue` | **EXACT 0.5 %** | eol='E', ANY brand/category (29 brands) — universal topper on every EOL line |

## Role hierarchy (decoded from SM & DM sheet)

```
Per store:
  Promoter (ISD)        — earns per-line (cols 28..40 above)
  Store Manager (SM)    — gets 90% of (sum of promoter incentives at this store)
  Billing Executive     — gets 10% of (sum of promoter incentives at this store)
  Mobile & IT SM        — separate pool for Mobile&IT category only
  Mobile & IT DM        — supervises Mobile&IT across stores

Cross-store / supervisory:
  Digital Manager (DM)  — supervises a cluster of stores
  Retail Head           — already exists
```

Plus store-level bonuses (NOT per-line):
- **Store Performance Incentive** — flat, gated on YoY growth %
- **Growth in CEHA vs Mar'25** — extra payout when growth%>X
- **Solar Incentive** — separate pool from Solar sales

## March 2026 — Manual totals to match (from Promoter Incentive header row)
| Bucket | Manual total |
|--------|-------------:|
| Total Incentive | ₹11,30,339 |
| EW | ₹1,41,423 |
| EOL | ₹3,95,077 |
| Critical EOL | ₹14,749 |
| Stabilizer | ₹36,700 |
| JBL | ₹5,100 |
| Aisen Panel | ₹30,500 |
| Water Purifier | ₹33,600 |
| Inverter & Battery | ₹23,700 |
| SHA (Bajaj+Havells) | ₹1,04,040 |
| AC | ₹2,06,400 |
| EOL AC | ₹6,000 |
| Mobile & IT | ₹1,33,050 |

SM & DM split (from SM & DM sheet):
- Total Promoter Incentive: ₹9,58,275
- Store Manager (90 %): ₹7,77,182
- Billing Executive (10 %): ₹82,123
- Mobile & IT SM: ₹38,075
- Mobile & IT DM: ₹14,150
