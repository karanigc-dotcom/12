"""Incentive Rule Health Diagnostics.

Surfaces why a given incentive rule isn't producing payouts and offers
suggested auto-fixes that the admin can apply with one click.

Issues detected per rule for a given target month:
  1. EXPIRED          – validFrom/validTo doesn't include the target month.
  2. NO_CATEGORIES    – `categories` is empty *and* legacy `category` is empty.
  3. UNKNOWN_CATEGORY – `categories` contains a value that doesn't exist in
                        the actual `sales_transactions.category` taxonomy
                        (e.g. rule says "COOLERS" but SAP says "COOLING
                        PRODUCTS"). Suggests the closest SAP category.
  4. UNKNOWN_PRODUCT_DESC – `productDescs` contains a value not seen in
                            sales for the chosen category.
  5. NO_RATE_AND_NO_SLABS – per_unit/percent rule with rate==None+no slabs.
  6. ZERO_MATCH       – Rule passes static filters but matches zero sales
                        rows in the target month.
  7. ALL_DISQUALIFIED – Rule matches sales but every row is disqualified by
                        gates (capacity, vsp_price, eol, monthly_target_met,
                        discount, etc.) — admin probably forgot to upload
                        monthly targets or the price-band is too aggressive.

Endpoints:
  GET  /api/admin/incentive-rules/diagnostics?month=YYYY-MM
  GET  /api/admin/sales-taxonomy?month=YYYY-MM
  PATCH /api/admin/incentive-rules/{rule_id}/fix
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.database import db
from core.security import User, get_current_user, require_admin
from services.incentive_calc_v2 import _rule_matches_sale
from datetime import datetime, timezone

router = APIRouter(prefix='/admin', tags=['incentive-diagnostics'])


# ─────────────────── helpers ────────────────────────────────────────────

# Common PPT → SAP synonyms (extend as we learn more).
PPT_TO_SAP_CATEGORY: Dict[str, str] = {
    'COOLERS':                 'COOLING PRODUCTS',
    'COOLER':                  'COOLING PRODUCTS',
    'AIR CONDITIONERS':        'COOLING PRODUCTS',
    'AIR CONDITIONER':         'COOLING PRODUCTS',
    'AC':                      'COOLING PRODUCTS',
    'COMMERCIAL REFRIGERATION': 'COOLING PRODUCTS',
    'MOBILES':                 'MOBILE & IT PRODUCTS',
    'MOBILE':                  'MOBILE & IT PRODUCTS',
    'MOBILE HANDSETS':         'MOBILE & IT PRODUCTS',
    'WATER PURIFIERS':         'KITCHEN HOME APPLIANCES',
    'WATER PURIFIER':          'KITCHEN HOME APPLIANCES',
    'INVERTERS':               'KITCHEN HOME APPLIANCES',
    'INVERTERS & BATTERIES':   'KITCHEN HOME APPLIANCES',
    'BATTERY':                 'KITCHEN HOME APPLIANCES',
    'WATER HEATER':            'KITCHEN HOME APPLIANCES',
    'ROOM HEATER':             'KITCHEN HOME APPLIANCES',
    'AUDIO/VIDEO':             'AUDIO & VIDEO',
    'TV PANEL':                'AUDIO & VIDEO',
    'PANEL':                   'AUDIO & VIDEO',
    'SHA':                     'KITCHEN HOME APPLIANCES',  # Small Home Appliances
    'SOLAR':                   'SOLAR',
}

# Common PPT → SAP productDesc synonyms (within a category).
PPT_TO_SAP_PRODUCT_DESC: Dict[str, List[str]] = {
    'AIR CONDITIONER':         ['AIR CONDITIONER'],
    'AC':                      ['AIR CONDITIONER'],
    'COOLER':                  ['ROOM COOLER', 'WATER COOLER'],
    'COOLERS':                 ['ROOM COOLER', 'WATER COOLER'],
    'ROOM COOLER':             ['ROOM COOLER'],
    'WATER COOLER':            ['WATER COOLER'],
    'COMMERCIAL REFRIGERATION': ['COMMERCIAL REF'],
    'WATER PURIFIER':          ['WATER PURIFIER'],
    'WATER PURIFIERS':         ['WATER PURIFIER'],
    'WATER HEATER':            ['WATER HEATER'],
    'ROOM HEATER':             ['ROOM HEATER'],
    'INVERTER':                ['INVERTER'],
    'INVERTERS':               ['INVERTER'],
    'INVERTERS & BATTERIES':   ['INVERTER'],
    'BATTERY':                 ['INVERTER'],     # inverter battery sales
    'MOBILE':                  ['MOBILE HANDSET'],
    'MOBILES':                 ['MOBILE HANDSET'],
    'MOBILE HANDSET':          ['MOBILE HANDSET'],
    'LAPTOP':                  ['LAPTOP'],
    'PANEL':                   ['PANEL'],
    'SHA':                     ['KITCHEN APPLIANCES', 'PERSONAL APPLIANCES',
                                'FAN', 'ELECTRIC IRON', 'STABILIZER'],
    'KITCHEN APPLIANCES':      ['KITCHEN APPLIANCES'],
}


async def _sales_taxonomy(month: str) -> Dict[str, List[str]]:
    """{ sapCategory: [productDesc, ...] } from real sales in month."""
    pipeline = [
        {'$match': {'month': month, 'billStatus': {'$ne': 'Cancelled'}}},
        {'$group': {
            '_id': {'cat': '$category', 'desc': '$productDesc'},
            'n':   {'$sum': 1},
        }},
    ]
    rows = await db.sales_transactions.aggregate(pipeline).to_list(2000)
    tax: Dict[str, Dict[str, int]] = {}
    for r in rows:
        cat = (r['_id'].get('cat') or '').upper()
        desc = (r['_id'].get('desc') or '').upper()
        if not cat:
            continue
        tax.setdefault(cat, {})
        tax[cat][desc] = tax[cat].get(desc, 0) + r['n']
    return {c: sorted(v, key=lambda d: -v[d]) for c, v in tax.items()}


def _is_date_valid(rule: Dict[str, Any], month: str) -> bool:
    vf = rule.get('validFrom', '') or '1900-01-01'
    vt = rule.get('validTo', '')   or '2999-12-31'
    return vf <= f'{month}-31' and vt >= f'{month}-01'


def _has_payout_config(rule: Dict[str, Any]) -> bool:
    """True if any field that produces a payout is set."""
    if rule.get('rate') is not None:
        return True
    if rule.get('promoterRate') is not None or rule.get('managerRate') is not None \
            or rule.get('storeStaffRate') is not None:
        return True
    if rule.get('slabs'):
        return True
    return False


def _suggest_category_mapping(
    bad_cat: str, taxonomy: Dict[str, List[str]],
) -> Optional[str]:
    """Pick the most likely SAP category for a bad PPT category string."""
    if not bad_cat:
        return None
    norm = bad_cat.strip().upper()
    # 1) direct hit in real SAP categories
    if norm in taxonomy:
        return norm
    # 2) curated synonym map
    if norm in PPT_TO_SAP_CATEGORY:
        sap = PPT_TO_SAP_CATEGORY[norm]
        if sap in taxonomy:
            return sap
    # 3) substring containment in either direction
    for sap_cat in taxonomy:
        if norm in sap_cat or sap_cat in norm:
            return sap_cat
    return None


def _suggest_product_descs(
    rule_descs: List[str],
    category: Optional[str],
    taxonomy: Dict[str, List[str]],
) -> List[str]:
    """Pick product descriptions that actually exist for the rule's category."""
    if not category or category not in taxonomy:
        return []
    real_descs = set(taxonomy[category])
    out: List[str] = []
    for d in (rule_descs or []):
        norm = (d or '').strip().upper()
        if not norm:
            continue
        if norm in real_descs:
            out.append(norm)
            continue
        # curated synonym
        for syn in PPT_TO_SAP_PRODUCT_DESC.get(norm, []):
            if syn in real_descs and syn not in out:
                out.append(syn)
    return out


