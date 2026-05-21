"""Compare March 2026 system payouts against the manual Excel bucket totals.

Run AFTER `python scripts/build_excel_matching_rules.py` + recalculate-incentives.
Outputs a per-bucket delta table so we can pinpoint which rules need tuning.
"""
import asyncio
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))
from core.database import db   # noqa: E402

# Manual totals (from /app/memory/INCENTIVE_BUSINESS_MODEL.md)
MANUAL = {
    'Extended Warranty':       141423,
    'AC (₹400/unit)':          206400,
    'EOL AC (₹500/unit)':        6000,
    'Critical EOL (1.5%)':      14749,
    'Universal EOL (0.5%)':    395077,
    'Stabilizer':               36700,
    'JBL':                       5100,
    'Aisen Panel':              30500,
    'Water Purifier':           33600,
    'Inverter & Battery':       23700,
    'SHA Bajaj+Havells':       104040,
    'Mobile & IT':             133050,
    'Closed brands':                 0,
}
MANUAL_GRAND = 1130339

RULE_TO_BUCKET = {
    'EW Mobile/CHA — 5.084% of taxable': 'Extended Warranty',
    'Safestab Stabilizer — ₹100/unit': 'Stabilizer',
    'V-Guard Stabilizer — ₹50/unit': 'Stabilizer',
    'JBL Speakers — slab': 'JBL',
    'Havells Water Purifier — slab': 'Water Purifier',
    'LG Water Purifier — ₹200/unit': 'Water Purifier',
    'Eureka Forbes Water Purifier — slab': 'Water Purifier',
    'Inverter & UPS (V-Guard / Luminous) — slab': 'Inverter & Battery',
    'AC — ₹400/unit standard': 'AC (₹400/unit)',
    'EOL AC — ₹500/unit (closed-list brands)': 'EOL AC (₹500/unit)',
    'IFB Washing Machine — ₹1000/unit (closed brand)': 'Closed brands',
    'Racold Water Heater — ₹500/unit (closed brand)': 'Closed brands',
    'Critical EOL — 1.5% of taxable (BLUESTAR / HITACHI / PANASONIC)': 'Critical EOL (1.5%)',
    'Universal EOL — 0.5% of taxable (additive topper)': 'Universal EOL (0.5%)',
    'Aisen LED Panel — ₹150/unit (preliminary)': 'Aisen Panel',
    'Mobile & IT — ₹100/unit (preliminary)': 'Mobile & IT',
    'SHA Bajaj+Havells — ₹150/unit (preliminary)': 'SHA Bajaj+Havells',
}


async def main():
    rows = await db.promoter_monthly_incentives.find(
        {'month': '2026-03'}, {'_id': 0},
    ).to_list(10000)
    total = sum(r.get('totalIncentive', 0) for r in rows)

    bucket = defaultdict(float)
    bucket_units = defaultdict(int)
    unmapped = defaultdict(float)
    for r in rows:
        for b in r.get('categoryBreakdown', []) or []:
            rn = b.get('ruleName') or ''
            amt = b.get('incentive', 0)
            qty = b.get('qualifiedQty', 0)
            target = RULE_TO_BUCKET.get(rn)
            if target:
                bucket[target] += amt
                bucket_units[target] += qty
            else:
                unmapped[rn] += amt

    print('═══════════════════════════════════════════════════════════════════════════')
    print('  March 2026 — System Recalc vs Manual Excel Bucket Totals')
    print('═══════════════════════════════════════════════════════════════════════════')
    print(f'  Promoters paid:     {len(rows)}')
    print(f'  Grand total (sys):  ₹{total:>14,.0f}')
    print(f'  Grand total (man):  ₹{MANUAL_GRAND:>14,.0f}')
    print(f'  Parity:             {100*total/MANUAL_GRAND:.1f}%')
    print()
    print(f"  {'Bucket':<28s} {'System':>13s} {'Units':>7s} {'Manual':>13s} {'Δ':>13s} {'%':>7s}")
    print(f"  {'─'*28} {'─'*13} {'─'*7} {'─'*13} {'─'*13} {'─'*7}")

    all_buckets = sorted(set(MANUAL) | set(bucket))
    for b in all_buckets:
        s, m = bucket.get(b, 0), MANUAL.get(b, 0)
        delta = s - m
        pct = (100*s/m) if m else (0 if s == 0 else 999)
        u = bucket_units.get(b, 0)
        flag = '✓' if abs(delta) < 5000 else ('!' if abs(delta) > 30000 else '~')
        print(f'  {flag} {b:<26s} ₹{s:>11,.0f} {u:>7,.0f} ₹{m:>11,.0f} ₹{delta:>+11,.0f} {pct:>6.1f}%')

    if unmapped:
        print()
        print('  Unmapped rules (not in dict — extend RULE_TO_BUCKET if needed):')
        for n, v in sorted(unmapped.items(), key=lambda x: -x[1]):
            print(f'     ₹{v:>10,.0f}  {n!r}')


if __name__ == '__main__':
    asyncio.run(main())
