"""Incentive Calculator v2 — honours all 12 PPT-derived rule patterns.

Drop-in replacement for the inline `_calc_incentives_for_role` previously in
`routes/incentive.py`. Calling `recalculate_month_v2(month)` is a hard-replace
of the old `recalculate_month_incentives(month)`.

12 patterns supported (see /app/memory/INCENTIVE_DATA_MAPPING.md §7):
  1. per-unit flat                   — role-aware promoterRate/managerRate
  2. per-unit + brand-list + slab    — brands:[…] + minVspPrice / maxVspPrice
  3. per-unit + capacity gate        — capacityMinTons
  4. per-unit + multi-brand OR       — brands:[…]
  5. per-unit + price condition      — priceCondition: at_vsp/at_mop2/3/4/6
  6. per-unit + role-target gate     — requiresMonthlyTargetMet + appliesTo
  7. cumulative monthly unit slab    — incentiveType:'slab_units'
  8. percent of sales value          — incentiveType:'percent_sales'
  9. EOL / attachment penalty        — penaltyReductionIfEolBelow + Factor
 10. minimum monthly units qualifier — minMonthlyUnits + appliesTo
 11. mixed slab (flat lo, per-unit hi) — incentiveType:'slab_mixed'
 12. discount disqualifier          — maxDiscountPercent (vs VSP)

Backwards compatibility: v1 rules (with only `category`, `brand`, `sku`, `rate`,
`slabs[{minQty,amount}]`, `priceCondition`, `priceThresholdPercent`,
`incentiveType:'per_unit'|'slab'`, `applicableTo`, `rateType`) work unchanged —
the matcher and calculator both fall back transparently when v2 fields are
absent.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.config import MAX_PAGE_SIZE
from core.database import db

logger = logging.getLogger(__name__)


# ────────────────────────────────────────────────────────────────────────
# Rule MATCHING
# ────────────────────────────────────────────────────────────────────────

def _parse_capacity_tons(raw: str) -> Optional[float]:
    """Sales rows have capacity like '1.3T TO 1.7T' or '1.5T' or '5KG'.

    For matcher we look at the LOWER bound (most permissive — if the rule says
    '1.5T & above' then a sales item labeled '1.3T TO 1.7T' qualifies if any
    part of its range hits 1.5T+ … we use the upper bound as the deciding
    value to be safe)."""
    if not raw:
        return None
    s = str(raw).upper()
    # Find numbers followed by 'T' (tons)
    matches = re.findall(r'(\d+(?:\.\d+)?)\s*T\b', s)
    if not matches:
        return None
    # Use the upper bound for capacity qualification (last number found)
    try:
        return max(float(m) for m in matches)
    except ValueError:
        return None


def _normalise_set(values: Any) -> set[str]:
    """Coerce a list-or-string-or-None into an upper-cased set."""
    if not values:
        return set()
    if isinstance(values, str):
        return {values.strip().upper()}
    return {str(v).strip().upper() for v in values if v}


def _rule_matches_sale(rule: Dict[str, Any], sale: Dict[str, Any]) -> bool:
    """Return True if the rule's matcher fields all qualify this sale row.

    Each matcher is AND'd; empty/missing matcher = wildcard.
    """
    # SKU (v1 + v2)
    rule_sku = (rule.get('sku') or '').strip().upper()
    sale_sku = (sale.get('sku') or '').strip().upper()
    if rule_sku and rule_sku != sale_sku:
        return False

    # Brand — v2 list overrides v1 single
    brands_set = _normalise_set(rule.get('brands'))
    if not brands_set and rule.get('brand'):
        brands_set = {str(rule['brand']).strip().upper()}
    if brands_set:
        if str(sale.get('brand', '')).strip().upper() not in brands_set:
            return False

    # Category — v2 list overrides v1 single
    cats_set = _normalise_set(rule.get('categories'))
    if not cats_set and rule.get('category'):
        cats_set = {str(rule['category']).strip().upper()}
    if cats_set:
        if str(sale.get('category', '')).strip().upper() not in cats_set:
            return False

    # ProductDesc / CharDesc (v2, optional)
    prod_set = _normalise_set(rule.get('productDescs'))
    if prod_set:
        if str(sale.get('productDesc', '')).strip().upper() not in prod_set:
            return False

    # Capacity gate (v2)
    cap_min = rule.get('capacityMinTons')
    if cap_min is not None:
        tons = _parse_capacity_tons(sale.get('capacity'))
        if tons is None or tons < float(cap_min):
            return False

    # EOL exclusion (v2)
    if rule.get('excludeEol') and str(sale.get('eol', '')).strip().upper() == 'E':
        return False

    # EOL-flag REQUIREMENT (new for VALUE PLUS): some rules ONLY fire when
    # eol flag is one of a specific set, e.g. ['E'] for the universal EOL
    # 0.5% rule, ['E', 'P'] for promotional EOL stock, ['N'] for normal-only.
    eol_in = _normalise_set(rule.get('eolFlagsIn'))
    if eol_in:
        if str(sale.get('eol', '')).strip().upper() not in eol_in:
            return False

    # ProductDesc filter is already above; CharDesc filter (sub-type within
    # ProdDesc, e.g. 'INVERTER SPLIT AC' vs 'WINDOW AC') is new for VALUE PLUS.
    char_set = _normalise_set(rule.get('charDescs'))
    if char_set:
        if str(sale.get('productSubDesc', '') or sale.get('charDesc', '')).strip().upper() not in char_set:
            return False

    # Customer group exclusion (v2)
    exclude_cg = _normalise_set(rule.get('excludeCustomerGroups'))
    if exclude_cg:
        if str(sale.get('customerGroup', '')).strip().upper() in exclude_cg:
            return False

    # VSP price band (v2)
    vsp = float(sale.get('vspPrice') or 0)
    min_vsp = rule.get('minVspPrice')
    max_vsp = rule.get('maxVspPrice')
    if min_vsp is not None and vsp < float(min_vsp):
        return False
    if max_vsp is not None and vsp > float(max_vsp):
        return False

    return True


def find_best_rule(rules: List[Dict[str, Any]], sale: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Pick the most-specific matching rule.

    Specificity = SKU > brand-list > category-list > universal.
    Within the same specificity, the first matching rule (admin-curated order)
    wins."""
    sku_matches = [r for r in rules if r.get('sku') and _rule_matches_sale(r, sale)]
    if sku_matches:
        return sku_matches[0]

    # Brand-specific (has brand or brands but no sku)
    brand_matches = [
        r for r in rules
        if not r.get('sku') and (r.get('brand') or r.get('brands'))
        and _rule_matches_sale(r, sale)
    ]
    if brand_matches:
        return brand_matches[0]

    # Category-only
    cat_matches = [
        r for r in rules
        if not r.get('sku') and not r.get('brand') and not r.get('brands')
        and (r.get('category') or r.get('categories'))
        and _rule_matches_sale(r, sale)
    ]
    if cat_matches:
        return cat_matches[0]

    return None


