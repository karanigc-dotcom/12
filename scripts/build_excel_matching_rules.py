"""Build the 13 incentive rules that EXACTLY match the manual VALUE PLUS Excel
master workbook (see /app/memory/INCENTIVE_BUSINESS_MODEL.md).

Run: `python /app/scripts/build_excel_matching_rules.py`

After building, run /admin/recalculate-incentives for the target month and
compare per-bucket totals against the manual Excel header values.
"""
import asyncio
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))
from core.database import db   # noqa: E402


# Tag every rule we manage from this script so we can wipe + rebuild cleanly.
SOURCE_TAG = 'valueplus-mar2026-baseline'

# (rule_name, rule_dict)  — order matters only for human readability.
# NB: per-line rate sources are documented column-by-column in
# /app/memory/INCENTIVE_BUSINESS_MODEL.md
RULES = [
    # ── Bucket 28 — Mobile & CHA Extended Warranty ──────────────────────
    {'name': 'EW Mobile/CHA — 5.084% of taxable',
     'incentiveType': 'percent_taxable',
     'applicableTo': 'promoter',
     'categories': ['EXTENDED WARRANTY'],
     'brands': ['ONSITE GO', 'LG BEST CARE', 'SAMSUNG CARE'],
     'promoterRate': 5.084},

    # ── Bucket 29 — Safestab ─────────────────────────────────────────────
    {'name': 'Safestab Stabilizer — ₹100/unit',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['STABILIZER'],
     'brands': ['SAFESTAB'],
     'promoterRate': 100},

    # ── Bucket 30 — V-Guard Stabilizer ───────────────────────────────────
    {'name': 'V-Guard Stabilizer — ₹50/unit',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['STABILIZER'],
     'brands': ['V-GUARD'],
     'promoterRate': 50},

    # ── Bucket 31 — JBL slab by sales value ──────────────────────────────
    {'name': 'JBL Speakers — slab',
     'incentiveType': 'slab_sales_value',
     'applicableTo': 'promoter',
     'categories': ['AUDIO & VIDEO'],
     'brands': ['JBL'],
     'slabs': [
         {'minValue': 0,     'payoutFlat': 100},
         {'minValue': 15000, 'payoutFlat': 150},
     ]},

    # ── Bucket 32 — Havells Water Purifier slab ──────────────────────────
    {'name': 'Havells Water Purifier — slab',
     'incentiveType': 'slab_sales_value',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['WATER PURIFIER'],
     'brands': ['HAVELLS'],
     'slabs': [
         {'minValue': 0,     'payoutFlat': 100},
         {'minValue': 22000, 'payoutFlat': 200},
     ]},

    # ── Bucket 33 — LG Water Purifier ────────────────────────────────────
    {'name': 'LG Water Purifier — ₹200/unit',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['WATER PURIFIER'],
     'brands': ['LG'],
     'promoterRate': 200},

    # ── Bucket 34 — Eureka Forbes WP slab ────────────────────────────────
    {'name': 'Eureka Forbes Water Purifier — slab',
     'incentiveType': 'slab_sales_value',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['WATER PURIFIER'],
     'brands': ['EUREKA FORBES'],
     'slabs': [
         {'minValue': 0,     'payoutFlat': 100},
         {'minValue': 17000, 'payoutFlat': 200},
     ]},

    # ── Bucket 35 — Inverter & Digital UPS slab ──────────────────────────
    {'name': 'Inverter & UPS (V-Guard / Luminous) — slab',
     'incentiveType': 'slab_sales_value',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['INVERTER'],
     'brands': ['V-GUARD', 'LUMINOUS'],
     'slabs': [
         {'minValue': 0,    'payoutFlat': 100},
         {'minValue': 8000, 'payoutFlat': 250},
         {'minValue': 30000, 'payoutFlat': 1000},
     ]},

    # ── Bucket 36 — Standard AC (₹400/unit) — ALL brands except EOL list ──
    # The EOL-AC and CLOSED brand rules override this for specific brands;
    # because the calc engine's `find_best_rule` picks the highest-specificity
    # (brand match beats category match), this fires only for the rest.
    {'name': 'AC — ₹400/unit standard',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['COOLING PRODUCTS'],
     'productDescs': ['AIR CONDITIONER'],
     'promoterRate': 400},

    # ── Bucket 37 — EOL AC (MITSUBISHI / PANASONIC / etc.) ───────────────
    {'name': 'EOL AC — ₹500/unit (closed-list brands)',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['COOLING PRODUCTS'],
     'productDescs': ['AIR CONDITIONER'],
     'brands': ['MITSUBISHI ELECTRIC', 'PANASONIC'],
     'promoterRate': 500},

    # ── Bucket 38 — CLOSED BRAND, per-brand-product ──────────────────────
    {'name': 'IFB Washing Machine — ₹1000/unit (closed brand)',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['HOME APPLIANCES'],
     'productDescs': ['WASHING MACHINE'],
     'brands': ['IFB'],
     'promoterRate': 1000},
    {'name': 'Racold Water Heater — ₹500/unit (closed brand)',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['WATER HEATER'],
     'brands': ['RACOLD'],
     'promoterRate': 500},

    # ── Bucket 39 — CRITICAL EOL — 1.5% × taxableValue ───────────────────
    {'name': 'Critical EOL — 1.5% of taxable (BLUESTAR / HITACHI / PANASONIC)',
     'incentiveType': 'percent_taxable',
     'applicableTo': 'promoter',
     'brands': ['BLUESTAR', 'HITACHI', 'PANASONIC'],
     'eolFlagsIn': ['E'],
     'additive': True,    # fires ON TOP of the primary AC/etc bucket
     'promoterRate': 1.5},

    # ── Bucket 40 — UNIVERSAL EOL topper — 0.5% × taxableValue ───────────
    # This rule fires on EVERY eol='E' line across ALL brands. In the manual
    # workbook it's an ADDITIVE topper on top of whatever the main bucket
    # paid (₹400 AC + ₹182 EOL etc.).
    {'name': 'Universal EOL — 0.5% of taxable (additive topper)',
     'incentiveType': 'percent_taxable',
     'applicableTo': 'promoter',
     'eolFlagsIn': ['E'],
     'additive': True,    # critical — must fire alongside primary rule
     'promoterRate': 0.5},

    # ── PRELIMINARY DRAFT BUCKETS (rate inferred from manual totals ÷ qty) ──
    # User has the exact rates in the original Excel — fine-tune from the UI
    # once parity check surfaces the delta.

    # ── Bucket 41 — Aisen LED Panel (~₹147/unit; manual: ₹30,500 ÷ 207qty)
    {'name': 'Aisen LED Panel — ₹150/unit (preliminary)',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['AUDIO & VIDEO'],
     'productDescs': ['PANEL'],
     'brands': ['AISEN'],
     'promoterRate': 150},

    # ── Bucket 42 — Mobile & IT (~₹96/unit; manual: ₹1,33,050 ÷ 1383qty handsets)
    {'name': 'Mobile & IT — ₹100/unit (preliminary)',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['MOBILE & IT PRODUCTS'],
     'productDescs': ['MOBILE HANDSET', 'LAPTOP'],
     'promoterRate': 100},

    # ── Bucket 43 — SHA Bajaj+Havells small appliances (~₹160/unit; manual ₹1,04,040)
    # Bajaj has 0 rows in our DB so the rule will pay only Havells SHA SKUs.
    {'name': 'SHA Bajaj+Havells — ₹150/unit (preliminary)',
     'incentiveType': 'per_unit',
     'applicableTo': 'promoter',
     'categories': ['KITCHEN HOME APPLIANCES'],
     'productDescs': ['KITCHEN APPLIANCES', 'ELECTRIC IRON', 'FAN',
                      'PERSONAL APPLIANCES', 'ROOM HEATER'],
     'brands': ['BAJAJ', 'HAVELLS'],
     'promoterRate': 150},
]


