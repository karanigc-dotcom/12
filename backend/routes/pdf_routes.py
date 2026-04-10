"""PDF export routes for all roles — admin, head, manager."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
import logging

from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE
from services.pdf_service import (
    generate_task_summary_pdf,
    generate_analytics_pdf,
    generate_attendance_pdf,
    generate_audit_pdf,
)
from routes.head import get_head_task_ids, HEAD_ROLES

logger = logging.getLogger(__name__)

router = APIRouter(tags=["PDF Export"])

IST_OFFSET = timedelta(hours=5, minutes=30)

# ─── Helpers ───────────────────────────────────────────────────────

def _pdf_response(buffer, filename):
    return StreamingResponse(
        buffer,
        media_type='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'}
    )


def _require_any_head_or_admin(user: User):
    if user.role not in ['admin', 'power_user'] + HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Admin or Head access required')


async def _get_store_ids_for_user(user: User):
    """Get store IDs this user can access."""
    if user.role in ['admin', 'power_user']:
        return None  # None means all stores
    return user.assignedStores or []


async def _get_task_filter(user: User):
    """Get task IDs filter based on user role. Returns None for admin (all tasks)."""
    if user.role in ['admin', 'power_user']:
        return None
    if user.role in HEAD_ROLES:
        return await get_head_task_ids(user.role)
    return []


# ─── 1. Task Summary PDF ──────────────────────────────────────────

@router.get('/admin/export-task-summary-pdf')
async def admin_task_summary_pdf(date: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role not in ['admin', 'power_user']:
        raise HTTPException(status_code=403, detail='Admin access required')
    return await _task_summary_pdf(current_user, date)


@router.get('/head/export-task-summary-pdf')
async def head_task_summary_pdf(date: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')
    return await _task_summary_pdf(current_user, date)


@router.get('/manager/export-task-summary-pdf')
async def manager_task_summary_pdf(date: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role not in ['manager', 'manager_mobile', 'manager_accounts']:
        raise HTTPException(status_code=403, detail='Manager access required')
    return await _task_summary_pdf(current_user, date)


async def _task_summary_pdf(user: User, date: str = None):
    target_date = date or datetime.now(timezone.utc).strftime('%Y-%m-%d')
    store_ids = await _get_store_ids_for_user(user)
    task_ids = await _get_task_filter(user)

    sub_query = {'date': target_date}
    if store_ids is not None:
        sub_query['storeId'] = {'$in': store_ids}
    if task_ids is not None:
        sub_query['taskTemplateId'] = {'$in': task_ids} if task_ids else {'taskTemplateId': '__none__'}

    submissions = await db.submissions.find(sub_query, {'_id': 0, 'images': 0}).sort('storeId', 1).to_list(5000)

    store_query = {'storeId': {'$in': store_ids}} if store_ids is not None else {}
    stores = await db.stores.find(store_query, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    task_query = {'id': {'$in': task_ids}} if task_ids is not None else {}
    tasks = await db.task_templates.find(task_query, {'_id': 0}).to_list(500)

    buf = generate_task_summary_pdf(submissions, stores, tasks, target_date, user.email)
    return _pdf_response(buf, f"ValuePlus_TaskSummary_{target_date}.pdf")


# ─── 2. Analytics PDF ─────────────────────────────────────────────

@router.get('/admin/export-analytics-pdf')
async def admin_analytics_pdf(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    if current_user.role not in ['admin', 'power_user']:
        raise HTTPException(status_code=403, detail='Admin access required')
    from routes.admin import _get_detailed_analytics
    analytics = await _get_detailed_analytics()
    buf = generate_analytics_pdf(analytics, period, current_user.email)
    return _pdf_response(buf, f"ValuePlus_Analytics_{period}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.pdf")


@router.get('/head/export-analytics-pdf')
async def head_analytics_pdf(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    if current_user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')

    # Reuse head detailed analytics logic
    end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    start_date = (datetime.now(timezone.utc) - timedelta(days=7 if period == 'daily' else 30)).strftime('%Y-%m-%d')

    task_ids = await get_head_task_ids(current_user.role)
    tasks = await db.task_templates.find(
        {'id': {'$in': task_ids}} if task_ids else {'id': '__none__'}, {'_id': 0}
    ).to_list(500)

    sub_query = {
        'storeId': {'$in': current_user.assignedStores or []},
        'date': {'$gte': start_date, '$lte': end_date}
    }
    if task_ids:
        sub_query['taskTemplateId'] = {'$in': task_ids}
    else:
        sub_query['taskTemplateId'] = '__none__'

    submissions = await db.submissions.find(sub_query, {'_id': 0, 'images': 0}).to_list(5000)

    total = len(submissions)
    approved = sum(1 for s in submissions if s.get('status') == 'approved')
    rejected = sum(1 for s in submissions if s.get('status') == 'rejected')
    pending = sum(1 for s in submissions if s.get('status') == 'pending')

    stores = await db.stores.find({'storeId': {'$in': current_user.assignedStores or []}}, {'_id': 0}).to_list(500)
    store_map = {s['storeId']: s for s in stores}

    store_summary = {}
    for sid in current_user.assignedStores or []:
        st = store_map.get(sid)
        if st:
            ss = [s for s in submissions if s['storeId'] == sid]
            store_summary[sid] = {
                'storeName': st.get('name', sid),
                'retailHeadName': st.get('retailHeadName', ''),
                'completedTasks': len(ss),
                'totalTasks': len(tasks),
                'completionRate': round(len(ss) / max(len(tasks), 1) * 100, 2),
                'approvedTasks': sum(1 for s in ss if s.get('status') == 'approved'),
                'rejectedTasks': sum(1 for s in ss if s.get('status') == 'rejected'),
                'pendingTasks': sum(1 for s in ss if s.get('status') == 'pending'),
            }

    # Build chart data
    chart_data = []
    for i in range(7):
        d = (datetime.now(timezone.utc) - timedelta(days=6 - i)).strftime('%Y-%m-%d')
        ds = [s for s in submissions if s.get('date') == d]
        chart_data.append({'date': d, 'completed': sum(1 for s in ds if s.get('status') in ['approved', 'rejected']), 'pending': sum(1 for s in ds if s.get('status') == 'pending')})

    analytics = {
        'totalSubmissions': total, 'approvedSubmissions': approved,
        'rejectedSubmissions': rejected, 'pendingSubmissions': pending,
        'storeSummary': store_summary, 'chartData': chart_data,
        'mobileAuditAnalytics': {'weekly': {'totalAudits': 0, 'verifiedAudits': 0, 'needsReviewAudits': 0, 'failedAudits': 0, 'correctPercentage': 0},
                                  'monthly': {'totalAudits': 0, 'verifiedAudits': 0, 'needsReviewAudits': 0, 'failedAudits': 0, 'correctPercentage': 0}},
    }

    buf = generate_analytics_pdf(analytics, period, current_user.email)
    return _pdf_response(buf, f"ValuePlus_Analytics_{period}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.pdf")


# ─── 3. Attendance PDF ────────────────────────────────────────────

@router.get('/admin/export-attendance-pdf')
async def admin_attendance_pdf(date: str = None, brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role not in ['admin', 'power_user']:
        raise HTTPException(status_code=403, detail='Admin access required')
    return await _attendance_pdf(current_user, None, date, brand)


@router.get('/head/export-attendance-pdf')
async def head_attendance_pdf(date: str = None, brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')
    return await _attendance_pdf(current_user, current_user.assignedStores or [], date, brand)


@router.get('/manager/export-attendance-pdf')
async def manager_attendance_pdf(date: str = None, brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role not in ['manager', 'manager_mobile', 'manager_accounts']:
        raise HTTPException(status_code=403, detail='Manager access required')
    return await _attendance_pdf(current_user, [current_user.storeId] if current_user.storeId else [], date, brand)


async def _attendance_pdf(user: User, store_ids: list = None, date: str = None, brand: str = None):
    ist = datetime.now(timezone.utc) + IST_OFFSET
    target_date = date or ist.strftime('%Y-%m-%d')

    p_query = {'status': 'Active'}
    if store_ids is not None:
        p_query['storeId'] = {'$in': store_ids}
    if brand and brand != 'all':
        p_query['brand'] = brand

    promoters = await db.promoters.find(p_query, {'_id': 0, 'id': 1, 'name': 1, 'brand': 1, 'storeId': 1, 'storeName': 1, 'category': 1}).to_list(5000)

    att_query = {'date': target_date}
    if store_ids is not None:
        att_query['storeId'] = {'$in': store_ids}
    attendance = await db.promoter_attendance.find(att_query, {'_id': 0}).to_list(5000)

    buf = generate_attendance_pdf(promoters, attendance, target_date, user.email)
    return _pdf_response(buf, f"ValuePlus_Attendance_{target_date}.pdf")


# ─── 4. Audit PDF ─────────────────────────────────────────────────

@router.get('/admin/export-audit-pdf')
async def admin_audit_pdf(current_user: User = Depends(get_current_user)):
    if current_user.role not in ['admin', 'power_user']:
        raise HTTPException(status_code=403, detail='Admin access required')
    return await _audit_pdf(current_user, None)


@router.get('/head/export-audit-pdf')
async def head_audit_pdf(current_user: User = Depends(get_current_user)):
    if current_user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')
    return await _audit_pdf(current_user, current_user.assignedStores or [])


async def _audit_pdf(user: User, store_ids: list = None):
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    # Get audit results
    audit_query = {'date': today}
    if store_ids is not None:
        audit_query['storeId'] = {'$in': store_ids}
    audit_results = await db.mobile_audit_tasks.find(audit_query, {'_id': 0}).to_list(500)

    # Get failed audits
    failed_query = {'status': {'$in': ['pending', 'resolution_submitted']}}
    if store_ids is not None:
        failed_query['storeId'] = {'$in': store_ids}
    failed_list = await db.audit_resolutions.find(failed_query, {'_id': 0}).to_list(500)
    unique_stores = len(set(f.get('storeId') for f in failed_list))

    # Stats
    stats_query = {'date': today}
    if store_ids is not None:
        stats_query['storeId'] = {'$in': store_ids}
    inv_count = await db.mobile_inventory.count_documents(stats_query)
    audit_count = await db.mobile_audit_tasks.count_documents(stats_query)
    completed = await db.mobile_audit_tasks.count_documents({**stats_query, 'status': 'completed'})
    partial = await db.mobile_audit_tasks.count_documents({**stats_query, 'status': 'partial'})
    pending = audit_count - completed - partial

    stats = {
        'totalInventoryItems': inv_count,
        'auditStats': {'total': audit_count, 'completed': completed, 'partial': partial, 'pending': max(pending, 0)},
    }

    failed_audits = {
        'failedAudits': failed_list,
        'stats': {'totalUnresolved': len(failed_list), 'uniqueStores': unique_stores},
    }

    buf = generate_audit_pdf(audit_results, failed_audits, stats, user.email)
    return _pdf_response(buf, f"ValuePlus_AuditReport_{today}.pdf")
