"""One-shot: fix the 10 AI-imported rules so they match the actual SAP
sales taxonomy in `sales_transactions`. Run from /app:
    python scripts/fix_incentive_rules_categories.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))

from core.database import db


# (rule.name → fixed categories + fixed productDescs)
RULE_FIXES = {
    'AC per Cooler Incentive':       (['COOLING PRODUCTS'], ['AIR CONDITIONER']),
    'Cooler Incentive Slabs':        (['COOLING PRODUCTS'], ['ROOM COOLER', 'WATER COOLER']),
    'Commercial Refrigeration Incentive': (['COOLING PRODUCTS'], ['COMMERCIAL REF']),
    'Water Purifier Incentive':      (['KITCHEN HOME APPLIANCES'], ['WATER PURIFIER']),
    'Inverter & Battery Incentive':  (['KITCHEN HOME APPLIANCES'], ['INVERTER']),
    'Closed Brand Water Heater Incentive': (['KITCHEN HOME APPLIANCES'], ['WATER HEATER', 'ROOM HEATER']),
    'Mobile EOL Penalty':            (['MOBILE & IT PRODUCTS'], ['MOBILE HANDSET']),
    'AV Panel Audio Attachment Penalty': (['AUDIO & VIDEO'], []),
    'SHA Product Incentive':         (['KITCHEN HOME APPLIANCES'], ['KITCHEN APPLIANCES', 'PERSONAL APPLIANCES', 'FAN', 'ELECTRIC IRON', 'STABILIZER']),
    'Solar Unit Incentive Scheme':   (['SOLAR'], []),
}

# Extend validity so FY 2026 (Apr 2026 - Mar 2027) is fully covered.
# Keep validFrom permissive so old months still calc.
NEW_VALID_FROM = '2023-11-01'
NEW_VALID_TO   = '2027-03-31'


async def main():
    fixed = missing = 0
    for name, (cats, descs) in RULE_FIXES.items():
        rule = await db.incentive_rules.find_one({'name': name}, {'_id': 0, 'id': 1})
        if not rule:
            print(f'  ! Rule not found: {name}')
            missing += 1
            continue
        update = {
            'categories':   cats,
            'productDescs': descs,
            'category':     cats[0] if cats else '',   # legacy v1 single field
            'validFrom':    NEW_VALID_FROM,
            'validTo':      NEW_VALID_TO,
        }
        r = await db.incentive_rules.update_one(
            {'id': rule['id']}, {'$set': update},
        )
        if r.modified_count:
            fixed += 1
            print(f'  ✓ {name:45s} → {cats[0]:25s} desc={descs}')
    print(f'\n{fixed}/{len(RULE_FIXES)} rules updated · {missing} not found')


if __name__ == '__main__':
    asyncio.run(main())
