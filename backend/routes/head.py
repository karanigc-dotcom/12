"""Retail Head routes - review submissions and analytics."""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
import io
import logging
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from core.security import User, get_current_user, require_head, HEAD_ROLES
from models.submission import ReviewSubmission
from core.database import db
from core.config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from routes.utils import build_date_filter, normalize_date_value

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/head", tags=["Retail Head"])


async def get_head_task_ids(role: str) -> list[str]:
    """Get task template IDs that this head type is responsible for reviewing."""
    task_query = {'reviewerHeadType': role}
    tasks = await db.task_templates.find(task_query, {'_id': 0, 'id': 1}).to_list(500)
    task_ids = [t['id'] for t in tasks]

    # Legacy tasks with no reviewerHeadType default to general retail head
    if role == 'head':
        legacy_tasks = await db.task_templates.find(
            {'reviewerHeadType': {'$exists': False}}, {'_id': 0, 'id': 1}
        ).to_list(500)
        task_ids.extend([t['id'] for t in legacy_tasks])

    return task_ids


@router.get('/submissions')
async def get_head_submissions(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    period: str = 'daily',
    current_user: User = Depends(get_current_user)
):
    """Get submissions from assigned stores, filtered to tasks assigned to this head type and period."""
    require_head(current_user)

    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size

    assigned = current_user.assignedStores or []

    task_ids = await get_head_task_ids(current_user.role)

    query = {'storeId': {'$in': assigned}}
    if task_ids:
        query['taskTemplateId'] = {'$in': task_ids}
    else:
        query['taskTemplateId'] = '__none__'

    # Filter by period to match analytics
    if period == 'daily':
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_filter = build_date_filter(today, today)
    else:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_filter = build_date_filter(start_date, end_date)

    final_query = {'$and': [date_filter, query]}
    submissions = await db.submissions.find(final_query, {'_id': 0, 'images': 0}).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)
    return submissions


@router.get('/pending-stores')
async def get_pending_stores(
    period: str = 'daily',
    current_user: User = Depends(get_current_user)
):
    """Get stores that haven't submitted for the selected period."""
    require_head(current_user)

    assigned = current_user.assignedStores or []
    if not assigned:
        return []

    task_ids = await get_head_task_ids(current_user.role)

    # Build date filter based on period
    if period == 'daily':
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_filter = build_date_filter(today, today)
    else:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_filter = build_date_filter(start_date, end_date)

    # Find stores that HAVE submitted
    sub_extra = {'storeId': {'$in': assigned}}
    if task_ids:
        sub_extra['taskTemplateId'] = {'$in': task_ids}
    else:
        sub_extra['taskTemplateId'] = '__none__'
    sub_query = {'$and': [date_filter, sub_extra]}

    submitted_store_ids = await db.submissions.distinct('storeId', sub_query)

    # Stores with no submissions
    pending_store_ids = [sid for sid in assigned if sid not in submitted_store_ids]

    if not pending_store_ids:
        return []

    # Fetch store names
    stores = await db.stores.find(
        {'storeId': {'$in': pending_store_ids}},
        {'_id': 0, 'storeId': 1, 'name': 1}
    ).to_list(len(pending_store_ids))

    return stores




@router.get('/submission/{submission_id}')
async def get_submission_detail(submission_id: str, current_user: User = Depends(get_current_user)):
    """Get full submission detail including images."""
    require_head(current_user)
    submission = await db.submissions.find_one({'id': submission_id}, {'_id': 0})
    if not submission:
        raise HTTPException(status_code=404, detail='Submission not found')
    return submission


@router.post('/review')
async def review_submission(review_data: ReviewSubmission, current_user: User = Depends(get_current_user)):
    """Review and approve/reject a submission."""
    require_head(current_user)

    logger.info(f"Review attempt by {current_user.email} (role={current_user.role}) for submission {review_data.submissionId}")

    submission = await db.submissions.find_one({'id': review_data.submissionId}, {'_id': 0})
    if not submission:
        logger.warning(f"Submission {review_data.submissionId} not found")
        raise HTTPException(status_code=404, detail='Submission not found')

    assigned = current_user.assignedStores or []
    if submission.get('storeId') not in assigned:
        logger.warning(f"Store {submission.get('storeId')} not in assignedStores {assigned} for {current_user.email}")
        raise HTTPException(status_code=403, detail=f'Store {submission.get("storeId")} not in your assigned stores')

    try:
        await db.submissions.update_one(
            {'id': review_data.submissionId},
            {'$set': {
                'status': review_data.status,
                'rating': review_data.rating,
                'comments': review_data.comments or None,
                'reviewedBy': current_user.email,
                'reviewedAt': datetime.now(timezone.utc).isoformat()
            }}
        )
        logger.info(f"Review submitted: {review_data.submissionId} -> {review_data.status}")
    except Exception as e:
        logger.error(f"Review DB error: {e}")
        raise HTTPException(status_code=500, detail=f'Database error: {str(e)}')

    return {'success': True}


