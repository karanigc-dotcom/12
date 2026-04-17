"""Attendance analytics, dashboard, drilldown, and search routes.

Provides unified endpoints for admin, power_user, head, and incharge roles.
Uses services/store_access.py to resolve store IDs by role.
"""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
from typing import Optional
import asyncio
import io
import logging
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from core.security import User, get_current_user, require_admin, require_head, require_promoter_incharge
from core.database import db
from core.config import MAX_PAGE_SIZE, IST_OFFSET
from routes.utils import build_date_filter
from services.store_access import get_store_ids_for_user

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Attendance Analytics"])

ACTIVE_STATUS = 'active'


# ─── Shared helpers ───

def _get_default_dates(date_from: str = None, date_to: str = None) -> tuple[str, str]:
    ist = datetime.now(timezone.utc) + IST_OFFSET
    if not date_to:
        date_to = ist.strftime('%Y-%m-%d')
    if not date_from:
        date_from = date_to
    return date_from, date_to


async def _resolve_store_ids(current_user: User) -> list | None:
    """Resolve store IDs using centralized service."""
    return await get_store_ids_for_user(current_user)


# ─── Dashboard ───

async def _build_promoter_dashboard(store_ids: list = None, brand: str = None):
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')
    thirty_days_ago = (ist - timedelta(days=30)).strftime('%Y-%m-%d')

    p_query = {'status': ACTIVE_STATUS}
    if store_ids:
        p_query['storeId'] = {'$in': store_ids}
    if brand and brand != 'all':
        p_query['brand'] = brand

    att_query = {'date': today}
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    if brand and brand != 'all':
        att_query['brand'] = brand

    # Phase 1: Fire all independent queries in parallel
    att_pipeline = [
        {'$match': att_query},
        {'$group': {'_id': None,
                    'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                    'weekOff': {'$sum': {'$cond': [{'$eq': ['$weekOff', True]}, 1, 0]}},
                    'presentIds': {'$addToSet': {'$cond': [{'$eq': ['$present', True]}, '$promoterId', None]}},
        }}
    ]
    brand_pipeline = [{'$match': p_query}, {'$group': {'_id': '$brand', 'total': {'$sum': 1}}}]
    brand_present_pipeline = [
        {'$match': {**att_query, 'present': True, 'weekOff': {'$ne': True}}},
        {'$group': {'_id': '$brand', 'present': {'$sum': 1}}}
    ]
    freq_pipeline = [
        {'$match': {'date': {'$gte': thirty_days_ago, '$lte': today}, 'present': False, 'weekOff': {'$ne': True}} | ({'storeId': {'$in': store_ids}} if store_ids else {})},
        {'$group': {'_id': '$promoterId', 'promoterName': {'$first': '$promoterName'}, 'brand': {'$first': '$brand'},
                    'storeName': {'$first': '$storeName'}, 'count': {'$sum': 1}}},
        {'$match': {'count': {'$gte': 3}}},
        {'$sort': {'count': -1}}, {'$limit': 50}
    ]

    (total, all_brands, att_agg, brand_agg, brand_present, frequent_absent, ver_count) = await asyncio.gather(
        db.promoters.count_documents(p_query),
        db.promoters.distinct('brand', {'status': ACTIVE_STATUS} | ({'storeId': {'$in': store_ids}} if store_ids else {})),
        db.promoter_attendance.aggregate(att_pipeline).to_list(1),
        db.promoters.aggregate(brand_pipeline).to_list(100),
        db.promoter_attendance.aggregate(brand_present_pipeline).to_list(100),
        db.promoter_attendance.aggregate(freq_pipeline).to_list(50),
        db.promoter_verifications.count_documents({'date': today} | ({'storeId': {'$in': store_ids}} if store_ids else {})),
    )

    att_data = att_agg[0] if att_agg else {'present': 0, 'weekOff': 0, 'presentIds': []}
    present_today = att_data['present']
    week_off_today = att_data['weekOff']
    absent_today = max(total - present_today - week_off_today, 0)

    brand_totals = {b['_id']: b['total'] for b in brand_agg}
    brand_present_map = {b['_id']: b['present'] for b in brand_present}
    brand_stats = [{'brand': b, 'total': brand_totals.get(b, 0),
                    'present': brand_present_map.get(b, 0),
                    'percentage': round(brand_present_map.get(b, 0) / brand_totals[b] * 100) if brand_totals.get(b) else 0}
                   for b in brand_totals]

    pending_ver = max(present_today - ver_count, 0)

    # Phase 2: Store gaps (separate because it's expensive and optional)
    store_gaps = []
    try:
        gap_pipeline = [
            {'$match': p_query},
            {'$lookup': {'from': 'promoter_attendance', 'let': {'pid': '$id'},
                         'pipeline': [{'$match': {'$expr': {'$and': [{'$eq': ['$promoterId', '$$pid']}, {'$eq': ['$date', today]}, {'$eq': ['$present', True]}]}}}],
                         'as': 'att'}},
            {'$match': {'att': {'$size': 0}}},
            {'$group': {'_id': '$storeId', 'storeName': {'$first': '$storeName'}, 'count': {'$sum': 1}, 'names': {'$push': '$name'}}},
            {'$limit': 50}
        ]
        store_gaps_raw = await db.promoters.aggregate(gap_pipeline).to_list(50)
        store_gaps = [{'storeId': g['_id'], 'storeName': g['storeName'], 'absentCount': g['count'], 'absent': g['names'][:10]} for g in store_gaps_raw]
    except Exception:
        pass

    return {
        'date': today, 'totalPromoters': total, 'brands': sorted(all_brands),
        'presentToday': present_today, 'absentToday': absent_today, 'weekOffToday': week_off_today,
        'presentPercent': round(present_today / total * 100) if total else 0,
        'absentPercent': round(absent_today / total * 100) if total else 0,
        'brandStats': brand_stats, 'storeGaps': store_gaps,
        'frequentAbsent': [{'promoterId': f['_id'], 'promoterName': f['promoterName'], 'brand': f['brand'],
                            'storeName': f['storeName'], 'count': f['count']} for f in frequent_absent],
        'pendingVerification': pending_ver,
    }