# ────────────────────────────────────────────────────────────────────────
# Per-sale GATES (price condition, discount disqualifier)
# ────────────────────────────────────────────────────────────────────────

def check_price_condition(rule: Dict[str, Any], sale: Dict[str, Any]) -> bool:
    """Pattern #5 (v2) + back-compat to v1 at_mop1/mop1_less_pct/etc.

    Returns True iff this sale row qualifies under the rule's price condition.
    """
    pc = (rule.get('priceCondition') or 'none').lower()
    if pc == 'none':
        return True

    qty = float(sale.get('quantity') or 0)
    val = float(sale.get('salesValue') or 0)
    unit_price = val / qty if qty else 0
    if unit_price <= 0:
        return False

    threshold_pct = float(rule.get('priceThresholdPercent') or 0)
    mop_map = {
        'at_vsp': sale.get('vspPrice') or 0,
        'at_mop1': sale.get('mop1') or 0,
        'at_mop2': sale.get('mop2') or 0,
        'at_mop3': sale.get('mop3') or 0,
        'at_mop4': sale.get('mop4') or 0,
        'at_mop5': sale.get('mop5') or 0,
        'at_mop6': sale.get('mop6') or 0,
    }
    if pc in mop_map:
        threshold = float(mop_map[pc] or 0)
        return threshold > 0 and unit_price >= threshold * (1 - threshold_pct / 100)

    # Legacy v1
    if pc == 'mop1_less_pct':
        mop1 = float(sale.get('mop1') or 0)
        return mop1 > 0 and unit_price >= mop1 * (1 - threshold_pct / 100)
    if pc == 'mop3_less_pct':
        mop3 = float(sale.get('mop3') or 0)
        return mop3 > 0 and unit_price >= mop3 * (1 - threshold_pct / 100)
    return True