@router.get('/analytics')
async def get_head_analytics(period: str = 'daily', current_user: User = Depends(get_current_user)):
    """Get analytics summary filtered to tasks this head type reviews."""
    require_head(current_user)

    task_ids = await get_head_task_ids(current_user.role)
    base_query = {'storeId': {'$in': current_user.assignedStores or []}}
    if task_ids:
        base_query['taskTemplateId'] = {'$in': task_ids}
    else:
        base_query['taskTemplateId'] = '__none__'

    if period == 'daily':
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_filter = build_date_filter(today, today)
    else:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_filter = build_date_filter(start_date, end_date)

    final_query = {'$and': [date_filter, base_query]}
    submissions = await db.submissions.find(
        final_query, {'_id': 0, 'status': 1, 'rating': 1}
    ).limit(5000).to_list(5000)

    total = len(submissions)
    approved = len([s for s in submissions if s.get('status') == 'approved'])
    rejected = len([s for s in submissions if s.get('status') == 'rejected'])
    pending = len([s for s in submissions if s.get('status') == 'pending'])

    ratings = [s.get('rating') for s in submissions if s.get('rating')]
    avg_rating = sum(ratings) / len(ratings) if ratings else 0

    return {
        'total': total,
        'approved': approved,
        'rejected': rejected,
        'pending': pending,
        'averageRating': round(avg_rating, 2)
    }