async def _diagnose_rule(
    rule: Dict[str, Any], month: str, taxonomy: Dict[str, List[str]],
) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []
    suggestions: Dict[str, Any] = {}

    # Issue 1 — date validity
    date_valid = _is_date_valid(rule, month)
    if not date_valid:
        issues.append({
            'code': 'EXPIRED',
            'severity': 'high',
            'message': f"Rule is not valid for {month}. "
                       f"validFrom={rule.get('validFrom')} validTo={rule.get('validTo')}",
            'fix': {
                'validFrom': rule.get('validFrom') or '2023-11-01',
                'validTo':   '2027-03-31',
            },
        })
        suggestions['validTo'] = '2027-03-31'

    # Issue 2 — categories
    cats = [c.strip().upper() for c in (rule.get('categories') or []) if c]
    if not cats and rule.get('category'):
        cats = [str(rule['category']).strip().upper()]
    if not cats:
        issues.append({
            'code': 'NO_CATEGORIES',
            'severity': 'high',
            'message': 'Rule has no `categories` set — it would match every '
                       'sale row in the month.',
        })

    unknown_cats = [c for c in cats if c not in taxonomy]
    if unknown_cats:
        # Try to suggest correct SAP categories
        suggested_cats: List[str] = []
        for bad in unknown_cats:
            s = _suggest_category_mapping(bad, taxonomy)
            if s and s not in suggested_cats:
                suggested_cats.append(s)
        issues.append({
            'code': 'UNKNOWN_CATEGORY',
            'severity': 'high',
            'message': (f"Categories {unknown_cats!r} don't exist in the SAP "
                        f"sales taxonomy for {month}."),
            'fix': {'categories': suggested_cats or [next(iter(taxonomy.keys()))]},
        })
        if suggested_cats:
            suggestions['categories'] = suggested_cats

    # Issue 3 — productDescs
    descs = [d.strip().upper() for d in (rule.get('productDescs') or []) if d]
    chosen_cat = (suggestions.get('categories') or cats or [None])[0]
    if descs and chosen_cat and chosen_cat in taxonomy:
        real_set = set(taxonomy[chosen_cat])
        unknown_descs = [d for d in descs if d not in real_set]
        if unknown_descs:
            suggested_descs = _suggest_product_descs(unknown_descs, chosen_cat, taxonomy)
            issues.append({
                'code': 'UNKNOWN_PRODUCT_DESC',
                'severity': 'medium',
                'message': (f"productDescs {unknown_descs!r} don't appear in "
                            f"SAP sales for category {chosen_cat!r}."),
                'fix': {'productDescs': suggested_descs},
            })
            if suggested_descs:
                suggestions['productDescs'] = suggested_descs

    # Issue 4 — payout config
    if not _has_payout_config(rule):
        issues.append({
            'code': 'NO_RATE_AND_NO_SLABS',
            'severity': 'high',
            'message': 'No `rate`, `promoterRate`, `managerRate` or `slabs` '
                       'configured — the payout will always be ₹0.',
        })

    # Issue 5 / 6 — match-count probe (only if filters look sensible)
    matched_count = 0
    if date_valid and cats and _has_payout_config(rule):
        # Use the SAME matching logic as the calc engine to count
        sales = await db.sales_transactions.find(
            {'month': month, 'category': {'$in': cats}, 'billStatus': {'$ne': 'Cancelled'}},
            {'_id': 0, 'category': 1, 'productDesc': 1, 'brand': 1, 'sku': 1,
             'quantity': 1, 'capacity': 1, 'vspPrice': 1, 'salesValue': 1, 'eol': 1,
             'customerGroup': 1, 'specification': 1},
        ).limit(500).to_list(500)
        for s in sales:
            if _rule_matches_sale(rule, s):
                matched_count += 1
        if matched_count == 0:
            issues.append({
                'code': 'ZERO_MATCH',
                'severity': 'high',
                'message': (f'Rule passed static filters but matched zero sales '
                            f'in {month} (after capacity/price/eol/etc. gates).'),
            })

    # Compute role-specific rate for display
    promoter_rate = rule.get('promoterRate') or rule.get('rate')
    manager_rate = rule.get('managerRate') or rule.get('rate')

    severity = 'green'
    if any(i['severity'] == 'high' for i in issues):
        severity = 'red'
    elif issues:
        severity = 'yellow'

    return {
        'ruleId':         rule.get('id'),
        'ruleName':       rule.get('name'),
        'incentiveType':  rule.get('incentiveType'),
        'applicableTo':   rule.get('applicableTo', 'promoter'),
        'validFrom':      rule.get('validFrom'),
        'validTo':        rule.get('validTo'),
        'categories':     rule.get('categories') or ([rule.get('category')] if rule.get('category') else []),
        'productDescs':   rule.get('productDescs') or [],
        'promoterRate':   promoter_rate,
        'managerRate':    manager_rate,
        'slabsCount':     len(rule.get('slabs') or []),
        'active':         bool(rule.get('active', True)),
        'matchedCount':   matched_count,
        'severity':       severity,
        'issues':         issues,
        'suggestions':    suggestions,
    }


