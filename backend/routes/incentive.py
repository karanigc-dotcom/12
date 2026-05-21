"""Promoter Incentive Management — sales sync, rules, calculation, approval."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from pydantic import BaseModel
import uuid
import io
import logging
import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from core.security import User, get_current_user, require_admin, require_head
from core.database import db
from core.config import MAX_PAGE_SIZE, SAP_PUSH_API_KEY, IST_OFFSET
from fastapi import Header
from services.incentive_calc_v2 import recalculate_month_v2
from services.incentive_payout_bridge import publish_incentives_to_payouts

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Incentive Management"])


# ==================== MODELS ====================

class IncentiveRuleCreate(BaseModel):
    name: str
    incentiveType: str  # 'per_unit' | 'percent_sales' | 'slab_units' | 'slab_mixed' | legacy 'slab'
    rateType: str = 'flat'  # legacy: 'flat' (₹ amount) or 'percent' (% of sales value)
    applicableTo: str = 'promoter'  # 'promoter' or 'store_manager'

    # ─── v1 matchers (kept for back-compat) ─────────────────────────
    category: Optional[str] = None
    brand: Optional[str] = None
    sku: Optional[str] = None
    rate: Optional[float] = None
    slabs: Optional[List[dict]] = None
    priceCondition: Optional[str] = None  # 'at_vsp', 'at_mop1'..'at_mop6', 'mop1_less_pct', 'mop3_less_pct'
    priceThresholdPercent: Optional[float] = None

    # ─── v2 matchers (additive; all 12 PPT-rule patterns) ───────────
    brands: Optional[List[str]] = None             # multi-brand
    categories: Optional[List[str]] = None         # multi-category
    productDescs: Optional[List[str]] = None       # AIR CONDITIONER / REFRIGERATOR
    charDescs: Optional[List[str]] = None          # sub-type (INVERTER SPLIT AC vs WINDOW AC)
    eolFlagsIn: Optional[List[str]] = None         # ['E'] / ['E','P'] / ['N']
    additive: Optional[bool] = False               # rule fires alongside best-match
    capacityMinTons: Optional[float] = None         # 1.5 → 1.5T+
    minVspPrice: Optional[float] = None
    maxVspPrice: Optional[float] = None
    excludeEol: Optional[bool] = False
    excludeCustomerGroups: Optional[List[str]] = None

    # Discount disqualifier
    maxDiscountPercent: Optional[float] = None

    # Role-specific rates (override `rate`)
    promoterRate: Optional[float] = None
    managerRate: Optional[float] = None
    storeStaffRate: Optional[float] = None
    storeManagerMobileRate: Optional[float] = None
    clusterManagerRate: Optional[float] = None
    headRate: Optional[float] = None
    promoterInchargeRate: Optional[float] = None
    billingExecutiveRate: Optional[float] = None
    districtManagerRate: Optional[float] = None
    mobileDistrictManagerRate: Optional[float] = None

    # Profit-based mechanism (for incentiveType in {profit_flat, profit_percent, slab_profit})
    profitBaseline: Optional[str] = None  # 'mop2'..'mop6' | 'vspPrice' | 'taxableValue'

    # Minimum monthly units qualifier
    minMonthlyUnits: Optional[int] = None
    minMonthlyUnitsAppliesTo: Optional[str] = 'both'  # 'promoter' | 'store_manager' | 'both'

    # Target gate
    requiresMonthlyTargetMet: Optional[bool] = False
    requiresMonthlyTargetMetAppliesTo: Optional[str] = 'manager'

    # Penalty modifiers
    penaltyReductionIfEolBelow: Optional[float] = None       # e.g. 5.0 (%)
    penaltyReductionIfAttachBelow: Optional[float] = None    # e.g. 25.0 (%)
    penaltyReductionAttachCategory: Optional[str] = None     # default 'AUDIO & VIDEO'
    penaltyReductionFactor: Optional[float] = 0.5            # multiplier when triggered

    # Window
    validFrom: str
    validTo: str
    active: bool = True


class ManualAdjustment(BaseModel):
    promoterId: str
    month: str  # YYYY-MM
    adjustment: float
    reason: str


# ==================== SAP PUSH — SALES TRANSACTIONS ====================

@router.post('/admin/sap/push-sales')
async def sap_push_sales(request: dict, x_api_key: str = Header(alias='X-API-Key')):
    """Receive daily sales transactions from SAP. Same API key as inventory push."""
    if not SAP_PUSH_API_KEY or x_api_key != SAP_PUSH_API_KEY:
        raise HTTPException(status_code=401, detail='Invalid API key')

    transactions = request.get('transactions', [])
    if not transactions:
        raise HTTPException(status_code=400, detail='No transactions provided')

    inserted = 0
    errors = []
    for idx, t in enumerate(transactions):
        bill_no = t.get('billNo') or t.get('BillNo', '')
        if not bill_no:
            errors.append({'index': idx, 'error': 'Missing billNo'})
            continue
        # Upsert by billNo to handle updates
        await db.sales_transactions.update_one(
            {'billNo': str(bill_no)},
            {'$set': {
                'billNo': str(bill_no),
                'billDate': t.get('billDate') or t.get('BillDate', ''),
                'storeId': t.get('storeId') or t.get('StoreId', ''),
                'promoterId': t.get('promoterId') or t.get('PromoterId', ''),
                'sku': t.get('sku') or t.get('SKU', ''),
                'category': t.get('category') or t.get('Category', ''),
                'brand': t.get('brand') or t.get('Brand', ''),
                'quantity': float(t.get('quantity') or t.get('Quantity', 0)),
                'salesValue': float(t.get('salesValue') or t.get('SalesValue', 0)),
                'mop1': float(t.get('mop1') or t.get('MOP1', 0)),
                'mop3': float(t.get('mop3') or t.get('MOP3', 0)),
                'billStatus': t.get('billStatus') or t.get('BillStatus', 'Active'),
                'source': 'sap_push',
                'updatedAt': datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True,
        )
        inserted += 1

    # Recalculate incentives for affected months
    months = set()
    for t in transactions:
        bd = t.get('billDate') or t.get('BillDate', '')
        if bd and len(bd) >= 7:
            months.add(bd[:7])
    for m in months:
        await recalculate_month_incentives(m)

    return {'success': True, 'inserted': inserted, 'errors': errors, 'monthsRecalculated': list(months)}


# ==================== ADMIN — MANUAL UPLOAD ====================


@router.get('/admin/download-template/sales')
async def download_sales_template(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Sales'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['BillNo', 'BillDate', 'StoreId', 'PromoterId', 'SKU', 'Category', 'Brand', 'Quantity', 'SalesValue', 'BillStatus'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    ws.append(['INV001', '2026-03-01', 'STR001', 'promoter-uuid', 'BAT-100AH', 'Battery', 'Exide', 5, 25000, 'Active'])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': 'attachment; filename=sales_template.xlsx'})


@router.post('/admin/upload-sales')
async def upload_sales(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    contents = await file.read()
    wb_f = openpyxl.load_workbook(io.BytesIO(contents))
    ws = wb_f.active
    results = {'success': 0, 'errors': [], 'total': 0}
    months = set()

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            bill_no = str(row[0]).strip() if row[0] else None
            if not bill_no:
                results['errors'].append({'row': row_idx, 'error': 'Missing BillNo'})
                continue
            bill_date = str(row[1]).strip() if row[1] else ''
            if bill_date and len(bill_date) >= 7:
                months.add(bill_date[:7])
            await db.sales_transactions.update_one(
                {'billNo': bill_no},
                {'$set': {
                    'billNo': bill_no, 'billDate': bill_date,
                    'storeId': str(row[2]).strip() if len(row) > 2 and row[2] else '',
                    'promoterId': str(row[3]).strip() if len(row) > 3 and row[3] else '',
                    'sku': str(row[4]).strip() if len(row) > 4 and row[4] else '',
                    'category': str(row[5]).strip() if len(row) > 5 and row[5] else '',
                    'brand': str(row[6]).strip() if len(row) > 6 and row[6] else '',
                    'quantity': float(row[7]) if len(row) > 7 and row[7] else 0,
                    'salesValue': float(row[8]) if len(row) > 8 and row[8] else 0,
                    'mop1': float(row[9]) if len(row) > 9 and row[9] else 0,
                    'mop3': float(row[10]) if len(row) > 10 and row[10] else 0,
                    'billStatus': str(row[11]).strip() if len(row) > 11 and row[11] else 'Active',
                    'source': 'manual_upload', 'updatedAt': datetime.now(timezone.utc).isoformat(),
                }}, upsert=True)
            results['success'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'error': str(e)})

    for m in months:
        await recalculate_month_incentives(m)

    return results


# ==================== ADMIN — INCENTIVE RULES CRUD ====================

@router.get('/admin/incentive-rules')
async def get_incentive_rules(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await db.incentive_rules.find({}, {'_id': 0}).sort('category', 1).to_list(200)


@router.post('/admin/incentive-rules')
async def create_incentive_rule(data: IncentiveRuleCreate, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    doc = {
        'id': str(uuid.uuid4()), 'name': data.name, 'incentiveType': data.incentiveType,
        'rateType': data.rateType, 'applicableTo': data.applicableTo,
        # v1 matchers
        'category': data.category or '', 'brand': data.brand or '', 'sku': data.sku or '',
        'rate': data.rate,
        'slabs': sorted(data.slabs or [], key=lambda s: s.get('minUnits', s.get('minQty', 0))),
        'priceCondition': data.priceCondition or 'none',
        'priceThresholdPercent': data.priceThresholdPercent,
        # v2 matchers
        'brands': data.brands or [],
        'categories': data.categories or [],
        'productDescs': data.productDescs or [],
        'capacityMinTons': data.capacityMinTons,
        'minVspPrice': data.minVspPrice,
        'maxVspPrice': data.maxVspPrice,
        'excludeEol': bool(data.excludeEol),
        'excludeCustomerGroups': data.excludeCustomerGroups or [],
        'maxDiscountPercent': data.maxDiscountPercent,
        'promoterRate': data.promoterRate,
        'managerRate': data.managerRate,
        'storeStaffRate': data.storeStaffRate,
        'minMonthlyUnits': data.minMonthlyUnits,
        'minMonthlyUnitsAppliesTo': data.minMonthlyUnitsAppliesTo or 'both',
        'requiresMonthlyTargetMet': bool(data.requiresMonthlyTargetMet),
        'requiresMonthlyTargetMetAppliesTo': data.requiresMonthlyTargetMetAppliesTo or 'manager',
        'penaltyReductionIfEolBelow': data.penaltyReductionIfEolBelow,
        'penaltyReductionIfAttachBelow': data.penaltyReductionIfAttachBelow,
        'penaltyReductionAttachCategory': data.penaltyReductionAttachCategory,
        'penaltyReductionFactor': data.penaltyReductionFactor if data.penaltyReductionFactor is not None else 0.5,
        # window
        'validFrom': data.validFrom, 'validTo': data.validTo, 'active': data.active,
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }
    await db.incentive_rules.insert_one(doc)
    doc.pop('_id', None)
    return doc


@router.put('/admin/incentive-rules/{rule_id}')
async def update_incentive_rule(rule_id: str, data: IncentiveRuleCreate, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    update_fields = {
        'name': data.name, 'incentiveType': data.incentiveType, 'rateType': data.rateType,
        'applicableTo': data.applicableTo,
        'category': data.category or '', 'brand': data.brand or '', 'sku': data.sku or '',
        'rate': data.rate,
        'slabs': sorted(data.slabs or [], key=lambda s: s.get('minUnits', s.get('minQty', 0))),
        'priceCondition': data.priceCondition or 'none',
        'priceThresholdPercent': data.priceThresholdPercent,
        # v2
        'brands': data.brands or [],
        'categories': data.categories or [],
        'productDescs': data.productDescs or [],
        'capacityMinTons': data.capacityMinTons,
        'minVspPrice': data.minVspPrice,
        'maxVspPrice': data.maxVspPrice,
        'excludeEol': bool(data.excludeEol),
        'excludeCustomerGroups': data.excludeCustomerGroups or [],
        'maxDiscountPercent': data.maxDiscountPercent,
        'promoterRate': data.promoterRate,
        'managerRate': data.managerRate,
        'storeStaffRate': data.storeStaffRate,
        'minMonthlyUnits': data.minMonthlyUnits,
        'minMonthlyUnitsAppliesTo': data.minMonthlyUnitsAppliesTo or 'both',
        'requiresMonthlyTargetMet': bool(data.requiresMonthlyTargetMet),
        'requiresMonthlyTargetMetAppliesTo': data.requiresMonthlyTargetMetAppliesTo or 'manager',
        'penaltyReductionIfEolBelow': data.penaltyReductionIfEolBelow,
        'penaltyReductionIfAttachBelow': data.penaltyReductionIfAttachBelow,
        'penaltyReductionAttachCategory': data.penaltyReductionAttachCategory,
        'penaltyReductionFactor': data.penaltyReductionFactor if data.penaltyReductionFactor is not None else 0.5,
        'validFrom': data.validFrom, 'validTo': data.validTo, 'active': data.active,
    }
    await db.incentive_rules.update_one({'id': rule_id}, {'$set': update_fields})
    return await db.incentive_rules.find_one({'id': rule_id}, {'_id': 0})


@router.delete('/admin/incentive-rules/{rule_id}')
async def delete_incentive_rule(rule_id: str, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.incentive_rules.delete_one({'id': rule_id})
    return {'success': True}


# ==================== INCENTIVE CALCULATION ENGINE ====================

async def recalculate_month_incentives(month: str):
    """Recalculate incentives for all promoters AND store managers for a given month.

    Delegates to the v2 engine which supports the 12 PPT-derived rule patterns
    (per-unit, brand-list, price-band, slab, capacity-gate, role-target gate,
    %-of-sales, EOL/attachment penalty, min-monthly-units qualifier, mixed
    slab, discount disqualifier, multi-brand OR). v2 also normalises
    category matching to upper-case so rules with `category='AC per Cooler'`
    correctly match sales with `category='AC PER COOLER'` (the sales ingest
    pipeline upper-cases the ItemGroup).
    """
    logger.info(f"Recalculating incentives for {month} (calc engine v2)")
    result = await recalculate_month_v2(month)
    logger.info(
        f"Incentives recalculated for {month} — {result.get('promoters', 0)} promoter rows, "
        f"{result.get('storeManagers', 0)} manager rows"
    )


async def _calc_incentives_for_role(month, sales, role_rules, role_type):
    """Calculate incentives for either promoters or store managers."""
    if not role_rules:
        return

    def find_rule(sku, brand, category):
        for r in role_rules:
            if r.get('sku') and r['sku'] == sku:
                return r
        for r in role_rules:
            if r.get('brand') and r['brand'] == brand and not r.get('sku'):
                if not r.get('category') or r['category'] == category:
                    return r
        for r in role_rules:
            if r.get('category') and r['category'] == category and not r.get('sku') and not r.get('brand'):
                return r
        return None

    def check_price(rule, unit_price, mop1, mop3):
        """Check if price condition is met."""
        pc = rule.get('priceCondition', 'none')
        if pc == 'none' or not pc:
            return True
        threshold_pct = rule.get('priceThresholdPercent', 0) or 0
        if pc == 'at_mop1':
            return mop1 > 0 and unit_price >= mop1
        elif pc == 'mop1_less_pct':
            return mop1 > 0 and unit_price >= mop1 * (1 - threshold_pct / 100)
        elif pc == 'at_mop3':
            return mop3 > 0 and unit_price >= mop3
        elif pc == 'mop3_less_pct':
            return mop3 > 0 and unit_price >= mop3 * (1 - threshold_pct / 100)
        return True

    sales = await db.sales_transactions.find({
        'billDate': {'$regex': f'^{month}'}, 'billStatus': {'$ne': 'Cancelled'}
    }, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    # For promoters: group by promoterId. For store managers: group by storeId
    buckets = {}
    for s in sales:
        if role_type == 'promoter':
            person_id = s.get('promoterId', '')
        else:
            person_id = s.get('storeId', '')  # Store manager incentive = per store
        if not person_id:
            continue
        sku = s.get('sku', '')
        brand = s.get('brand', '')
        cat = s.get('category', '')
        qty = s.get('quantity', 0)
        val = s.get('salesValue', 0)
        mop1 = s.get('mop1', 0)
        mop3 = s.get('mop3', 0)

        rule = find_rule(sku, brand, cat)
        if not rule:
            continue

        unit_price = val / qty if qty else 0
        price_ok = check_price(rule, unit_price, mop1, mop3)

        rid = rule['id']
        key = f"{person_id}_{rid}"
        if key not in buckets:
            buckets[key] = {
                'personId': person_id, 'ruleId': rid, 'ruleName': rule['name'],
                'ruleType': rule['incentiveType'], 'matchType': 'sku' if rule.get('sku') else ('brand' if rule.get('brand') else 'category'),
                'matchValue': rule.get('sku') or rule.get('brand') or rule.get('category', ''),
                'category': cat, 'totalQty': 0, 'qualifiedQty': 0,
                'totalValue': 0, 'qualifiedValue': 0, 'bills': [], 'disqualifiedBills': 0,
                'rule': rule,
            }
        b = buckets[key]
        b['totalQty'] += qty
        b['totalValue'] += val
        b['bills'].append(s.get('billNo', ''))
        if price_ok:
            b['qualifiedQty'] += qty
            b['qualifiedValue'] += val
        else:
            b['disqualifiedBills'] += 1

    all_person_ids = list(set(b['personId'] for b in buckets.values()))

    # For store_manager, resolve person to actual manager user
    for person_id in all_person_ids:
        if role_type == 'store_manager':
            manager = await db.users.find_one({'role': 'manager', 'storeId': person_id}, {'_id': 0})
            record_id = manager['id'] if manager else person_id
            person_name = manager.get('email', '') if manager else ''
            store_id = person_id
            store = await db.stores.find_one({'storeId': person_id}, {'_id': 0, 'name': 1})
            store_name = store.get('name', '') if store else ''
        else:
            record_id = person_id
            promoter = await db.promoters.find_one({'id': person_id}, {'_id': 0})
            person_name = promoter.get('name', '') if promoter else ''
            store_id = promoter.get('storeId', '') if promoter else ''
            store_name = promoter.get('storeName', '') if promoter else ''

        existing = await db.promoter_monthly_incentives.find_one(
            {'promoterId': record_id, 'month': month, 'roleType': role_type}, {'_id': 0}
        )
        if existing and existing.get('status') == 'Locked':
            continue

        category_breakdown = []
        total_incentive = 0

        for key, b in buckets.items():
            if b['personId'] != person_id:
                continue
            rule = b['rule']
            calc_qty = b['qualifiedQty']
            incentive = 0
            slab_info = None

            rate_type = rule.get('rateType', 'flat')
            calc_value = b['qualifiedValue']

            if rule['incentiveType'] == 'per_unit':
                if rate_type == 'percent':
                    incentive = calc_value * (rule.get('rate', 0) or 0) / 100
                else:
                    incentive = calc_qty * (rule.get('rate', 0) or 0)
            elif rule['incentiveType'] == 'slab':
                slabs = rule.get('slabs', [])
                achieved_slab = next_slab = None
                for slab in slabs:
                    if calc_qty >= slab.get('minQty', 0):
                        achieved_slab = slab
                    elif next_slab is None:
                        next_slab = slab
                if achieved_slab:
                    if rate_type == 'percent':
                        incentive = calc_value * (achieved_slab.get('amount', 0)) / 100
                    else:
                        incentive = achieved_slab.get('amount', 0)
                slab_info = {
                    'currentQty': calc_qty, 'achievedSlab': achieved_slab, 'nextSlab': next_slab,
                    'unitsToNext': (next_slab['minQty'] - calc_qty) if next_slab else 0,
                }

            pc = rule.get('priceCondition', 'none')
            price_label = None
            if pc and pc != 'none':
                pct = rule.get('priceThresholdPercent', 0) or 0
                labels = {'at_mop1': 'At MOP1', 'mop1_less_pct': f'MOP1 -{pct}%', 'at_mop3': 'At MOP3', 'mop3_less_pct': f'MOP3 -{pct}%'}
                price_label = labels.get(pc, pc)

            category_breakdown.append({
                'category': b['category'], 'matchType': b['matchType'], 'matchValue': b['matchValue'],
                'totalQty': b['totalQty'], 'qualifiedQty': b['qualifiedQty'],
                'totalValue': b['totalValue'], 'qualifiedValue': b['qualifiedValue'],
                'incentive': round(incentive, 2), 'ruleType': rule['incentiveType'],
                'rateType': rate_type,
                'ruleName': rule['name'], 'slabInfo': slab_info,
                'billCount': len(b['bills']), 'disqualifiedBills': b['disqualifiedBills'],
                'priceCondition': price_label,
            })
            total_incentive += incentive

        manual_adj = existing.get('manualAdjustment', 0) if existing else 0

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
                'totalIncentive': total_incentive,
                'manualAdjustment': manual_adj,
                'finalAmount': total_incentive + manual_adj,
                'status': 'Projected',
                'updatedAt': datetime.now(timezone.utc).isoformat(),
            },
            '$setOnInsert': {'createdAt': datetime.now(timezone.utc).isoformat()}},
            upsert=True,
        )

    logger.info(f"Incentives recalculated for {month}")


@router.post('/admin/recalculate-incentives')
async def trigger_recalculate(month: str, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await recalculate_month_incentives(month)
    return {'success': True, 'month': month}


# ==================== PROMOTER — MY INCENTIVES ====================

@router.get('/promoter/my-incentives')
async def get_my_incentives(current_user: User = Depends(get_current_user)):
    if current_user.role != 'promoter':
        raise HTTPException(status_code=403, detail='Promoter access required')

    promoter = await db.promoters.find_one({'userId': current_user.id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    ist = datetime.now(timezone.utc) + IST_OFFSET
    current_month = ist.strftime('%Y-%m')

    # Current month incentive
    current = await db.promoter_monthly_incentives.find_one(
        {'promoterId': promoter['id'], 'month': current_month,
         'roleType': {'$in': ['promoter', None]}}, {'_id': 0})

    history = await db.promoter_monthly_incentives.find(
        {'promoterId': promoter['id'], 'month': {'$lt': current_month},
         'roleType': {'$in': ['promoter', None]}},
        {'_id': 0, 'categoryBreakdown': 0}).sort('month', -1).limit(6).to_list(6)

    return {'currentMonth': current_month, 'current': current, 'history': history}


@router.get('/manager/my-incentives')
async def get_manager_incentives(current_user: User = Depends(get_current_user)):
    if current_user.role not in ('manager', 'manager_mobile', 'manager_accounts'):
        raise HTTPException(status_code=403, detail='Manager access required')
    ist = datetime.now(timezone.utc) + IST_OFFSET
    current_month = ist.strftime('%Y-%m')
    current = await db.promoter_monthly_incentives.find_one(
        {'promoterId': current_user.id, 'month': current_month, 'roleType': 'store_manager'}, {'_id': 0})
    history = await db.promoter_monthly_incentives.find(
        {'promoterId': current_user.id, 'month': {'$lt': current_month}, 'roleType': 'store_manager'},
        {'_id': 0, 'categoryBreakdown': 0}).sort('month', -1).limit(6).to_list(6)
    return {'currentMonth': current_month, 'current': current, 'history': history}


@router.get('/manager/my-incentive-bills')
async def get_manager_incentive_bills(month: str, current_user: User = Depends(get_current_user)):
    if current_user.role not in ('manager', 'manager_mobile', 'manager_accounts'):
        raise HTTPException(status_code=403, detail='Manager access required')
    bills = await db.sales_transactions.find(
        {'storeId': current_user.storeId, 'billDate': {'$regex': f'^{month}'}, 'billStatus': 'Active'},
        {'_id': 0}).sort('billDate', -1).to_list(1000)
    return {'month': month, 'bills': bills, 'totalBills': len(bills)}


@router.get('/promoter/my-incentive-bills')
async def get_my_incentive_bills(month: str, current_user: User = Depends(get_current_user)):
    """Get bill-level breakdown for a specific month."""
    if current_user.role != 'promoter':
        raise HTTPException(status_code=403, detail='Promoter access required')

    promoter = await db.promoters.find_one({'userId': current_user.id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    bills = await db.sales_transactions.find(
        {'promoterId': promoter['id'], 'billDate': {'$regex': f'^{month}'}, 'billStatus': 'Active'},
        {'_id': 0}
    ).sort('billDate', -1).to_list(1000)

    return {'month': month, 'bills': bills, 'totalBills': len(bills)}


# ==================== HEAD — INCENTIVE REVIEW ====================


@router.get('/head/promoter-incentives')
async def head_promoter_incentives(month: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    target_month = month or ist.strftime('%Y-%m')
    store_ids = current_user.assignedStores or []

    incentives = await db.promoter_monthly_incentives.find(
        {'month': target_month, 'storeId': {'$in': store_ids}}, {'_id': 0}
    ).sort('promoterName', 1).to_list(MAX_PAGE_SIZE)

    # Store-wise totals
    store_totals = {}
    for inc in incentives:
        sid = inc.get('storeId', '')
        if sid not in store_totals:
            store_totals[sid] = {'storeId': sid, 'storeName': inc.get('storeName', ''), 'total': 0, 'count': 0}
        store_totals[sid]['total'] += inc.get('finalAmount', 0)
        store_totals[sid]['count'] += 1

    total_payout = sum(i.get('finalAmount', 0) for i in incentives)

    return {
        'month': target_month, 'incentives': incentives,
        'storeTotals': list(store_totals.values()),
        'totalPayout': total_payout, 'totalPromoters': len(incentives),
    }


@router.post('/head/incentive-adjustment')
async def head_manual_adjustment(data: ManualAdjustment, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    inc = await db.promoter_monthly_incentives.find_one(
        {'promoterId': data.promoterId, 'month': data.month}, {'_id': 0}
    )
    if not inc:
        raise HTTPException(status_code=404, detail='Incentive record not found')
    if inc.get('status') == 'Locked':
        raise HTTPException(status_code=400, detail='Month is locked, cannot adjust')

    new_final = inc.get('totalIncentive', 0) + data.adjustment
    await db.promoter_monthly_incentives.update_one(
        {'promoterId': data.promoterId, 'month': data.month},
        {'$set': {
            'manualAdjustment': data.adjustment, 'adjustmentReason': data.reason,
            'adjustedBy': current_user.email, 'finalAmount': new_final,
        }}
    )
    return {'success': True, 'finalAmount': new_final}


@router.post('/head/lock-incentives')
async def lock_month_incentives(month: str, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    store_ids = current_user.assignedStores or []
    result = await db.promoter_monthly_incentives.update_many(
        {'month': month, 'storeId': {'$in': store_ids}, 'status': {'$ne': 'Locked'}},
        {'$set': {'status': 'Locked', 'lockedBy': current_user.email,
                  'lockedAt': datetime.now(timezone.utc).isoformat()}}
    )
    # Auto-publish locked incentives to the payouts pipeline (choice 3c)
    bridge = await publish_incentives_to_payouts(
        month,
        statuses=['Locked'],
        store_ids=store_ids,
        actor_user_id=current_user.id,
        actor_email=current_user.email,
    )
    return {
        'success': True,
        'locked': result.modified_count,
        'autoPublishedToPayouts': bridge,
    }


@router.post('/head/approve-incentives')
async def approve_month_incentives(month: str, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    store_ids = current_user.assignedStores or []
    result = await db.promoter_monthly_incentives.update_many(
        {'month': month, 'storeId': {'$in': store_ids}, 'status': 'Projected'},
        {'$set': {'status': 'Approved', 'approvedBy': current_user.email,
                  'approvedAt': datetime.now(timezone.utc).isoformat()}}
    )
    return {'success': True, 'approved': result.modified_count}


# ==================== ADMIN — OVERVIEW ====================

@router.get('/admin/incentive-overview')
async def admin_incentive_overview(month: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    target_month = month or ist.strftime('%Y-%m')

    incentives = await db.promoter_monthly_incentives.find(
        {'month': target_month}, {'_id': 0}
    ).to_list(MAX_PAGE_SIZE)

    total_payout = sum(i.get('finalAmount', 0) for i in incentives)
    projected = len([i for i in incentives if i.get('status') == 'Projected'])
    approved = len([i for i in incentives if i.get('status') == 'Approved'])
    locked = len([i for i in incentives if i.get('status') == 'Locked'])

    # Sales stats
    sales_count = await db.sales_transactions.count_documents({
        'billDate': {'$regex': f'^{target_month}'}, 'billStatus': 'Active'
    })

    return {
        'month': target_month, 'totalPromoters': len(incentives),
        'totalPayout': total_payout, 'projected': projected,
        'approved': approved, 'locked': locked, 'activeSales': sales_count,
        'incentives': incentives,
    }


# ==================== ADMIN — PUBLISH TO PAYOUTS BRIDGE ====================

@router.post('/admin/incentives/publish-to-payouts')
async def admin_publish_to_payouts(
    month: str,
    include_projected: bool = False,
    role: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Manually publish computed incentives → promoter_payouts pipeline.

    Default: only publishes rows in status Locked OR Approved.
    Pass `include_projected=true` to also publish projected rows (useful
    for previewing the downstream flow before head approval).
    """
    require_admin(current_user)
    statuses = ['Projected', 'Locked', 'Approved'] if include_projected else ['Locked', 'Approved']
    if role and role not in ('promoter', 'store_manager'):
        raise HTTPException(status_code=400, detail='role must be promoter or store_manager')

    result = await publish_incentives_to_payouts(
        month,
        statuses=statuses,
        actor_user_id=current_user.id,
        actor_email=current_user.email,
        only_role=role,
    )
    return result