@router.get('/detailed-analytics')
async def get_head_detailed_analytics(period: str = 'daily', current_user: User = Depends(get_current_user)):
    """Get detailed analytics with charts and mobile audit stats, filtered to tasks this head reviews."""
    require_head(current_user)

    end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    if period == 'daily':
        start_date = (datetime.now(timezone.utc) - timedelta(days=7)).strftime('%Y-%m-%d')
    else:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    weekly_start_date = (datetime.now(timezone.utc) - timedelta(days=7)).strftime('%Y-%m-%d')

    # Get only tasks this head type reviews
    task_ids = await get_head_task_ids(current_user.role)
    tasks = await db.task_templates.find(
        {'id': {'$in': task_ids}} if task_ids else {'id': '__none__'},
        {'_id': 0}
    ).limit(MAX_PAGE_SIZE).to_list(MAX_PAGE_SIZE)

    # Filter submissions — use $and to properly combine date filter with other conditions
    date_filter = build_date_filter(start_date, end_date)
    sub_extra = {'storeId': {'$in': current_user.assignedStores or []}}
    if task_ids:
        sub_extra['taskTemplateId'] = {'$in': task_ids}
    else:
        sub_extra['taskTemplateId'] = '__none__'
    sub_query = {'$and': [date_filter, sub_extra]}

    submissions = await db.submissions.find(
        sub_query,
        {'_id': 0, 'date': 1, 'storeId': 1, 'status': 1, 'taskTemplateId': 1, 'rating': 1, 'submittedAt': 1, 'storeManagerId': 1}
    ).to_list(5000)

    # Normalize date fields for in-memory comparison
    for s in submissions:
        s['date'] = normalize_date_value(s.get('date'))

    # Mobile Audit Analytics — proper $and for date+store filter
    audit_date_filter = build_date_filter(start_date, end_date)
    monthly_audit_tasks = await db.mobile_audit_tasks.find(
        {'$and': [audit_date_filter, {'storeId': {'$in': current_user.assignedStores or []}}]},
        {'_id': 0, 'date': 1, 'storeId': 1, 'status': 1, 'submittedImages.verificationStatus': 1}
    ).to_list(5000)

    # Normalize audit date fields  
    for t in monthly_audit_tasks:
        t['date'] = normalize_date_value(t.get('date'))

    weekly_audit_tasks = [t for t in monthly_audit_tasks if t.get('date', '') >= weekly_start_date]

    def calculate_audit_stats(audit_tasks):
        total_audits = 0
        verified_audits = 0
        needs_review_audits = 0
        failed_audits = 0

        for task in audit_tasks:
            submitted_images = task.get('submittedImages', [])
            for img in submitted_images:
                total_audits += 1
                status = img.get('verificationStatus', '').lower()
                if status == 'verified':
                    verified_audits += 1
                elif status == 'needs_review':
                    needs_review_audits += 1
                elif status == 'failed':
                    failed_audits += 1

        correct_percentage = round((verified_audits / total_audits * 100) if total_audits > 0 else 0, 1)
        return {
            'totalAudits': total_audits,
            'verifiedAudits': verified_audits,
            'needsReviewAudits': needs_review_audits,
            'failedAudits': failed_audits,
            'correctPercentage': correct_percentage
        }

    weekly_audit_stats = calculate_audit_stats(weekly_audit_tasks)
    monthly_audit_stats = calculate_audit_stats(monthly_audit_tasks)

    # On-time vs late submissions
    on_time_count = 0
    late_count = 0
    not_submitted_count = 0

    for task in tasks:
        if task.get('hasDeadline'):
            for submission in submissions:
                if submission.get('taskTemplateId') == task['id']:
                    submitted_time = datetime.fromisoformat(submission['submittedAt'].replace('Z', '+00:00'))
                    deadline_time_str = task.get('deadlineTime', '23:59')
                    deadline_hour, deadline_minute = map(int, deadline_time_str.split(':'))

                    submission_date = datetime.fromisoformat(submission['date'])
                    deadline = submission_date.replace(hour=deadline_hour, minute=deadline_minute, tzinfo=timezone.utc)

                    if submitted_time <= deadline:
                        on_time_count += 1
                    else:
                        late_count += 1

    # Batch fetch all stores to avoid N+1 queries
    assigned_stores = current_user.assignedStores or []
    stores_list = await db.stores.find({'storeId': {'$in': assigned_stores}}, {'_id': 0}).to_list(len(assigned_stores) or 1)
    store_map = {s['storeId']: s for s in stores_list}

    # Store-wise completion summary
    store_summary = {}
    for store_id in assigned_stores:
        store = store_map.get(store_id)
        if store:
            store_submissions = [s for s in submissions if s['storeId'] == store_id]
            completed_tasks = len(store_submissions)
            total_tasks = len(tasks) * (len(set(s['date'] for s in store_submissions)) if store_submissions else 1)

            store_summary[store_id] = {
                'storeName': store['name'],
                'completedTasks': completed_tasks,
                'totalTasks': total_tasks,
                'completionRate': round((completed_tasks / total_tasks * 100) if total_tasks > 0 else 0, 2),
                'onTimeSubmissions': len([s for s in store_submissions if s.get('status') != 'pending']),
                'pendingReviews': len([s for s in store_submissions if s.get('status') == 'pending'])
            }

    # Daily chart data (7 days)
    daily_chart_data = []
    for i in range(7):
        date = (datetime.now(timezone.utc) - timedelta(days=6-i)).strftime('%Y-%m-%d')
        day_submissions = [s for s in submissions if s['date'] == date]

        daily_chart_data.append({
            'date': date,
            'completed': len([s for s in day_submissions if s.get('status') in ['approved', 'rejected']]),
            'pending': len([s for s in day_submissions if s.get('status') == 'pending']),
            'onTime': len([s for s in day_submissions if s.get('status') == 'approved'])
        })

    # Monthly chart data (30 days)
    monthly_chart_data = []
    for i in range(30):
        date = (datetime.now(timezone.utc) - timedelta(days=29-i)).strftime('%Y-%m-%d')
        day_submissions = [s for s in submissions if s['date'] == date]

        monthly_chart_data.append({
            'date': date,
            'completed': len([s for s in day_submissions if s.get('status') in ['approved', 'rejected']]),
            'pending': len([s for s in day_submissions if s.get('status') == 'pending']),
            'total': len(day_submissions)
        })

    return {
        'onTimeCount': on_time_count,
        'lateCount': late_count,
        'notSubmittedCount': not_submitted_count,
        'storeSummary': store_summary,
        'chartData': daily_chart_data,
        'monthlyChartData': monthly_chart_data,
        'totalStores': len(current_user.assignedStores or []),
        'totalTasks': len(tasks),
        'mobileAuditAnalytics': {
            'weekly': weekly_audit_stats,
            'monthly': monthly_audit_stats
        }
    }


