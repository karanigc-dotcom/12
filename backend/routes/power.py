"""Power User routes - read-only admin views filtered by assigned retail heads."""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from typing import List, Optional
from datetime import datetime, timezone, timedelta
import io
import logging
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from core.security import User, get_current_user
from core.database import db
from core.config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/power", tags=["Power User"])


def require_power_user(current_user: User):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')


async def get_visible_store_ids(current_user: User) -> List[str]:
    """Get all store IDs visible to a power user based on their assigned retail heads."""
    head_ids = current_user.assignedRetailHeads or []
    if not head_ids:
        return []
    stores = await db.stores.find(
        {'retailHeadId': {'$in': head_ids}},
        {'_id': 0, 'storeId': 1}
    ).to_list(MAX_PAGE_SIZE)
    return [s['storeId'] for s in stores]


async def get_visible_stores(current_user: User) -> list:
    """Get full store docs visible to a power user."""
    head_ids = current_user.assignedRetailHeads or []
    if not head_ids:
        return []
    return await db.stores.find(
        {'retailHeadId': {'$in': head_ids}},
        {'_id': 0}
    ).to_list(MAX_PAGE_SIZE)


# ==================== ANALYTICS ====================

@router.get('/analytics')
async def power_analytics(current_user: User = Depends(get_current_user)):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)

    total_stores = len(store_ids)
    total_submissions = await db.submissions.count_documents({'storeId': {'$in': store_ids}})

    # Count managers in these stores
    total_users = await db.users.count_documents({'storeId': {'$in': store_ids}})
    total_tasks = await db.task_templates.count_documents({})

    return {
        'totalUsers': total_users,
        'totalStores': total_stores,
        'totalTasks': total_tasks,
        'totalSubmissions': total_submissions,
    }


@router.get('/retail-heads')
async def power_get_retail_heads(current_user: User = Depends(get_current_user)):
    """Return the retail heads assigned to this power user."""
    require_power_user(current_user)
    head_ids = current_user.assignedRetailHeads or []
    heads = await db.users.find(
        {'id': {'$in': head_ids}},
        {'_id': 0, 'password': 0}
    ).to_list(len(head_ids) or 1)
    return heads


@router.get('/users')
async def power_get_users(current_user: User = Depends(get_current_user)):
    """Return assigned retail heads (compatible with admin/users filter)."""
    require_power_user(current_user)
    head_ids = current_user.assignedRetailHeads or []
    heads = await db.users.find({'id': {'$in': head_ids}}, {'_id': 0, 'password': 0}).to_list(len(head_ids) or 1)
    return heads


@router.get('/stores')
async def power_get_stores(current_user: User = Depends(get_current_user)):
    """Return stores visible to this power user."""
    require_power_user(current_user)
    stores = await get_visible_stores(current_user)
    return stores


# ==================== YESTERDAY / DATE SUMMARY ====================