def check_discount_disqualifier(rule: Dict[str, Any], sale: Dict[str, Any]) -> bool:
    """Pattern #12: 'No incentive if discount > X% vs VSP'."""
    max_disc = rule.get('maxDiscountPercent')
    if max_disc is None:
        return True
    vsp = float(sale.get('vspPrice') or 0)
    qty = float(sale.get('quantity') or 0)
    val = float(sale.get('salesValue') or 0)
    if vsp <= 0 or qty <= 0:
        return True
    unit_price = val / qty
    actual_disc_pct = (vsp - unit_price) / vsp * 100
    return actual_disc_pct <= float(max_disc)


# ────────────────────────────────────────────────────────────────────────
# Calculation primitives
# ────────────────────────────────────────────────────────────────────────

def _resolve_rate(rule: Dict[str, Any], role_type: str) -> float:
    """Resolve the role-specific rate. v2 supports a richer set of role fields:
    promoterRate, managerRate (alias for storeManagerRate), storeManagerMobileRate,
    clusterManagerRate, headRate, promoterInchargeRate, storeStaffRate.
    Falls back to the legacy single `rate` field if nothing role-specific is set."""
    # Map role_type → preferred rate keys (in priority order)
    ROLE_FIELDS = {
        'promoter':            ['promoterRate'],
        'store_manager':       ['managerRate', 'storeManagerRate'],
        'store_manager_mobile': ['storeManagerMobileRate', 'managerRate'],
        'mobile_sm':           ['storeManagerMobileRate', 'managerRate'],
        'billing_executive':   ['billingExecutiveRate', 'storeStaffRate'],
        'cluster_manager':     ['clusterManagerRate'],
        'district_manager':    ['districtManagerRate', 'clusterManagerRate'],
        'mobile_dm':           ['mobileDistrictManagerRate', 'districtManagerRate'],
        'head':                ['headRate', 'retailHeadRate'],
        'retail_head':         ['headRate', 'retailHeadRate'],
        'promoter_incharge':   ['promoterInchargeRate', 'promoterRate'],
        'store_staff':         ['storeStaffRate'],
    }
    for f in ROLE_FIELDS.get(role_type, []):
        r = rule.get(f)
        if r is not None:
            try:
                return float(r)
            except (TypeError, ValueError):
                pass
    # Fallback: legacy single `rate` field
    return float(rule.get('rate') or 0)


def _resolve_profit_baseline(rule: Dict[str, Any]) -> str:
    """Which sales-row field to use as the cost basis for profit calculation.
    Default is `mop6` (the only MOP that's 100% populated in the SAP exports
    from VALUE PLUS retail). Allowed: vspPrice / mop2..mop6 / taxableValue."""
    raw = (rule.get('profitBaseline') or 'mop6').strip()
    allowed = {'vspprice', 'taxablevalue', 'mop2', 'mop3', 'mop4', 'mop5', 'mop6'}
    norm = raw.lower().replace(' ', '').replace('_', '')
    return {
        'vspprice':     'vspPrice',
        'taxablevalue': 'taxableValue',
    }.get(norm, norm if norm in allowed else 'mop6')


def _compute_line_profit(sale: Dict[str, Any], rule: Dict[str, Any]) -> float:
    """profit_per_line = salesValue − (mopBaseline_per_unit × quantity).
    Negative profits are clamped to 0 inside the calc step so a rule never
    pays NEGATIVE incentive on a discounted bill."""
    baseline_field = _resolve_profit_baseline(rule)
    qty = float(sale.get('quantity') or 0)
    baseline_per_unit = float(sale.get(baseline_field) or 0)
    sales_value = float(sale.get('salesValue') or 0)
    if baseline_per_unit <= 0 or qty <= 0:
        return 0.0
    return sales_value - (baseline_per_unit * qty)