@router.get('/export-report')
async def export_head_report(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    """Export report to Excel, filtered to tasks this head type reviews."""
    require_head(current_user)

    if period == 'daily':
        start_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        end_date = start_date
    else:
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')

    task_ids = await get_head_task_ids(current_user.role)
    date_filter = build_date_filter(start_date, end_date)
    export_query = {
        'storeId': {'$in': current_user.assignedStores or []},
        **date_filter,
    }
    if task_ids:
        export_query['taskTemplateId'] = {'$in': task_ids}
    else:
        export_query['taskTemplateId'] = '__none__'

    submissions = await db.submissions.find(
        export_query,
        {'_id': 0, 'images': 0}
    ).sort('date', -1).to_list(5000)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Submissions Report'

    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)

    headers = ['Date', 'Store ID', 'Store', 'Manager', 'Task', 'Status', 'Rating', 'Submitted At', 'Comments']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')

    for row_idx, submission in enumerate(submissions, 2):
        ws.cell(row=row_idx, column=1, value=submission.get('date', ''))
        ws.cell(row=row_idx, column=2, value=submission.get('storeId', ''))
        ws.cell(row=row_idx, column=3, value=submission.get('storeName', ''))
        ws.cell(row=row_idx, column=4, value=submission.get('storeManagerName', ''))
        ws.cell(row=row_idx, column=5, value=submission.get('taskTitle', ''))
        ws.cell(row=row_idx, column=6, value=submission.get('status', '').upper())
        ws.cell(row=row_idx, column=7, value=submission.get('rating', 'N/A'))
        ws.cell(row=row_idx, column=8, value=submission.get('submittedAt', ''))
        ws.cell(row=row_idx, column=9, value=submission.get('comments', ''))

        status_cell = ws.cell(row=row_idx, column=6)
        if submission.get('status') == 'approved':
            status_cell.fill = PatternFill(start_color='ECFDF5', end_color='ECFDF5', fill_type='solid')
            status_cell.font = Font(color='10B981', bold=True)
        elif submission.get('status') == 'rejected':
            status_cell.fill = PatternFill(start_color='FEF2F2', end_color='FEF2F2', fill_type='solid')
            status_cell.font = Font(color='EF4444', bold=True)
        else:
            status_cell.fill = PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid')
            status_cell.font = Font(color='F59E0B', bold=True)

    for col in ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']:
        ws.column_dimensions[col].width = 15 if col in ['A', 'B', 'F', 'G'] else 25
    ws.column_dimensions['I'].width = 40

    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)

    filename = f'RetailFlow_Report_{period}_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'

    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


# Map head user role -> head label used in the daily tracker
ROLE_TO_HEAD_LABEL = {
    'head': 'Retail Head',
    'head_mobile': 'Head Mobile',
    'head_accounts': 'Accounts Head',
    'head_marketing': 'Marketing Head',
}


@router.get('/daily-tracker')
async def head_daily_tracker(date: str = None, current_user: User = Depends(get_current_user)):
    """Daily task tracker scoped to the current head's own stores & task purview.

    Uses the shared _fetch_tracker_data + _build_global_totals / _build_tracker_result
    helpers from admin.py. Filters the result to only the head's own node.
    """
    require_head(current_user)
    from routes.admin import (
        _fetch_tracker_data, _build_tracker_result, HEAD_FIELD_MAP,
    )

    ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    query_date = date or ist.strftime('%Y-%m-%d')

    label = ROLE_TO_HEAD_LABEL.get(current_user.role, 'Retail Head')
    field = HEAD_FIELD_MAP[label]
    store_filter = {field: current_user.id}

    data = await _fetch_tracker_data(query_date, store_filter=store_filter)
    all_heads = _build_tracker_result(data)
    # Show only this head's own node (their role + their user id)
    heads = [h for h in all_heads if h['retailHeadId'] == current_user.id and h['headType'] == label]

    # Totals for a head are their own purview — derive from the head's own node so
    # they don't see managers/tasks belonging to other roles.
    if heads:
        node = heads[0]
        totals = {
            'totalStores': node['totalStores'],
            'totalManagers': node['totalManagers'],
            'submittedStores': node['submittedStores'],
            'pendingStores': node['pendingStores'],
            'auditDone': node['auditDone'],
            'attendanceDone': node['attendanceDone'],
        }
    else:
        totals = {'totalStores': 0, 'totalManagers': 0, 'submittedStores': 0,
                  'pendingStores': 0, 'auditDone': 0, 'attendanceDone': 0}

    return {
        'date': query_date,
        'expectedTasks': heads[0]['expectedTasks'] if heads else 0,
        'totals': totals,
        'heads': heads,
    }