@router.get('/yesterday-summary')
async def power_yesterday_summary(
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    current_user: User = Depends(get_current_user),
):
    require_power_user(current_user)

    is_range = bool(start_date and end_date)
    if is_range:
        query_start, query_end = start_date, end_date
    else:
        target_date = date or (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%d')
        query_start = query_end = target_date

    start_dt = datetime.strptime(query_start, '%Y-%m-%d')
    end_dt = datetime.strptime(query_end, '%Y-%m-%d')
    total_days = (end_dt - start_dt).days + 1
    date_list = [(start_dt + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(total_days)]

    stores = await get_visible_stores(current_user)
    store_ids = [s['storeId'] for s in stores]
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    date_query = {'date': query_start, 'storeId': {'$in': store_ids}} if not is_range else {
        'date': {'$gte': query_start, '$lte': query_end}, 'storeId': {'$in': store_ids}
    }
    submissions = await db.submissions.find(date_query, {'_id': 0}).to_list(10000)
    mobile_audits = await db.mobile_audit_tasks.find(
        {k: v for k, v in date_query.items()},
        {'_id': 0}
    ).to_list(2000)

    def _check_on_time(sub, task):
        if not (task.get('hasDeadline') and task.get('deadlineTime')):
            return True
        try:
            st = sub.get('submittedAt', '')
            if isinstance(st, str):
                sdt = datetime.fromisoformat(st.replace('Z', '+00:00')) if 'T' in st else datetime.strptime(st, '%Y-%m-%d %H:%M:%S')
            else:
                sdt = st
            dh, dm = map(int, task['deadlineTime'].split(':'))
            return (sdt.hour < dh) or (sdt.hour == dh and sdt.minute <= dm)
        except Exception:
            return True

    def _is_green(sub, task):
        if not sub:
            return False
        approved = sub.get('status') == 'approved'
        return (approved and _check_on_time(sub, task)) if task.get('hasDeadline') else approved

    def _audit_vc(audit):
        if not audit:
            return 0
        return sum(1 for img in audit.get('submittedImages', [])
                   if img.get('verification', {}).get('status') == 'verified' or img.get('verification', {}).get('manuallyApproved'))

    # Single-date
    if not is_range:
        summaries = []
        for store in stores:
            sid = store['storeId']
            ssubs = [s for s in submissions if s.get('storeId') == sid]
            sa = next((a for a in mobile_audits if a.get('storeId') == sid), None)
            ts = []
            for task in tasks:
                sub = next((s for s in ssubs if s.get('taskTemplateId') == task.get('id')), None)
                ts.append({
                    'taskId': task.get('id'), 'taskTitle': task.get('title', ''),
                    'hasDeadline': task.get('hasDeadline', False),
                    'submitted': sub is not None,
                    'approved': sub.get('status') == 'approved' if sub else False,
                    'onTime': _check_on_time(sub, task) if sub else False,
                    'isGreen': _is_green(sub, task),
                    'submittedAt': sub.get('submittedAt', '') if sub else '',
                    'status': sub.get('status', '') if sub else '',
                })
            vc = _audit_vc(sa)
            summaries.append({
                'storeId': sid, 'storeName': store.get('name', 'Unknown'),
                'retailHeadId': store.get('retailHeadId', ''),
                'retailHeadName': store.get('retailHeadName', 'Unknown'),
                'tasks': ts,
                'mobileAudit': {'hasAudit': sa is not None, 'totalRequired': 3, 'verified': vc,
                                'totalSubmitted': len(sa.get('submittedImages', [])) if sa else 0, 'isGreen': vc >= 3},
            })
        tg = sum(sum(1 for t in s['tasks'] if t['isGreen']) for s in summaries)
        tp = len(stores) * len(tasks)
        ag = sum(1 for s in summaries if s['mobileAudit']['isGreen'])
        return {
            'date': query_start, 'dateRange': False,
            'tasks': [{'id': t['id'], 'title': t['title'], 'hasDeadline': t.get('hasDeadline', False)} for t in tasks],
            'stores': summaries,
            'stats': {'totalStores': len(stores), 'totalTasks': len(tasks), 'completedTasks': tg,
                      'totalPossible': tp, 'completionRate': round((tg / tp * 100) if tp else 0, 1),
                      'mobileAuditCompleted': ag, 'mobileAuditRate': round((ag / len(stores) * 100) if stores else 0, 1)},
        }

    # Range
    summaries = []
    for store in stores:
        sid = store['storeId']
        ssubs = [s for s in submissions if s.get('storeId') == sid]
        saudits = [a for a in mobile_audits if a.get('storeId') == sid]
        ts = []
        for task in tasks:
            gd = sd = 0
            for d in date_list:
                sub = next((s for s in ssubs if s.get('taskTemplateId') == task.get('id') and s.get('date') == d), None)
                if sub:
                    sd += 1
                if _is_green(sub, task):
                    gd += 1
            ts.append({'taskId': task.get('id'), 'taskTitle': task.get('title', ''),
                       'hasDeadline': task.get('hasDeadline', False),
                       'greenDays': gd, 'submittedDays': sd, 'totalDays': total_days,
                       'isGreen': gd == total_days and total_days > 0})
        agd = ahd = 0
        for d in date_list:
            da = next((a for a in saudits if a.get('date') == d), None)
            if da:
                ahd += 1
                if _audit_vc(da) >= 3:
                    agd += 1
        summaries.append({
            'storeId': sid, 'storeName': store.get('name', 'Unknown'),
            'retailHeadId': store.get('retailHeadId', ''),
            'retailHeadName': store.get('retailHeadName', 'Unknown'),
            'tasks': ts,
            'mobileAudit': {'greenDays': agd, 'totalDays': total_days, 'auditDays': ahd,
                            'isGreen': agd == total_days and total_days > 0},
        })
    tg = sum(sum(t['greenDays'] for t in s['tasks']) for s in summaries)
    tp = len(stores) * len(tasks) * total_days
    ag = sum(s['mobileAudit']['greenDays'] for s in summaries)
    ap = len(stores) * total_days
    return {
        'startDate': query_start, 'endDate': query_end, 'totalDays': total_days, 'dateRange': True,
        'tasks': [{'id': t['id'], 'title': t['title'], 'hasDeadline': t.get('hasDeadline', False)} for t in tasks],
        'stores': summaries,
        'stats': {'totalStores': len(stores), 'totalTasks': len(tasks), 'totalDays': total_days,
                  'completedTasks': tg, 'totalPossible': tp,
                  'completionRate': round((tg / tp * 100) if tp else 0, 1),
                  'mobileAuditCompleted': ag, 'mobileAuditTotal': ap,
                  'mobileAuditRate': round((ag / ap * 100) if ap else 0, 1)},
    }


# ==================== DETAILED ANALYTICS ====================

@router.get('/detailed-analytics')
async def power_detailed_analytics(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)
    stores = await get_visible_stores(current_user)
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    weekly_start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime('%Y-%m-%d')

    submissions = await db.submissions.find(
        {'storeId': {'$in': store_ids}, 'date': {'$gte': start_date, '$lte': end_date}},
        {'_id': 0, 'date': 1, 'storeId': 1, 'status': 1, 'taskTemplateId': 1, 'rating': 1}
    ).to_list(5000)

    monthly_audits = await db.mobile_audit_tasks.find(
        {'storeId': {'$in': store_ids}, 'date': {'$gte': start_date, '$lte': end_date}},
        {'_id': 0, 'date': 1, 'storeId': 1, 'status': 1, 'submittedImages.verificationStatus': 1}
    ).to_list(5000)
    weekly_audits = [t for t in monthly_audits if t.get('date', '') >= weekly_start]

    def calc_audit(at):
        tot = ver = nr = fa = 0
        for t in at:
            for img in t.get('submittedImages', []):
                tot += 1
                s = img.get('verificationStatus', '').lower()
                if s == 'verified':
                    ver += 1
                elif s == 'needs_review':
                    nr += 1
                elif s == 'failed':
                    fa += 1
        return {'totalAudits': tot, 'verifiedAudits': ver, 'needsReviewAudits': nr, 'failedAudits': fa,
                'correctPercentage': round((ver / tot * 100) if tot else 0, 1)}

    store_summary = {}
    for store in stores:
        ss = [s for s in submissions if s.get('storeId') == store['storeId']]
        comp = len(ss)
        te = len(tasks) * (len(set(s['date'] for s in ss)) if ss else 1)
        store_summary[store['storeId']] = {
            'storeName': store['name'], 'retailHeadName': store.get('retailHeadName', ''),
            'completedTasks': comp, 'totalTasks': te,
            'completionRate': round((comp / te * 100) if te else 0, 2),
            'approvedTasks': len([s for s in ss if s.get('status') == 'approved']),
            'rejectedTasks': len([s for s in ss if s.get('status') == 'rejected']),
            'pendingTasks': len([s for s in ss if s.get('status') == 'pending']),
        }

    daily_chart = []
    for i in range(7):
        d = (datetime.now(timezone.utc) - timedelta(days=6 - i)).strftime('%Y-%m-%d')
        ds = [s for s in submissions if s['date'] == d]
        daily_chart.append({'date': d, 'completed': len([s for s in ds if s.get('status') in ['approved', 'rejected']]),
                            'pending': len([s for s in ds if s.get('status') == 'pending'])})

    monthly_chart = []
    for i in range(30):
        d = (datetime.now(timezone.utc) - timedelta(days=29 - i)).strftime('%Y-%m-%d')
        ds = [s for s in submissions if s['date'] == d]
        monthly_chart.append({'date': d, 'completed': len([s for s in ds if s.get('status') in ['approved', 'rejected']]),
                              'pending': len([s for s in ds if s.get('status') == 'pending']), 'total': len(ds)})

    return {
        'storeSummary': store_summary, 'chartData': daily_chart, 'monthlyChartData': monthly_chart,
        'totalSubmissions': len(submissions),
        'approvedSubmissions': len([s for s in submissions if s.get('status') == 'approved']),
        'rejectedSubmissions': len([s for s in submissions if s.get('status') == 'rejected']),
        'pendingSubmissions': len([s for s in submissions if s.get('status') == 'pending']),
        'mobileAuditAnalytics': {'weekly': calc_audit(weekly_audits), 'monthly': calc_audit(monthly_audits)},
    }


# ==================== SUBMISSIONS ====================

@router.get('/all-submissions')
async def power_all_submissions(
    page: int = 1, page_size: int = DEFAULT_PAGE_SIZE,
    date_from: str = None, date_to: str = None,
    status: str = None, store_id: str = None,
    retail_head_id: str = None,
    current_user: User = Depends(get_current_user),
):
    require_power_user(current_user)
    visible_ids = await get_visible_store_ids(current_user)
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size

    query = {'storeId': {'$in': visible_ids}}
    if date_from or date_to:
        dq = {}
        if date_from:
            dq['$gte'] = date_from
        if date_to:
            dq['$lte'] = date_to
        query['date'] = dq
    else:
        query['date'] = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    if status and status != 'all':
        query['status'] = status

    if retail_head_id and retail_head_id != 'all':
        head_stores = await db.stores.find(
            {'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}
        ).to_list(MAX_PAGE_SIZE)
        head_sids = [s['storeId'] for s in head_stores if s['storeId'] in visible_ids]
        if store_id and store_id != 'all':
            query['storeId'] = store_id if store_id in head_sids else '__none__'
        else:
            query['storeId'] = {'$in': head_sids} if head_sids else '__none__'
    elif store_id and store_id != 'all' and store_id in visible_ids:
        query['storeId'] = store_id

    subs = await db.submissions.find(query, {'_id': 0}).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)
    total = await db.submissions.count_documents(query)
    return {'submissions': subs, 'total': total, 'page': page, 'pageSize': page_size}


@router.get('/export-report')
async def power_export_report(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)

    end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d') if period != 'daily' else end_date

    subs = await db.submissions.find(
        {'storeId': {'$in': store_ids}, 'date': {'$gte': start_date, '$lte': end_date}}, {'_id': 0}
    ).sort('date', -1).to_list(5000)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Report'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['Date', 'Store ID', 'Store', 'Manager', 'Task', 'Status', 'Rating', 'Submitted At', 'Comments'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
        c.alignment = Alignment(horizontal='center')
    for ri, s in enumerate(subs, 2):
        ws.cell(row=ri, column=1, value=s.get('date', ''))
        ws.cell(row=ri, column=2, value=s.get('storeId', ''))
        ws.cell(row=ri, column=3, value=s.get('storeName', ''))
        ws.cell(row=ri, column=4, value=s.get('storeManagerName', ''))
        ws.cell(row=ri, column=5, value=s.get('taskTitle', ''))
        ws.cell(row=ri, column=6, value=s.get('status', '').upper())
        ws.cell(row=ri, column=7, value=s.get('rating', 'N/A'))
        ws.cell(row=ri, column=8, value=s.get('submittedAt', ''))
        ws.cell(row=ri, column=9, value=s.get('comments', ''))

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename=PowerUser_Report_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'})


# ==================== FAILED AUDITS ====================

@router.get('/failed-audits')
async def power_failed_audits(current_user: User = Depends(get_current_user)):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)

    audits = await db.failed_audit_resolutions.find(
        {'storeId': {'$in': store_ids}, 'status': {'$in': ['pending', 'resolution_submitted']}},
        {'_id': 0}
    ).sort('createdAt', -1).to_list(500)

    sid_set = list(set(a.get('storeId') for a in audits if a.get('storeId')))
    stores_list = await db.stores.find({'storeId': {'$in': sid_set}}, {'_id': 0}).to_list(len(sid_set) or 1)
    sm = {s['storeId']: s for s in stores_list}

    enriched = []
    for a in audits:
        st = sm.get(a.get('storeId'), {})
        enriched.append({**a, 'storeName': st.get('name', a.get('storeName', 'Unknown')),
                         'storeCode': a.get('storeId', ''),
                         'retailHeadName': st.get('retailHeadName', a.get('retailHeadEmail', 'Unknown'))})

    return {
        'failedAudits': enriched,
        'stats': {
            'totalUnresolved': len(audits),
            'pending': len([a for a in audits if a.get('status') == 'pending']),
            'awaitingReview': len([a for a in audits if a.get('status') == 'resolution_submitted']),
            'uniqueStores': len(set(a.get('storeId') for a in audits)),
        },
    }


@router.post('/failed-audits/review')
async def power_review_failed_audit(
    resolution_id: str, action: str, note: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)

    res = await db.failed_audit_resolutions.find_one({'id': resolution_id}, {'_id': 0})
    if not res:
        raise HTTPException(status_code=404, detail='Resolution not found')
    if res.get('storeId') not in store_ids:
        raise HTTPException(status_code=403, detail='Not authorized')
    if action not in ('approve', 'reject', 'request_resubmit'):
        raise HTTPException(status_code=400, detail='Invalid action')

    ud = {'reviewedBy': current_user.id, 'reviewedByEmail': current_user.email,
          'reviewedAt': datetime.now(timezone.utc).isoformat(), 'reviewNote': note,
          'updatedAt': datetime.now(timezone.utc).isoformat()}

    if action == 'approve':
        ud['status'] = 'approved'
        ud['approvalType'] = 'power_user_verification'
        await db.mobile_audit_tasks.update_one(
            {'storeId': res.get('storeId'), 'date': res.get('auditDate'),
             'submittedImages.mobileId': res.get('mobileId')},
            {'$set': {'submittedImages.$.verification.status': 'verified',
                      'submittedImages.$.verification.manuallyApproved': True,
                      'submittedImages.$.verification.approvedBy': current_user.id,
                      'submittedImages.$.verification.approvedAt': datetime.now(timezone.utc).isoformat(),
                      'submittedImages.$.verification.approvalType': 'power_user_verification'}})
    elif action == 'reject':
        ud['status'] = 'rejected'
    else:
        ud['status'] = 'pending'
        ud['resolutionImageUrl'] = None
        ud['resolutionSubmittedAt'] = None

    await db.failed_audit_resolutions.update_one({'id': resolution_id}, {'$set': ud})
    return {'success': True, 'message': f'Resolution {action}d successfully'}


# ==================== MOBILE AUDIT (read-only, no upload) ====================

@router.get('/mobile-inventory-stats')
async def power_mobile_inventory_stats(current_user: User = Depends(get_current_user)):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    total_inv = await db.mobile_inventory.count_documents({'uploadDate': today, 'storeId': {'$in': store_ids}})
    audits = await db.mobile_audit_tasks.find(
        {'date': today, 'storeId': {'$in': store_ids}}, {'_id': 0}
    ).to_list(500)

    return {
        'date': today, 'totalInventoryItems': total_inv, 'totalStores': len(store_ids),
        'auditStats': {
            'completed': len([t for t in audits if t.get('status') == 'completed']),
            'partial': len([t for t in audits if t.get('status') == 'partial']),
            'pending': len([t for t in audits if t.get('status') == 'pending']),
            'total': len(audits),
        },
    }


@router.get('/mobile-audit-results')
async def power_mobile_audit_results(date: str = None, current_user: User = Depends(get_current_user)):
    require_power_user(current_user)
    store_ids = await get_visible_store_ids(current_user)
    query = {'storeId': {'$in': store_ids}, 'date': date or datetime.now(timezone.utc).strftime('%Y-%m-%d')}
    audits = await db.mobile_audit_tasks.find(query, {'_id': 0}).to_list(500)

    sid_list = list(set(t['storeId'] for t in audits if t.get('storeId')))
    stores_list = await db.stores.find({'storeId': {'$in': sid_list}}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(len(sid_list) or 1)
    sm = {s['storeId']: s for s in stores_list}
    for t in audits:
        t['storeName'] = sm.get(t.get('storeId'), {}).get('name', 'Unknown')
    return audits


IST_OFFSET = timedelta(hours=5, minutes=30)


@router.get('/daily-tracker')
async def power_daily_tracker(date: str = None, current_user: User = Depends(get_current_user)):
    """Retail-head-wise daily task tracker for power user (scoped to assigned heads)."""
    require_power_user(current_user)

    ist = datetime.now(timezone.utc) + IST_OFFSET
    query_date = date or ist.strftime('%Y-%m-%d')

    # Scope to assigned retail heads
    head_ids = current_user.assignedRetailHeads or []
    if not head_ids:
        return {'date': query_date, 'expectedTasks': 0, 'heads': []}

    stores = await db.stores.find(
        {'retailHeadId': {'$in': head_ids}},
        {'_id': 0, 'storeId': 1, 'name': 1, 'retailHeadId': 1, 'retailHeadName': 1}
    ).to_list(500)
    head_store_map: dict[str, list] = {}
    for s in stores:
        hid = s.get('retailHeadId', '')
        head_store_map.setdefault(hid, []).append(s)

    head_users = await db.users.find({'id': {'$in': head_ids}}, {'_id': 0, 'id': 1, 'email': 1}).to_list(200)
    head_email_map = {h['id']: h['email'] for h in head_users}

    all_store_ids = [s['storeId'] for s in stores]
    managers = await db.users.find(
        {'role': {'$in': ['manager', 'manager_mobile', 'manager_accounts']}, 'storeId': {'$in': all_store_ids}},
        {'_id': 0, 'id': 1, 'email': 1, 'role': 1, 'storeId': 1}
    ).to_list(2000)
    store_manager_map: dict[str, list] = {}
    for m in managers:
        store_manager_map.setdefault(m.get('storeId', ''), []).append(m)

    task_templates = await db.task_templates.find(
        {'$or': [{'isActive': True}, {'isActive': {'$exists': False}}]},
        {'_id': 0, 'id': 1}
    ).to_list(100)
    expected_tasks = len(task_templates)

    submissions = await db.submissions.find(
        {'date': query_date, 'storeId': {'$in': all_store_ids}},
        {'_id': 0, 'storeId': 1, 'userId': 1, 'taskId': 1}
    ).to_list(10000)
    store_user_tasks: dict[str, set] = {}
    for sub in submissions:
        key = f"{sub.get('storeId')}|{sub.get('userId')}"
        store_user_tasks.setdefault(key, set()).add(sub.get('taskId'))

    audits = await db.mobile_audit_tasks.find(
        {'date': query_date, 'storeId': {'$in': all_store_ids}},
        {'_id': 0, 'storeId': 1, 'status': 1}
    ).to_list(500)
    audit_status_map = {a['storeId']: a.get('status', '') for a in audits}

    confirmations = await db.attendance_confirmations.find(
        {'date': query_date, 'storeId': {'$in': all_store_ids}},
        {'_id': 0, 'storeId': 1}
    ).to_list(500)
    att_confirmed_stores = {c['storeId'] for c in confirmations}

    result = []
    for hid, head_stores in head_store_map.items():
        total_managers = 0
        submitted_managers = 0
        audit_done = 0
        att_done = 0
        pending_names: list[str] = []
        store_details = []

        for store in head_stores:
            sid = store['storeId']
            store_mgrs = store_manager_map.get(sid, [])
            total_managers += len(store_mgrs)

            store_submitted = []
            store_pending = []
            for mgr in store_mgrs:
                key = f"{sid}|{mgr['id']}"
                if len(store_user_tasks.get(key, set())) > 0:
                    store_submitted.append(mgr['email'])
                    submitted_managers += 1
                else:
                    store_pending.append(mgr['email'])
                    pending_names.append(mgr['email'])

            a_done = audit_status_map.get(sid, '') == 'completed'
            if a_done:
                audit_done += 1
            att_ok = sid in att_confirmed_stores
            if att_ok:
                att_done += 1

            store_details.append({
                'storeId': sid, 'storeName': store.get('name', sid),
                'managers': len(store_mgrs),
                'submittedCount': len(store_submitted), 'submittedNames': store_submitted,
                'pendingCount': len(store_pending), 'pendingNames': store_pending,
                'expectedTasks': expected_tasks,
                'auditComplete': a_done, 'attendanceConfirmed': att_ok,
            })

        result.append({
            'retailHeadId': hid, 'retailHeadEmail': head_email_map.get(hid, hid),
            'totalStores': len(head_stores), 'totalManagers': total_managers,
            'submittedManagers': submitted_managers,
            'pendingManagers': total_managers - submitted_managers,
            'pendingNames': pending_names,
            'auditDone': audit_done, 'attendanceDone': att_done,
            'stores': store_details,
        })

    result.sort(key=lambda x: x['pendingManagers'], reverse=True)
    return {'date': query_date, 'expectedTasks': expected_tasks, 'heads': result}