def _apply_slab(rule: Dict[str, Any], qty: float, role_rate_fallback: float) -> Tuple[float, Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Compute slab payout. Returns (incentive, achievedSlab, nextSlab).

    Supports:
      - v1 slabs: [{minQty, amount}] — `amount` is total flat ₹ for hitting tier
      - v2 slabs: [{minUnits, payoutFlat, payoutPerUnit}] — either flat OR per-unit per-tier
    """
    slabs = rule.get('slabs') or []
    if not slabs:
        return 0.0, None, None

    # Normalise: each slab uses keys (minUnits or minQty), (payoutFlat OR amount), (payoutPerUnit optional)
    norm = []
    for s in slabs:
        norm.append({
            'minUnits': float(s.get('minUnits', s.get('minQty', 0)) or 0),
            'payoutFlat': s.get('payoutFlat', s.get('amount')),
            'payoutPerUnit': s.get('payoutPerUnit'),
        })
    norm.sort(key=lambda s: s['minUnits'])

    achieved = next_ = None
    for s in norm:
        if qty >= s['minUnits']:
            achieved = s
        elif next_ is None:
            next_ = s

    if not achieved:
        return 0.0, None, next_

    flat = achieved['payoutFlat']
    per = achieved['payoutPerUnit']
    if per is not None:
        incentive = qty * float(per)
    elif flat is not None:
        incentive = float(flat)
    else:
        # legacy fallback
        incentive = qty * role_rate_fallback
    return incentive, achieved, next_


# ────────────────────────────────────────────────────────────────────────
# MAIN: aggregate + gate + calc per (person, rule)
# ────────────────────────────────────────────────────────────────────────

async def _fetch_targets_for_month(month: str) -> Dict[Tuple[str, str], Dict[str, float]]:
    """Returns {(storeId, category): {qty, value}} for the given month."""
    rows = await db.store_category_targets.find(
        {'month': month}, {'_id': 0}
    ).to_list(length=None)
    out: Dict[Tuple[str, str], Dict[str, float]] = {}
    for r in rows:
        key = (r['storeId'], r['category'].upper())
        out[key] = {
            'targetQty': float(r.get('targetQty') or 0),
            'targetValue': float(r.get('targetValue') or 0),
        }
    return out


def _store_category_actuals(sales: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, float]]:
    """Group sales by (storeId, category) → {qty, value} actuals for that month."""
    out: Dict[Tuple[str, str], Dict[str, float]] = {}
    for s in sales:
        if str(s.get('billStatus') or '').lower() == 'cancelled':
            continue
        sid = s.get('storeId', '')
        cat = (s.get('category') or '').upper()
        if not sid or not cat:
            continue
        key = (sid, cat)
        if key not in out:
            out[key] = {'qty': 0.0, 'value': 0.0}
        out[key]['qty'] += float(s.get('quantity') or 0)
        out[key]['value'] += float(s.get('salesValue') or 0)
    return out


def _category_attachment_pct(sales: List[Dict[str, Any]], store_id: str, attached_category: str) -> float:
    """Helper for pattern #9 (audio attach % on panels >43"). Generic: returns
    `attached_category` share-of-total-sales-value (%) for the given store."""
    total_val = 0.0
    attached_val = 0.0
    cat = attached_category.upper()
    for s in sales:
        if s.get('storeId') != store_id:
            continue
        if str(s.get('billStatus') or '').lower() == 'cancelled':
            continue
        v = float(s.get('salesValue') or 0)
        total_val += v
        if (s.get('category') or '').upper() == cat:
            attached_val += v
    if total_val <= 0:
        return 0.0
    return attached_val / total_val * 100.0


def _eol_contribution_pct(sales: List[Dict[str, Any]], store_id: str) -> float:
    """% of EOL ('E') sales value over total for the store."""
    total_val = 0.0
    eol_val = 0.0
    for s in sales:
        if s.get('storeId') != store_id:
            continue
        if str(s.get('billStatus') or '').lower() == 'cancelled':
            continue
        v = float(s.get('salesValue') or 0)
        total_val += v
        if str(s.get('eol') or '').strip().upper() == 'E':
            eol_val += v
    if total_val <= 0:
        return 0.0
    return eol_val / total_val * 100.0


# ────────────────────────────────────────────────────────────────────────
# Public entrypoint
# ────────────────────────────────────────────────────────────────────────

async def preview_rule_earnings(
    rule: Dict[str, Any], month: str, role_type: str,
) -> Dict[str, Any]:
    """Dry-run: compute what `rule` would pay for `month` and `role_type`
    WITHOUT writing anything to the DB. Used by the AIRuleEditor UI to show
    live earnings as the admin types a rate.

    Returns:
        {
            'totalAmount':    float,
            'affectedCount':  int,        # distinct persons with > 0 earnings
            'matchedSales':   int,
            'qualifiedQty':   float,
            'qualifiedValue': float,
            'qualifiedProfit':float,
            'sampleTop':      [ {personId, storeId, amount}, ... up to 5 ],
        }
    """
    # If the rule has no id, give it a synthetic one so bucket keys work
    rule = {**rule}
    rule.setdefault('id', '__preview__')

    sales = await db.sales_transactions.find(
        {'billDate': {'$regex': f'^{month}'},
         'billStatus': {'$ne': 'Cancelled'}},
        {'_id': 0},
    ).to_list(length=MAX_PAGE_SIZE)
    if not sales:
        return {'totalAmount': 0.0, 'affectedCount': 0, 'matchedSales': 0,
                'qualifiedQty': 0.0, 'qualifiedValue': 0.0,
                'qualifiedProfit': 0.0, 'sampleTop': []}

    targets_map = await _fetch_targets_for_month(month)
    store_actuals = _store_category_actuals(sales)

    # Bucket sales for this rule only
    buckets: Dict[str, Dict[str, Any]] = {}
    matched = 0
    for s in sales:
        if not _rule_matches_sale(rule, s):
            continue
        matched += 1
        if role_type == 'promoter':
            person_id = s.get('promoterId', '')
        else:
            person_id = s.get('storeId', '')
        if not person_id:
            continue

        qty = float(s.get('quantity') or 0)
        val = float(s.get('salesValue') or 0)
        price_ok = check_price_condition(rule, s)
        disc_ok  = check_discount_disqualifier(rule, s)

        key = person_id
        if key not in buckets:
            buckets[key] = {
                'personId': person_id, 'storeId': s.get('storeId'),
                'rule': rule, 'category': (s.get('category') or '').upper(),
                'totalQty': 0.0, 'totalValue': 0.0,
                'qualifiedQty': 0.0, 'qualifiedValue': 0.0,
                'qualifiedProfit': 0.0, 'totalProfit': 0.0,
                'profitBaseline': _resolve_profit_baseline(rule),
                'bills': set(), 'disqualifiedBills': 0,
            }
        b = buckets[key]
        b['totalQty']   += qty
        b['totalValue'] += val
        line_profit = _compute_line_profit(s, rule)
        b['totalProfit'] += line_profit
        b['bills'].add(s.get('billNo', ''))
        if price_ok and disc_ok:
            b['qualifiedQty']    += qty
            b['qualifiedValue']  += val
            b['qualifiedProfit'] += line_profit

    total_amount = 0.0
    affected = 0
    qual_qty = qual_val = qual_profit = 0.0
    top: List[Dict[str, Any]] = []
    for person_id, bucket in buckets.items():
        amount, _info = _calc_one_bucket(
            rule, bucket, role_type, targets_map, store_actuals, sales,
        )
        if amount > 0:
            affected += 1
            total_amount += amount
            top.append({
                'personId': person_id,
                'storeId': bucket.get('storeId'),
                'amount':  round(amount, 2),
            })
        qual_qty    += bucket['qualifiedQty']
        qual_val    += bucket['qualifiedValue']
        qual_profit += bucket['qualifiedProfit']

    top.sort(key=lambda x: -x['amount'])
    return {
        'totalAmount':    round(total_amount, 2),
        'affectedCount':  affected,
        'matchedSales':   matched,
        'qualifiedQty':   round(qual_qty, 2),
        'qualifiedValue': round(qual_val, 2),
        'qualifiedProfit': round(qual_profit, 2),
        'sampleTop':      top[:5],
    }


async def recalculate_month_v2(month: str) -> Dict[str, int]:
    """Recalculate ALL incentives for a given month using the v2 engine."""
    logger.info('[calc-v2] start month=%s', month)

    rules = await db.incentive_rules.find({'active': True}, {'_id': 0}).to_list(length=500)
    # Filter by validFrom/To window
    rules = [
        r for r in rules
        if (r.get('validFrom') or '') <= month + '-31'
        and (r.get('validTo') or '') >= month + '-01'
    ]

    promoter_rules = [r for r in rules if r.get('applicableTo', 'promoter') == 'promoter']
    manager_rules = [r for r in rules if r.get('applicableTo') == 'store_manager']

    sales = await db.sales_transactions.find(
        {'billDate': {'$regex': f'^{month}'}, 'billStatus': {'$ne': 'Cancelled'}},
        {'_id': 0},
    ).to_list(length=MAX_PAGE_SIZE)

    targets_map = await _fetch_targets_for_month(month)
    store_actuals = _store_category_actuals(sales)

    promo_count = await _calc_role(
        month, sales, promoter_rules, 'promoter', targets_map, store_actuals,
    )
    mgr_count = await _calc_role(
        month, sales, manager_rules, 'store_manager', targets_map, store_actuals,
    )

    logger.info('[calc-v2] done month=%s promoters=%d managers=%d', month, promo_count, mgr_count)
    return {'month': month, 'promoters': promo_count, 'storeManagers': mgr_count}


async def _calc_role(
    month: str,
    sales: List[Dict[str, Any]],
    role_rules: List[Dict[str, Any]],
    role_type: str,
    targets_map: Dict[Tuple[str, str], Dict[str, float]],
    store_actuals: Dict[Tuple[str, str], Dict[str, float]],
) -> int:
    """Compute incentives for one role (promoter or store_manager).

    Returns count of person-records upserted."""
    if not role_rules:
        return 0

    # ─── PASS 1: bucket sales by (personId, ruleId) with per-row gates ───
    buckets: Dict[str, Dict[str, Any]] = {}

    for s in sales:
        if role_type == 'promoter':
            person_id = s.get('promoterId', '')
        else:
            person_id = s.get('storeId', '')
        if not person_id:
            continue

        # Primary rule (single best match) — for "exclusive" rules like AC.
        rule = find_best_rule(role_rules, s)

        # Additionally, ANY rule flagged `additive: True` that matches fires
        # alongside the primary. This is how the universal EOL 0.5% topper
        # adds onto the per-line AC ₹400 (see VALUE PLUS manual workbook).
        additive_rules = [
            r for r in role_rules
            if r.get('additive') and _rule_matches_sale(r, s) and (not rule or r['id'] != rule['id'])
        ]

        active_rules = ([rule] if rule else []) + additive_rules
        if not active_rules:
            continue

        for active_rule in active_rules:
            qty = float(s.get('quantity') or 0)
            val = float(s.get('salesValue') or 0)
            price_ok = check_price_condition(active_rule, s)
            disc_ok = check_discount_disqualifier(active_rule, s)

            key = f"{person_id}__{active_rule['id']}"
            if key not in buckets:
                buckets[key] = {
                    'personId': person_id,
                    'storeId': s.get('storeId'),
                    'rule': active_rule,
                    'category': (s.get('category') or '').upper(),
                    'totalQty': 0.0,
                    'totalValue': 0.0,
                    'qualifiedQty': 0.0,
                    'qualifiedValue': 0.0,
                    'qualifiedProfit': 0.0,
                    'totalProfit': 0.0,
                    'profitBaseline': _resolve_profit_baseline(active_rule),
                    'bills': set(),
                    'disqualifiedBills': 0,
                }
            b = buckets[key]
            b['totalQty'] += qty
            b['totalValue'] += val
            line_profit = _compute_line_profit(s, active_rule)
            b['totalProfit'] += line_profit
            b['bills'].add(s.get('billNo', ''))
            if price_ok and disc_ok:
                b['qualifiedQty'] += qty
                b['qualifiedValue'] += val
                b['qualifiedProfit'] += line_profit
            else:
                b['disqualifiedBills'] += 1

    person_ids = list({b['personId'] for b in buckets.values()})

    # ─── PASS 2: per-person aggregate, apply qualifier + penalty + slab + write ───
    upserted = 0
    for person_id in person_ids:
        # Resolve person to user/promoter row + display name + store
        if role_type == 'store_manager':
            manager = await db.users.find_one(
                {'role': 'manager', 'storeId': person_id}, {'_id': 0},
            )
            record_id = manager['id'] if manager else person_id
            person_name = manager.get('email', '') if manager else ''
            store_id = person_id
            store = await db.stores.find_one(
                {'storeId': person_id}, {'_id': 0, 'name': 1},
            )
            store_name = store.get('name', '') if store else ''
        else:
            record_id = person_id
            # person_id is users.id (from sales.promoterId). Promoters are
            # linked to users via `promoters.userId`, NOT `promoters.id`.
            # Canonicalise to `promoters.id` so downstream dashboards
            # (`/promoter/my-incentives`, `/head/promoter-incentives`) and the
            # incentive→payout bridge can locate this row.
            promoter = await db.promoters.find_one({'userId': person_id}, {'_id': 0})
            if promoter:
                record_id = promoter['id']
            person_name = promoter.get('name', '') if promoter else ''
            store_id = promoter.get('storeId', '') if promoter else ''
            store_name = promoter.get('storeName', '') if promoter else ''

        existing = await db.promoter_monthly_incentives.find_one(
            {'promoterId': record_id, 'month': month, 'roleType': role_type},
            {'_id': 0},
        )
        if existing and existing.get('status') == 'Locked':
            continue

        category_breakdown: List[Dict[str, Any]] = []
        total_incentive = 0.0

        # Apply per-(person, rule) calc with v2 features
        for key, b in buckets.items():
            if b['personId'] != person_id:
                continue
            rule = b['rule']
            inc, info = _calc_one_bucket(
                rule, b, role_type, targets_map, store_actuals, sales,
            )
            total_incentive += inc
            category_breakdown.append(info)

        manual_adj = float(existing.get('manualAdjustment') or 0) if existing else 0.0

        now = datetime.now(timezone.utc).isoformat()
        await db.promoter_monthly_incentives.update_one(
            {'promoterId': record_id, 'month': month, 'roleType': role_type},
            {'$set': {
                'promoterId': record_id,
                'promoterName': person_name,
                'storeId': store_id,
                'storeName': store_name,
                'month': month,
                'roleType': role_type,
                'categoryBreakdown': category_breakdown,
                'totalIncentive': round(total_incentive, 2),
                'manualAdjustment': manual_adj,
                'finalAmount': round(total_incentive + manual_adj, 2),
                'status': existing.get('status', 'Projected') if existing else 'Projected',
                'updatedAt': now,
                'calcVersion': 'v2',
            }, '$setOnInsert': {'createdAt': now}},
            upsert=True,
        )
        upserted += 1

    return upserted


def _calc_one_bucket(
    rule: Dict[str, Any],
    bucket: Dict[str, Any],
    role_type: str,
    targets_map: Dict[Tuple[str, str], Dict[str, float]],
    store_actuals: Dict[Tuple[str, str], Dict[str, float]],
    all_sales: List[Dict[str, Any]],
) -> Tuple[float, Dict[str, Any]]:
    """Compute incentive for ONE (person, rule) bucket — applies the 12-pattern
    qualifiers, calculator, and penalty modifiers."""
    qty = bucket['qualifiedQty']
    val = bucket['qualifiedValue']
    rate = _resolve_rate(rule, role_type)
    incentive_type = (rule.get('incentiveType') or 'per_unit').lower()
    rate_type = (rule.get('rateType') or 'flat').lower()  # legacy

    qualified = True
    disqualifier_reason: Optional[str] = None

    # Helper: 'manager' alias for 'store_manager'
    def _applies_to(applies: Optional[str]) -> bool:
        a = (applies or 'both').lower()
        if a in ('both',):
            return True
        if a == role_type:
            return True
        # Treat 'manager' as alias for 'store_manager'
        if a == 'manager' and role_type == 'store_manager':
            return True
        if a == 'store_manager' and role_type == 'store_manager':
            return True
        if a == 'promoter' and role_type == 'promoter':
            return True
        return False

    # Pattern #10 — minimum monthly units qualifier
    mmu = rule.get('minMonthlyUnits')
    if mmu is not None and _applies_to(rule.get('minMonthlyUnitsAppliesTo')):
        if qty < float(mmu):
            qualified = False
            disqualifier_reason = f'Below min monthly units ({qty:.0f} < {mmu})'

    # Pattern #6 — role-target gate
    if qualified and rule.get('requiresMonthlyTargetMet'):
        if _applies_to(rule.get('requiresMonthlyTargetMetAppliesTo')):
            store_id = bucket['storeId']
            cat = bucket['category']
            tgt = targets_map.get((store_id, cat))
            act = store_actuals.get((store_id, cat))
            tgt_qty = tgt['targetQty'] if tgt else 0
            act_qty = act['qty'] if act else 0
            if tgt_qty <= 0 or act_qty < tgt_qty:
                qualified = False
                disqualifier_reason = (
                    f'Target gate: store-cat target not met '
                    f'({act_qty:.0f} / {tgt_qty:.0f})'
                )

    # Compute raw incentive
    achieved_slab = next_slab = None
    incentive = 0.0

    if qualified:
        if incentive_type == 'percent_sales' or (rate_type == 'percent' and incentive_type not in ('profit_flat', 'profit_percent')):
            # % of qualified sales value
            pct = rate if incentive_type == 'percent_sales' else rate
            incentive = val * pct / 100

        elif incentive_type == 'profit_percent':
            # % of qualified PROFIT (salesValue − mopBaseline × qty)
            qualified_profit = max(0.0, bucket.get('qualifiedProfit', 0.0))
            incentive = qualified_profit * rate / 100

        elif incentive_type == 'profit_flat':
            # Flat ₹ per qualified unit, gated on positive profit.
            # (i.e. the unit must have been sold above the cost baseline)
            qualified_profit = bucket.get('qualifiedProfit', 0.0)
            incentive = qty * rate if qualified_profit > 0 else 0.0
            if qualified_profit <= 0:
                disqualifier_reason = (
                    f'No profit: qualifiedProfit={qualified_profit:.0f} '
                    f'(baseline={bucket.get("profitBaseline", "mop6")})'
                )

        elif incentive_type in ('slab_units', 'slab_mixed', 'slab'):
            incentive, achieved_slab, next_slab = _apply_slab(rule, qty, rate)

        elif incentive_type == 'slab_profit':
            # Slab driven by total qualified profit instead of unit count
            qualified_profit = max(0.0, bucket.get('qualifiedProfit', 0.0))
            incentive, achieved_slab, next_slab = _apply_slab(
                rule, qualified_profit, rate,
            )

        elif incentive_type == 'percent_taxable':
            # % of QUALIFIED `taxableValue` — used for EOL (0.5%), CRITICAL_EOL
            # (1.5%) and EW (~5.084%) buckets in the VALUE PLUS manual workbook.
            tax_val = sum(
                float(s.get('taxableValue') or 0)
                for s in all_sales
                if s.get('billNo') in bucket['bills']
                and _rule_matches_sale(rule, s)
                and check_price_condition(rule, s)
                and check_discount_disqualifier(rule, s)
            )
            incentive = tax_val * rate / 100

        elif incentive_type == 'slab_sales_value':
            # Slab driven by per-line salesValue — used by JBL / Havells /
            # Eureka Forbes / Inverter rules where the per-unit payout
            # depends on the bill's value bucket.
            incentive = 0.0
            slabs = rule.get('slabs') or []
            for s in all_sales:
                if s.get('billNo') not in bucket['bills']:
                    continue
                if not _rule_matches_sale(rule, s):
                    continue
                if not check_price_condition(rule, s):
                    continue
                if not check_discount_disqualifier(rule, s):
                    continue
                sv = float(s.get('salesValue') or 0)
                sq = float(s.get('quantity') or 0)
                # Find slab where salesValue ≥ minValue (use largest matching)
                applied = 0.0
                for slab in sorted(slabs, key=lambda x: float(x.get('minValue', 0) or 0)):
                    if sv >= float(slab.get('minValue', 0) or 0):
                        applied = float(slab.get('payoutFlat', 0) or 0)
                incentive += applied * sq

        else:  # per_unit (default)
            incentive = qty * rate

    # Pattern #9 — penalty modifiers (EOL / attachment %)
    penalty_factor = float(rule.get('penaltyReductionFactor') or 0.5)
    applied_penalty: Optional[str] = None

    eol_floor = rule.get('penaltyReductionIfEolBelow')
    if eol_floor is not None:
        eol_pct = _eol_contribution_pct(all_sales, bucket['storeId'])
        if eol_pct < float(eol_floor):
            incentive *= penalty_factor
            applied_penalty = f'EOL {eol_pct:.1f}% < {eol_floor}% → ×{penalty_factor}'

    attach_floor = rule.get('penaltyReductionIfAttachBelow')
    attach_cat = rule.get('penaltyReductionAttachCategory') or 'AUDIO & VIDEO'
    if attach_floor is not None:
        attach_pct = _category_attachment_pct(all_sales, bucket['storeId'], attach_cat)
        if attach_pct < float(attach_floor):
            incentive *= penalty_factor
            applied_penalty = (
                f'{attach_cat} attach {attach_pct:.1f}% < {attach_floor}% '
                f'→ ×{penalty_factor}'
            )

    info: Dict[str, Any] = {
        'ruleId': rule['id'],
        'ruleName': rule.get('name', ''),
        'category': bucket['category'],
        'matchType': (
            'sku' if rule.get('sku')
            else 'brand' if (rule.get('brand') or rule.get('brands'))
            else 'category'
        ),
        'incentiveType': incentive_type,
        'rateType': rate_type,
        'totalQty': bucket['totalQty'],
        'qualifiedQty': qty,
        'totalValue': bucket['totalValue'],
        'qualifiedValue': val,
        'totalProfit':    round(bucket.get('totalProfit', 0.0), 2),
        'qualifiedProfit': round(bucket.get('qualifiedProfit', 0.0), 2),
        'profitBaseline': bucket.get('profitBaseline', 'mop6'),
        'billCount': len(bucket['bills']),
        'disqualifiedBills': bucket['disqualifiedBills'],
        'rateApplied': rate,
        'incentive': round(incentive, 2),
        'qualified': qualified,
    }
    if disqualifier_reason:
        info['disqualifierReason'] = disqualifier_reason
    if achieved_slab:
        info['achievedSlab'] = achieved_slab
    if next_slab:
        info['nextSlab'] = next_slab
        info['unitsToNext'] = max(0, next_slab['minUnits'] - qty)
    if applied_penalty:
        info['appliedPenalty'] = applied_penalty

    return incentive, info