VALID_FROM = '2026-03-01'
VALID_TO   = '2026-04-30'


async def build():
    # 1) Deactivate ALL non-baseline rules so the baseline gets a clean run.
    #    (We don't delete them — kept for rollback / audit.)
    deact = (await db.incentive_rules.update_many(
        {'source': {'$ne': SOURCE_TAG}, 'active': True},
        {'$set': {'active': False, 'deactivatedAt': datetime.now(timezone.utc).isoformat(),
                  'deactivatedBy': 'build_excel_matching_rules.py'}},
    )).modified_count
    print(f'Deactivated {deact} pre-existing non-baseline rules')

    # 2) Wipe prior baseline rules tagged with this source
    deleted = (await db.incentive_rules.delete_many({'source': SOURCE_TAG})).deleted_count
    print(f'Wiped {deleted} previously built baseline rules')
    inserted = 0
    for spec in RULES:
        doc = {
            'id': str(uuid.uuid4()),
            'name': spec['name'],
            'incentiveType': spec['incentiveType'],
            'applicableTo': spec.get('applicableTo', 'promoter'),
            'active': True,
            'validFrom': VALID_FROM,
            'validTo': VALID_TO,
            'rateType': ('percent' if spec['incentiveType'] in
                         ('percent_taxable', 'percent_sales') else 'flat'),
            'source': SOURCE_TAG,
            'category': (spec.get('categories') or [None])[0],
            'categories': spec.get('categories') or [],
            'productDescs': spec.get('productDescs') or [],
            'brands': spec.get('brands') or [],
            'brand': (spec.get('brands') or [None])[0],
            'eolFlagsIn': spec.get('eolFlagsIn') or [],
            'additive': bool(spec.get('additive', False)),
            'promoterRate': spec.get('promoterRate'),
            'managerRate': None,
            'rate': spec.get('promoterRate'),
            'slabs': spec.get('slabs'),
            'createdAt': datetime.now(timezone.utc).isoformat(),
            'createdBy': 'build_excel_matching_rules.py',
        }
        await db.incentive_rules.insert_one(doc)
        inserted += 1
        print(f'  + {spec["name"]}')
    print(f'\nInserted {inserted}/{len(RULES)} rules · validity {VALID_FROM}..{VALID_TO}')


if __name__ == '__main__':
    asyncio.run(build())
