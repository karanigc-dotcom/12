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
from services.incentive_calc_v2 import _rule_matches_sale, preview_rule_earnings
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
    # Also break down "rows lost on each gate" so the admin can see whether
    # capacity / VSP / EOL / discount is the disqualifier.
    matched_count = 0
    gate_losses = {
        'productDesc':  0,   # passed category but tripped productDesc filter
        'brand':        0,
        'capacity':     0,
        'vspPriceBand': 0,
        'eol':          0,
        'discount':     0,
        'customerGroup': 0,
    }
    if date_valid and cats and _has_payout_config(rule):
        # Pull all rows in the category, then walk the filter pyramid
        sales = await db.sales_transactions.find(
            {'month': month, 'category': {'$in': cats},
             'billStatus': {'$ne': 'Cancelled'}},
            {'_id': 0, 'category': 1, 'productDesc': 1, 'brand': 1, 'sku': 1,
             'quantity': 1, 'capacity': 1, 'vspPrice': 1, 'salesValue': 1, 'eol': 1,
             'customerGroup': 1, 'specification': 1, 'mop3': 1, 'mop5': 1, 'mop6': 1},
        ).limit(2000).to_list(2000)

        # ProductDesc filter
        prod_set = {(d or '').strip().upper() for d in (rule.get('productDescs') or []) if d}
        brand_set = {(b or '').strip().upper() for b in (rule.get('brands') or []) if b}
        legacy_brand = (rule.get('brand') or '').strip().upper()
        for s in sales:
            if prod_set and (s.get('productDesc') or '').strip().upper() not in prod_set:
                gate_losses['productDesc'] += 1
                continue
            if brand_set and (s.get('brand') or '').strip().upper() not in brand_set:
                gate_losses['brand'] += 1
                continue
            if legacy_brand and (s.get('brand') or '').strip().upper() != legacy_brand:
                gate_losses['brand'] += 1
                continue
            # Capacity gate
            cap_min = rule.get('capacityMinTons')
            if cap_min is not None:
                cap_str = str(s.get('capacity') or '')
                # parse tons from strings like "1.3T TO 1.7T", "1.5T", "0.8 TON"
                import re
                nums = re.findall(r'\d+\.?\d*', cap_str)
                if not nums or max(float(n) for n in nums) < float(cap_min):
                    gate_losses['capacity'] += 1
                    continue
            # VSP price band
            vsp = float(s.get('vspPrice') or 0)
            if rule.get('minVspPrice') is not None and vsp < float(rule['minVspPrice']):
                gate_losses['vspPriceBand'] += 1; continue
            if rule.get('maxVspPrice') is not None and vsp > float(rule['maxVspPrice']):
                gate_losses['vspPriceBand'] += 1; continue
            # EOL exclusion
            if rule.get('excludeEol') and str(s.get('eol', '')).strip().upper() == 'Y':
                gate_losses['eol'] += 1; continue
            # Customer-group exclusion
            excl_groups = {g.strip().upper() for g in (rule.get('excludeCustomerGroups') or []) if g}
            if excl_groups and (s.get('customerGroup') or '').strip().upper() in excl_groups:
                gate_losses['customerGroup'] += 1; continue
            # Discount disqualifier
            max_disc = rule.get('maxDiscountPercent')
            if max_disc is not None and vsp > 0:
                disc_pct = (vsp - float(s.get('salesValue') or 0)) / vsp * 100
                if disc_pct > float(max_disc):
                    gate_losses['discount'] += 1; continue
            matched_count += 1

        if matched_count == 0:
            issues.append({
                'code': 'ZERO_MATCH',
                'severity': 'high',
                'message': (f'Rule passed static filters but matched zero sales '
                            f'in {month} (after capacity/price/eol/etc. gates). '
                            f'See gateLosses for the breakdown.'),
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
        'brands':         rule.get('brands') or ([rule.get('brand')] if rule.get('brand') else []),
        'profitBaseline': rule.get('profitBaseline') or 'mop6',
        'promoterRate':   promoter_rate,
        'managerRate':    manager_rate,
        'storeManagerMobileRate': rule.get('storeManagerMobileRate'),
        'clusterManagerRate':     rule.get('clusterManagerRate'),
        'headRate':               rule.get('headRate'),
        'promoterInchargeRate':   rule.get('promoterInchargeRate'),
        'capacityMinTons':        rule.get('capacityMinTons'),
        'minVspPrice':            rule.get('minVspPrice'),
        'maxVspPrice':            rule.get('maxVspPrice'),
        'excludeEol':             bool(rule.get('excludeEol')),
        'maxDiscountPercent':     rule.get('maxDiscountPercent'),
        'priceCondition':         rule.get('priceCondition'),
        'priceThresholdPercent':  rule.get('priceThresholdPercent'),
        'slabsCount':     len(rule.get('slabs') or []),
        'active':         bool(rule.get('active', True)),
        'matchedCount':   matched_count,
        'gateLosses':     gate_losses,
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
    # Filters
    categories:   Optional[List[str]] = None
    productDescs: Optional[List[str]] = None
    brands:       Optional[List[str]] = None
    charDescs:    Optional[List[str]] = None   # sub-type (e.g. INVERTER SPLIT AC vs WINDOW AC)
    eolFlagsIn:   Optional[List[str]] = None   # ['E'] / ['E','P'] / ['N']
    # Validity
    validFrom:    Optional[str]       = None
    validTo:      Optional[str]       = None
    active:       Optional[bool]      = None
    additive:     Optional[bool]      = None   # rule fires alongside primary find_best_rule pick
    # Mechanism
    incentiveType: Optional[str]      = None   # per_unit / percent_sales / percent_taxable / profit_flat / profit_percent / slab_units / slab_profit / slab_sales_value
    rateType:      Optional[str]      = None   # flat | percent
    profitBaseline: Optional[str]     = None   # mop2..mop6 | vspPrice | taxableValue
    slabs:         Optional[List[Dict[str, Any]]] = None  # [{minUnits|minValue, payoutFlat}]
    # Per-role rates
    promoterRate:           Optional[float] = None
    managerRate:            Optional[float] = None
    storeManagerMobileRate: Optional[float] = None
    billingExecutiveRate:   Optional[float] = None
    districtManagerRate:    Optional[float] = None
    mobileDistrictManagerRate: Optional[float] = None
    clusterManagerRate:     Optional[float] = None
    headRate:               Optional[float] = None
    promoterInchargeRate:   Optional[float] = None
    storeStaffRate:         Optional[float] = None
    rate:                   Optional[float] = None  # legacy single rate
    # Gates
    capacityMinTons:        Optional[float] = None
    minVspPrice:            Optional[float] = None
    maxVspPrice:            Optional[float] = None
    excludeEol:             Optional[bool]  = None
    maxDiscountPercent:     Optional[float] = None
    priceCondition:         Optional[str]   = None   # none|at_mop|mop_less_percent|at_vsp|at_mop3|mop3_less_pct|at_mop5
    priceThresholdPercent:  Optional[float] = None
    requiresMonthlyTargetMet:               Optional[bool] = None
    requiresMonthlyTargetMetAppliesTo:      Optional[str]  = None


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
    if body.brands is not None:
        update['brands'] = [b.strip().upper() for b in body.brands if b and b.strip()]
        # Keep legacy single-field `brand` in sync.
        update['brand'] = update['brands'][0] if update['brands'] else ''
    if body.charDescs is not None:
        update['charDescs'] = [c.strip().upper() for c in body.charDescs if c and c.strip()]
    if body.eolFlagsIn is not None:
        update['eolFlagsIn'] = [e.strip().upper() for e in body.eolFlagsIn if e and e.strip()]
    if body.slabs is not None:
        # Pass slabs through — calc engine coerces to float on read. Strip _id.
        update['slabs'] = [
            {k: v for k, v in s.items() if k != '_id'}
            for s in body.slabs if isinstance(s, dict)
        ]
    for k in (
        'validFrom', 'validTo', 'active', 'additive',
        'incentiveType', 'rateType', 'profitBaseline',
        'promoterRate', 'managerRate', 'storeManagerMobileRate',
        'billingExecutiveRate', 'districtManagerRate',
        'mobileDistrictManagerRate',
        'clusterManagerRate', 'headRate', 'promoterInchargeRate',
        'storeStaffRate', 'rate',
        'capacityMinTons', 'minVspPrice', 'maxVspPrice', 'excludeEol',
        'maxDiscountPercent', 'priceCondition', 'priceThresholdPercent',
        'requiresMonthlyTargetMet', 'requiresMonthlyTargetMetAppliesTo',
    ):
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


# ─────────────────── earnings preview (live, no-DB-write) ───────────────

class PreviewBody(BaseModel):
    rule: Dict[str, Any]
    month: str
    roleType: str = 'promoter'   # promoter | store_manager | store_manager_mobile | cluster_manager | head | promoter_incharge | store_staff


@router.post('/incentive-rules/preview-earnings')
async def preview_earnings(
    body: PreviewBody,
    current_user: User = Depends(get_current_user),
):
    """Dry-run a rule against last month's sales and return what it would pay,
    without writing anything to the DB. Used by the AIRuleEditor's live
    "₹X total · Y persons affected" badges per role card."""
    require_admin(current_user)
    return await preview_rule_earnings(body.rule, body.month, body.roleType)


class MultiMonthPreviewBody(BaseModel):
    rule:      Dict[str, Any]
    roleTypes: List[str]            # which roles to compute for
    months:    Optional[List[str]] = None  # if None → auto-detect from sales


@router.post('/incentive-rules/preview-earnings-multi-month')
async def preview_earnings_multi_month(
    body: MultiMonthPreviewBody,
    current_user: User = Depends(get_current_user),
):
    """Sanity-check a rule across every month with sales data.

    Returns one row per month with totalAmount + affectedCount for every
    role-type requested. The AIRuleEditor uses this to render a
    "₹X Feb · ₹Y Mar · ₹Z Apr" table before the user saves.
    """
    require_admin(current_user)
    if body.months:
        months = sorted(set(body.months))
    else:
        # auto-detect: every distinct, non-empty `month` in sales_transactions
        cursor = db.sales_transactions.aggregate([
            {'$match': {'billStatus': {'$ne': 'Cancelled'},
                        'month': {'$nin': [None, '']}}},
            {'$group': {'_id': '$month', 'n': {'$sum': 1}}},
            {'$sort':  {'_id': 1}},
        ])
        months = [d['_id'] async for d in cursor]
    roles = body.roleTypes or ['promoter']

    rows = []
    grand_total = 0.0
    for m in months:
        per_role: Dict[str, Any] = {}
        month_total = 0.0
        for role in roles:
            r = await preview_rule_earnings(body.rule, m, role)
            per_role[role] = {
                'totalAmount':   r['totalAmount'],
                'affectedCount': r['affectedCount'],
                'matchedSales':  r['matchedSales'],
            }
            month_total += r['totalAmount']
        rows.append({'month': m, 'monthTotal': round(month_total, 2),
                     'perRole': per_role})
        grand_total += month_total
    return {
        'rule':        body.rule.get('name', '(unnamed)'),
        'roles':       roles,
        'months':      rows,
        'grandTotal':  round(grand_total, 2),
    }


# ─────────────────── bulk delete ────────────────────────────────────────

class BulkDeleteBody(BaseModel):
    ruleIds: List[str]


@router.post('/incentive-rules/bulk-delete')
async def bulk_delete_rules(
    body: BulkDeleteBody,
    current_user: User = Depends(get_current_user),
):
    """Delete N rules in one call. Returns counts so the UI can show
    "Deleted 8 rules" instead of a flood of toasts."""
    require_admin(current_user)
    if not body.ruleIds:
        return {'success': True, 'deleted': 0}
    r = await db.incentive_rules.delete_many({'id': {'$in': body.ruleIds}})
    return {'success': True, 'deleted': r.deleted_count,
            'requested': len(body.ruleIds)}