# ─────────────────── routes ────────────────────────────────────────────

@router.get('/incentive-rules/diagnostics')
async def get_rule_diagnostics(
    month: str,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    taxonomy = await _sales_taxonomy(month)
    rules = await db.incentive_rules.find({}, {'_id': 0}).to_list(500)
    out = []
    for rule in rules:
        out.append(await _diagnose_rule(rule, month, taxonomy))
    summary = {
        'green':  sum(1 for r in out if r['severity'] == 'green'),
        'yellow': sum(1 for r in out if r['severity'] == 'yellow'),
        'red':    sum(1 for r in out if r['severity'] == 'red'),
        'total':  len(out),
    }
    return {
        'month':    month,
        'summary':  summary,
        'rules':    out,
        'taxonomy': taxonomy,
    }


@router.get('/sales-taxonomy')
async def get_sales_taxonomy(
    month: str,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    return {'month': month, 'taxonomy': await _sales_taxonomy(month)}


class RuleFixBody(BaseModel):
    categories:   Optional[List[str]] = None
    productDescs: Optional[List[str]] = None
    validFrom:    Optional[str]       = None
    validTo:      Optional[str]       = None
    active:       Optional[bool]      = None
    promoterRate: Optional[float]     = None
    managerRate:  Optional[float]     = None
    rate:         Optional[float]     = None


@router.patch('/incentive-rules/{rule_id}/fix')
async def apply_rule_fix(
    rule_id: str,
    body: RuleFixBody,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    rule = await db.incentive_rules.find_one({'id': rule_id}, {'_id': 0})
    if not rule:
        raise HTTPException(status_code=404, detail='Rule not found')
    update: Dict[str, Any] = {}
    if body.categories is not None:
        cats = [c.strip().upper() for c in body.categories if c and c.strip()]
        update['categories'] = cats
        # Keep legacy single-field `category` in sync.
        update['category'] = cats[0] if cats else ''
    if body.productDescs is not None:
        update['productDescs'] = [d.strip().upper() for d in body.productDescs if d and d.strip()]
    for k in ('validFrom', 'validTo', 'active',
              'promoterRate', 'managerRate', 'rate'):
        v = getattr(body, k)
        if v is not None:
            update[k] = v
    if not update:
        return {'success': True, 'changed': 0, 'rule': rule}
    update['updatedAt'] = datetime.now(timezone.utc).isoformat()
    update['updatedBy'] = current_user.email
    update['lastDiagnosticFixAt'] = update['updatedAt']
    await db.incentive_rules.update_one({'id': rule_id}, {'$set': update})
    updated = await db.incentive_rules.find_one({'id': rule_id}, {'_id': 0})
    return {'success': True, 'changed': len(update), 'rule': updated}


@router.post('/incentive-rules/diagnostics/auto-fix-all')
async def auto_fix_all(
    month: str,
    current_user: User = Depends(get_current_user),
):
    """Walks every rule, applies every suggested fix in one shot."""
    require_admin(current_user)
    taxonomy = await _sales_taxonomy(month)
    rules = await db.incentive_rules.find({}, {'_id': 0}).to_list(500)
    fixed = 0
    actions: List[Dict[str, Any]] = []
    for rule in rules:
        diag = await _diagnose_rule(rule, month, taxonomy)
        sugg = diag['suggestions']
        if not sugg:
            continue
        update: Dict[str, Any] = {}
        if 'categories' in sugg:
            update['categories'] = sugg['categories']
            update['category'] = sugg['categories'][0] if sugg['categories'] else ''
        if 'productDescs' in sugg:
            update['productDescs'] = sugg['productDescs']
        if 'validTo' in sugg:
            update['validTo'] = sugg['validTo']
        if update:
            update['updatedAt'] = datetime.now(timezone.utc).isoformat()
            update['updatedBy'] = current_user.email
            update['lastDiagnosticFixAt'] = update['updatedAt']
            await db.incentive_rules.update_one({'id': rule['id']}, {'$set': update})
            fixed += 1
            actions.append({'ruleId': rule['id'], 'ruleName': rule['name'],
                            'changes': {k: v for k, v in update.items()
                                        if k not in ('updatedAt', 'updatedBy', 'lastDiagnosticFixAt')}})
    return {'success': True, 'fixed': fixed, 'totalRules': len(rules),
            'actions': actions}