# ─── Unified dashboard endpoints ───

@router.get('/admin/promoter-dashboard')
async def admin_promoter_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await _build_promoter_dashboard(brand=brand)


@router.get('/head/promoter-dashboard')
async def head_promoter_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    return await _build_promoter_dashboard(current_user.assignedStores or [], brand=brand)


@router.get('/power/promoter-dashboard')
async def power_promoter_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    sids = await get_store_ids_for_user(current_user)
    return await _build_promoter_dashboard(sids, brand=brand)


@router.get('/incharge/promoter-dashboard')
async def incharge_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
    return await _build_promoter_dashboard(brand=brand)


# ─── Detail list ───

async def _get_promoter_detail_list(list_type, store_ids=None, brand=None):
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')
    p_query = {'status': ACTIVE_STATUS}
    if store_ids:
        p_query['storeId'] = {'$in': store_ids}
    if brand and brand != 'all':
        p_query['brand'] = brand

    fields = {'_id': 0, 'name': 1, 'brand': 1, 'storeName': 1, 'storeId': 1, 'mobile': 1, 'category': 1, 'weeklyOffDay': 1}

    if list_type == 'total':
        return await db.promoters.find(p_query, fields).sort('name', 1).to_list(MAX_PAGE_SIZE)

    att_query = {'date': today}
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    today_att = await db.promoter_attendance.find(att_query, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    present_map = {a['promoterId']: a for a in today_att if a.get('present') and not a.get('weekOff')}
    weekoff_ids = {a['promoterId'] for a in today_att if a.get('weekOff')}

    if list_type == 'present':
        promoters = await db.promoters.find({**p_query, 'id': {'$in': list(present_map.keys())}}, {**fields, 'id': 1}).to_list(MAX_PAGE_SIZE)
        for p in promoters:
            att = present_map.get(p.get('id'))
            time_in = att.get('timeIn', '') if att else ''
            if not time_in and att and att.get('markedAt'):
                try:
                    dt = datetime.fromisoformat(att['markedAt'].replace('Z', '+00:00'))
                    time_in = (dt + IST_OFFSET).strftime('%H:%M')
                except (ValueError, TypeError):
                    pass
            p['timeIn'] = time_in
            p.pop('id', None)
        return promoters

    if list_type == 'absent':
        all_present_ids = set(present_map.keys()) | weekoff_ids
        promoters = await db.promoters.find(p_query, {**fields, 'id': 1}).to_list(MAX_PAGE_SIZE)
        return [p for p in promoters if p.get('id') not in all_present_ids]

    if list_type == 'weekoff':
        return await db.promoters.find({**p_query, 'id': {'$in': list(weekoff_ids)}}, fields).to_list(MAX_PAGE_SIZE)

    if list_type == 'pending':
        vers = await db.promoter_verifications.find({'date': today} | ({'storeId': {'$in': store_ids}} if store_ids else {}), {'_id': 0, 'promoterId': 1}).to_list(MAX_PAGE_SIZE)
        ver_ids = {v['promoterId'] for v in vers}
        unverified = set(present_map.keys()) - ver_ids
        return await db.promoters.find({**p_query, 'id': {'$in': list(unverified)}}, fields).to_list(MAX_PAGE_SIZE)

    return []


@router.get('/admin/promoter-detail-list')
async def admin_promoter_detail(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await _get_promoter_detail_list(list_type, brand=brand)


@router.get('/power/promoter-detail-list')
async def power_promoter_detail(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    sids = await get_store_ids_for_user(current_user)
    return await _get_promoter_detail_list(list_type, sids, brand)


@router.get('/head/promoter-detail-list')
async def head_promoter_detail(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    return await _get_promoter_detail_list(list_type, current_user.assignedStores, brand)


@router.get('/incharge/promoter-detail-list')
async def incharge_detail_list(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
    return await _get_promoter_detail_list(list_type, brand=brand)


# ─── Analytics engine ───

async def _attendance_analytics(
    date_from: str, date_to: str,
    store_ids: list = None, brand: str = None, store_id: str = None, promoter_id: str = None
) -> dict:
    p_query: dict = {'status': ACTIVE_STATUS}
    att_query: dict = build_date_filter(date_from, date_to)
    if store_ids:
        p_query['storeId'] = {'$in': store_ids}
        att_query['storeId'] = {'$in': store_ids}
    if store_id and store_id != 'all':
        p_query['storeId'] = store_id
        att_query['storeId'] = store_id
    if brand and brand != 'all':
        p_query['brand'] = brand
        att_query['brand'] = brand
    if promoter_id:
        att_query['promoterId'] = promoter_id

    total_promoters = await db.promoters.count_documents(p_query)

    trend_pipeline = [
        {'$match': att_query},
        {'$group': {'_id': '$date',
                    'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                    'weekOff': {'$sum': {'$cond': [{'$eq': ['$weekOff', True]}, 1, 0]}},
                    'total': {'$sum': 1}}},
        {'$sort': {'_id': 1}},
    ]
    brand_pipeline = [
        {'$match': att_query},
        {'$group': {'_id': '$brand',
                    'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                    'total': {'$sum': 1}}},
        {'$sort': {'_id': 1}},
    ]
    store_pipeline = [
        {'$match': att_query},
        {'$group': {'_id': '$storeId', 'storeName': {'$first': '$storeName'},
                    'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                    'total': {'$sum': 1}}},
        {'$sort': {'storeName': 1}},
    ]

    # Fire all independent queries in parallel
    all_brands, all_stores, trend_data, brand_data, store_data = await asyncio.gather(
        db.promoters.distinct('brand', p_query),
        db.promoters.distinct('storeId', p_query),
        db.promoter_attendance.aggregate(trend_pipeline).to_list(366),
        db.promoter_attendance.aggregate(brand_pipeline).to_list(100),
        db.promoter_attendance.aggregate(store_pipeline).to_list(500),
    )

    num_days = len(trend_data) or 1
    total_present = sum(d['present'] for d in trend_data)
    total_records = sum(d['total'] for d in trend_data)
    expected_total = total_promoters * num_days
    avg_attendance_pct = round(total_present / expected_total * 100) if expected_total else 0

    brand_promoter_counts = {}
    async for doc in db.promoters.aggregate([{'$match': p_query}, {'$group': {'_id': '$brand', 'count': {'$sum': 1}}}]):
        brand_promoter_counts[doc['_id']] = doc['count']

    store_promoter_counts = {}
    async for doc in db.promoters.aggregate([{'$match': p_query}, {'$group': {'_id': '$storeId', 'count': {'$sum': 1}}}]):
        store_promoter_counts[doc['_id']] = doc['count']

    return {
        'dateFrom': date_from, 'dateTo': date_to,
        'totalPromoters': total_promoters, 'totalDays': num_days,
        'avgAttendancePct': avg_attendance_pct, 'totalPresent': total_present, 'totalRecords': total_records,
        'brands': sorted(all_brands),
        'stores': [{'storeId': s} for s in sorted(all_stores)],
        'trend': [{'date': d['_id'], 'present': d['present'], 'weekOff': d['weekOff'],
                   'absent': max(total_promoters - d['present'] - d['weekOff'], 0),
                   'total': total_promoters, 'pct': round(d['present'] / total_promoters * 100) if total_promoters else 0}
                  for d in trend_data],
        'brandStats': [{'brand': b['_id'] or 'Unknown', 'present': b['present'],
                        'total': brand_promoter_counts.get(b['_id'], 0) * num_days,
                        'pct': round(b['present'] / (brand_promoter_counts.get(b['_id'], 1) * num_days) * 100) if brand_promoter_counts.get(b['_id']) else 0}
                       for b in brand_data],
        'storeStats': [{'storeId': s['_id'], 'storeName': s['storeName'] or s['_id'],
                        'present': s['present'],
                        'total': store_promoter_counts.get(s['_id'], 0) * num_days,
                        'pct': round(s['present'] / (store_promoter_counts.get(s['_id'], 1) * num_days) * 100) if store_promoter_counts.get(s['_id']) else 0}
                       for s in store_data],
    }


async def _attendance_daily_log(
    date_from: str, date_to: str, page: int = 1, page_size: int = 50,
    store_ids: list = None, brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None
) -> dict:
    att_query: dict = build_date_filter(date_from, date_to)
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    if store_id and store_id != 'all':
        att_query['storeId'] = store_id
    if brand and brand != 'all':
        att_query['brand'] = brand
    if promoter_id:
        att_query['promoterId'] = promoter_id
    if status == 'present':
        att_query['present'] = True
        att_query['weekOff'] = {'$ne': True}
    elif status == 'absent':
        att_query['present'] = False
        att_query['weekOff'] = {'$ne': True}
    elif status == 'weekoff':
        att_query['weekOff'] = True

    total = await db.promoter_attendance.count_documents(att_query)
    skip = (page - 1) * page_size
    records = await db.promoter_attendance.find(att_query, {'_id': 0}).sort([('date', -1), ('promoterName', 1)]).skip(skip).limit(page_size).to_list(page_size)

    for r in records:
        d = r.get('date', '')
        r['date'] = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        if not r.get('timeIn') and r.get('markedAt'):
            try:
                dt = datetime.fromisoformat(r['markedAt'].replace('Z', '+00:00'))
                r['timeIn'] = (dt + IST_OFFSET).strftime('%H:%M')
            except (ValueError, TypeError):
                pass

    return {'records': records, 'total': total, 'page': page, 'pageSize': page_size,
            'totalPages': (total + page_size - 1) // page_size}


async def _promoter_drilldown(promoter_id: str, date_from: str, date_to: str) -> dict:
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0, 'id': 1, 'name': 1, 'brand': 1, 'storeName': 1, 'storeId': 1, 'category': 1})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    att_query = build_date_filter(date_from, date_to)
    att_query['promoterId'] = promoter_id
    records = await db.promoter_attendance.find(att_query, {'_id': 0}).sort('date', 1).to_list(366)

    present_days = sum(1 for r in records if r.get('present') and not r.get('weekOff'))
    weekoff_days = sum(1 for r in records if r.get('weekOff'))

    from datetime import date as date_type
    start = datetime.strptime(date_from, '%Y-%m-%d').date()
    end = datetime.strptime(date_to, '%Y-%m-%d').date()
    total_days = (end - start).days + 1
    absent_days = total_days - present_days - weekoff_days

    date_map = {}
    for r in records:
        d = r.get('date', '')
        ds = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        time_in = r.get('timeIn', '')
        if not time_in and r.get('markedAt'):
            try:
                dt = datetime.fromisoformat(r['markedAt'].replace('Z', '+00:00'))
                time_in = (dt + IST_OFFSET).strftime('%H:%M')
            except (ValueError, TypeError):
                pass
        if r.get('weekOff'):
            date_map[ds] = {'status': 'weekoff', 'timeIn': ''}
        elif r.get('present'):
            date_map[ds] = {'status': 'present', 'timeIn': time_in}
        else:
            date_map[ds] = {'status': 'absent', 'timeIn': ''}

    calendar = []
    current = start
    while current <= end:
        ds = current.strftime('%Y-%m-%d')
        info = date_map.get(ds, {'status': 'absent', 'timeIn': ''})
        calendar.append({'date': ds, 'status': info['status'], 'timeIn': info['timeIn']})
        current += timedelta(days=1)

    last_att = None
    for r in reversed(records):
        if r.get('present'):
            d = r.get('date', '')
            last_att = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
            break

    return {
        'promoter': promoter, 'calendar': calendar,
        'presentDays': present_days, 'absentDays': absent_days, 'weekOffDays': weekoff_days,
        'attendancePct': round(present_days / (present_days + absent_days) * 100) if (present_days + absent_days) else 0,
        'lastAttendance': last_att,
    }


async def _store_attendance_view(store_id: str, date_from: str, date_to: str, allowed_store_ids: list = None) -> dict:
    if allowed_store_ids and store_id not in allowed_store_ids:
        raise HTTPException(status_code=403, detail='Access denied to this store')

    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0, 'storeId': 1, 'name': 1})
    if not store:
        raise HTTPException(status_code=404, detail='Store not found')

    promoters = await db.promoters.find(
        {'storeId': store_id, 'status': ACTIVE_STATUS}, {'_id': 0, 'id': 1, 'name': 1, 'brand': 1, 'category': 1}
    ).to_list(MAX_PAGE_SIZE)

    att_query = build_date_filter(date_from, date_to)
    att_query['storeId'] = store_id
    attendance = await db.promoter_attendance.find(att_query, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    dates = sorted({(r.get('date').strftime('%Y-%m-%d') if hasattr(r.get('date'), 'strftime') else str(r.get('date', ''))[:10]) for r in attendance})

    daily_map = {}
    for r in attendance:
        d = r.get('date', '')
        ds = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        pid = r.get('promoterId', '')
        status = 'weekoff' if r.get('weekOff') else ('present' if r.get('present') else 'absent')
        daily_map.setdefault(pid, {})[ds] = status

    daily_summary = []
    for d in dates:
        present = sum(1 for pid, days in daily_map.items() if days.get(d) == 'present')
        daily_summary.append({'date': d, 'present': present, 'total': len(promoters)})

    promoter_rows = []
    for p in promoters:
        daily = daily_map.get(p['id'], {})
        present_count = sum(1 for s in daily.values() if s == 'present')
        total_days = len(dates) or 1
        promoter_rows.append({
            'promoterId': p['id'], 'name': p['name'], 'brand': p.get('brand', ''),
            'pct': round(present_count / total_days * 100), 'daily': daily,
        })

    return {
        'store': store, 'totalPromoters': len(promoters),
        'dates': dates, 'dailySummary': daily_summary, 'promoters': promoter_rows,
    }


async def _export_attendance_excel(
    date_from: str, date_to: str, store_ids: list = None, brand: str = None, store_id: str = None,
) -> StreamingResponse:
    att_query = build_date_filter(date_from, date_to)
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    if store_id and store_id != 'all':
        att_query['storeId'] = store_id
    if brand and brand != 'all':
        att_query['brand'] = brand

    records = await db.promoter_attendance.find(att_query, {'_id': 0}).sort([('date', -1), ('promoterName', 1)]).to_list(MAX_PAGE_SIZE)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Attendance'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = ['Date', 'Promoter', 'Brand', 'Store', 'Category', 'Status', 'Time In', 'Marked By']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont

    for r in records:
        d = r.get('date', '')
        date_str = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        status = 'Week Off' if r.get('weekOff') else ('Present' if r.get('present') else 'Absent')
        ws.append([date_str, r.get('promoterName', ''), r.get('brand', ''), r.get('storeName', ''),
                   r.get('category', ''), status, r.get('timeIn', ''), r.get('markedBy', '')])

    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename=attendance_{date_from}_{date_to}.xlsx'})


async def _search_promoters(q: str, store_ids: list = None) -> list:
    query: dict = {'status': ACTIVE_STATUS}
    if store_ids:
        query['storeId'] = {'$in': store_ids}
    if q:
        query['name'] = {'$regex': q, '$options': 'i'}
    return await db.promoters.find(query, {'_id': 0, 'id': 1, 'name': 1, 'brand': 1, 'storeName': 1}).sort('name', 1).limit(50).to_list(50)


# ─── Unified analytics endpoints (admin/power/head) ───

@router.get('/admin/attendance-summary-history')
async def admin_attendance_summary_history(limit: int = 30, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await db.attendance_summaries.find({}, {'_id': 0}).sort('date', -1).limit(limit).to_list(limit)


@router.get('/admin/attendance-analytics')
async def admin_attendance_analytics(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, promoter_id: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_analytics(df, dt, brand=brand, store_id=store_id, promoter_id=promoter_id)


@router.get('/admin/attendance-daily-log')
async def admin_attendance_daily_log(date_from: str = None, date_to: str = None, page: int = 1, page_size: int = 50, brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_daily_log(df, dt, page, page_size, brand=brand, store_id=store_id, promoter_id=promoter_id, status=status)


@router.get('/admin/attendance-promoter/{promoter_id}')
async def admin_attendance_promoter(promoter_id: str, date_from: str = None, date_to: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _promoter_drilldown(promoter_id, df, dt)


@router.get('/admin/attendance-store/{store_id}')
async def admin_attendance_store(store_id: str, date_from: str = None, date_to: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _store_attendance_view(store_id, df, dt)


@router.get('/admin/attendance-export-excel')
async def admin_attendance_export(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _export_attendance_excel(df, dt, brand=brand, store_id=store_id)


@router.get('/power/attendance-analytics')
async def power_attendance_analytics(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, promoter_id: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    sids = await get_store_ids_for_user(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_analytics(df, dt, sids, brand=brand, store_id=store_id, promoter_id=promoter_id)


@router.get('/power/attendance-daily-log')
async def power_attendance_daily_log(date_from: str = None, date_to: str = None, page: int = 1, page_size: int = 50, brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    sids = await get_store_ids_for_user(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_daily_log(df, dt, page, page_size, sids, brand=brand, store_id=store_id, promoter_id=promoter_id, status=status)


@router.get('/power/attendance-promoter/{promoter_id}')
async def power_attendance_promoter(promoter_id: str, date_from: str = None, date_to: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    df, dt = _get_default_dates(date_from, date_to)
    return await _promoter_drilldown(promoter_id, df, dt)


@router.get('/power/attendance-store/{store_id}')
async def power_attendance_store(store_id: str, date_from: str = None, date_to: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    df, dt = _get_default_dates(date_from, date_to)
    sids = await get_store_ids_for_user(current_user)
    return await _store_attendance_view(store_id, df, dt, sids)


@router.get('/power/attendance-export-excel')
async def power_attendance_export(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    sids = await get_store_ids_for_user(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _export_attendance_excel(df, dt, sids, brand=brand, store_id=store_id)


@router.get('/head/attendance-analytics')
async def head_attendance_analytics(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, promoter_id: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_analytics(df, dt, current_user.assignedStores or [], brand=brand, store_id=store_id, promoter_id=promoter_id)


@router.get('/head/attendance-daily-log')
async def head_attendance_daily_log(date_from: str = None, date_to: str = None, page: int = 1, page_size: int = 50, brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_daily_log(df, dt, page, page_size, current_user.assignedStores or [], brand=brand, store_id=store_id, promoter_id=promoter_id, status=status)


@router.get('/head/attendance-promoter/{promoter_id}')
async def head_attendance_promoter(promoter_id: str, date_from: str = None, date_to: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _promoter_drilldown(promoter_id, df, dt)


@router.get('/head/attendance-store/{store_id}')
async def head_attendance_store(store_id: str, date_from: str = None, date_to: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _store_attendance_view(store_id, df, dt, current_user.assignedStores or [])


@router.get('/head/attendance-export-excel')
async def head_attendance_export(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _export_attendance_excel(df, dt, current_user.assignedStores or [], brand=brand, store_id=store_id)


# ─── Promoter search ───

@router.get('/admin/promoter-search')
async def admin_promoter_search(q: str = '', current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await _search_promoters(q)


@router.get('/power/promoter-search')
async def power_promoter_search(q: str = '', current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    sids = await get_store_ids_for_user(current_user)
    return await _search_promoters(q, sids)


@router.get('/head/promoter-search')
async def head_promoter_search(q: str = '', current_user: User = Depends(get_current_user)):
    require_head(current_user)
    return await _search_promoters(q, current_user.assignedStores or [])


# ─── Audit log (shared) ───

async def _get_audit_log(date_from, date_to, action, store_ids=None):
    ist = datetime.now(timezone.utc) + IST_OFFSET
    query = {}
    if date_from or date_to:
        tq = {}
        if date_from:
            tq['$gte'] = date_from + 'T00:00:00'
        if date_to:
            tq['$lte'] = date_to + 'T23:59:59'
        query['timestamp'] = tq
    else:
        query['timestamp'] = {'$gte': (ist - timedelta(days=30)).isoformat()}
    if action and action != 'all':
        query['action'] = action
    if store_ids is not None:
        query['storeId'] = {'$in': store_ids}

    logs = await db.promoter_audit_log.find(query, {'_id': 0}).sort('timestamp', -1).to_list(1000)
    added = len([e for e in logs if e.get('action') == 'added'])
    deleted = len([e for e in logs if e.get('action') == 'deleted'])
    reset = len([e for e in logs if e.get('action') == 'master_reset'])
    return {'logs': logs, 'stats': {'total': len(logs), 'added': added, 'deleted': deleted, 'masterReset': reset}}


@router.get('/admin/promoter-audit-log')
async def admin_promoter_audit_log(date_from: str = None, date_to: str = None, action: str = None, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await _get_audit_log(date_from, date_to, action)


@router.get('/power/promoter-audit-log')
async def power_promoter_audit_log(date_from: str = None, date_to: str = None, action: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    sids = await get_store_ids_for_user(current_user)
    return await _get_audit_log(date_from, date_to, action, sids)


@router.get('/head/promoter-audit-log')
async def head_promoter_audit_log(date_from: str = None, date_to: str = None, action: str = None, current_user: User = Depends(get_current_user)):
    require_head(current_user)
    return await _get_audit_log(date_from, date_to, action, current_user.assignedStores)


@router.get('/incharge/promoter-audit-log')
async def incharge_audit_log(date_from: str = None, date_to: str = None, action: str = None, current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
    return await _get_audit_log(date_from, date_to, action)
