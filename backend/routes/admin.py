"""Admin routes - user, task, store management and analytics."""
from fastapi import APIRouter, HTTPException, Depends, Header
from typing import Optional, Any
from datetime import datetime, timezone, timedelta
import uuid
import logging

logger = logging.getLogger(__name__)

from core.security import User, hash_password, get_current_user, require_admin
from models.user import UserCreate
from models.task import TaskTemplate, TaskTemplateCreate
from models.store import Store, StoreCreate
from core.database import db
from core.config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, IST_OFFSET
from routes.excel_helpers import create_styled_workbook, apply_status_style, set_column_widths, workbook_to_response
from routes.utils import build_date_filter, normalize_date_expr

router = APIRouter(prefix="/admin", tags=["Admin"])


# ==================== USER MANAGEMENT ====================

@router.post('/users', response_model=User)
async def create_user(user_data: UserCreate, current_user: User = Depends(get_current_user)):
    """Create a new user."""
    require_admin(current_user)

    existing = await db.users.find_one({'email': user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail='User already exists')

    user_dict = user_data.model_dump()
    user_dict['password'] = hash_password(user_dict['password'])
    # Normalize Indian mobile if provided (strip spaces/dashes/+91)
    if user_dict.get('mobile'):
        from routes.admin_bulk import _normalize_mobile
        user_dict['mobile'] = _normalize_mobile(user_dict['mobile'])
    user_obj = User(**{k: v for k, v in user_dict.items() if k != 'password'})

    doc = user_obj.model_dump()
    doc['password'] = user_dict['password']
    doc['createdAt'] = doc['createdAt'].isoformat()

    await db.users.insert_one(doc)
    return user_obj


@router.put('/users/{user_id}', response_model=User)
async def update_user(user_id: str, user_data: UserCreate, current_user: User = Depends(get_current_user)):
    """Update an existing user."""
    require_admin(current_user)

    user_dict = user_data.model_dump()

    if user_dict.get('password'):
        user_dict['password'] = hash_password(user_dict['password'])
    else:
        user_dict.pop('password', None)
    if 'mobile' in user_dict:
        from routes.admin_bulk import _normalize_mobile
        user_dict['mobile'] = _normalize_mobile(user_dict['mobile']) if user_dict['mobile'] else None

    update_dict = {k: v for k, v in user_dict.items() if k != 'password' or user_dict.get('password')}

    await db.users.update_one({'id': user_id}, {'$set': update_dict})

    updated_user = await db.users.find_one({'id': user_id}, {'_id': 0, 'password': 0})
    return User(**updated_user)


@router.get('/users')
async def get_users(
    page: int = 1,
    page_size: int = 5000,
    current_user: User = Depends(get_current_user)
):
    """Get all users."""
    require_admin(current_user)
    users = await db.users.find({}, {'_id': 0, 'password': 0}).to_list(5000)
    return users


@router.get('/users/export-csv')
async def export_users_csv(current_user: User = Depends(get_current_user)):
    """Export every user as CSV — email, role, mobile, storeId, mobile_status.
    The `mobile_status` column makes it trivial to filter in Excel for managers
    whose mobile number hasn't been filled in yet."""
    require_admin(current_user)
    import csv as _csv
    import io as _io
    from fastapi.responses import StreamingResponse

    users = await db.users.find({}, {'_id': 0, 'password': 0}).sort('role', 1).to_list(10000)
    buf = _io.StringIO()
    w = _csv.writer(buf)
    w.writerow(['Email', 'Role', 'Mobile', 'Mobile Status', 'StoreId', 'StoreName', 'Created At'])
    for u in users:
        mob = (u.get('mobile') or '').strip()
        w.writerow([
            u.get('email', ''),
            u.get('role', ''),
            mob,
            'set' if mob else 'missing',
            u.get('storeId') or '',
            u.get('storeName') or '',
            u.get('createdAt', '')[:19] if isinstance(u.get('createdAt'), str) else u.get('createdAt', ''),
        ])
    buf.seek(0)
    filename = f'value_plus_users_{datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")}.csv'
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'},
    )



@router.delete('/users/{user_id}')
async def delete_user(user_id: str, current_user: User = Depends(get_current_user)):
    """Delete a user with cascade cleanup of store references."""
    require_admin(current_user)

    user = await db.users.find_one({'id': user_id}, {'_id': 0, 'role': 1, 'storeId': 1})
    if not user:
        raise HTTPException(status_code=404, detail='User not found')

    # Clean up store references pointing to this user
    head_fields = ['retailHeadId', 'retailHeadMobileId', 'marketingHeadId', 'accountsHeadId']
    mgr_fields = ['storeManagerMobileId', 'storeAccountsId']
    for field in head_fields + mgr_fields:
        name_field = field.replace('Id', 'Name')
        await db.stores.update_many(
            {field: user_id},
            {'$set': {field: None, name_field: None}}
        )

    await db.users.delete_one({'id': user_id})
    return {'success': True}


# ==================== TASK MANAGEMENT ====================

@router.post('/tasks', response_model=TaskTemplate)
async def create_task(task_data: TaskTemplateCreate, current_user: User = Depends(get_current_user)):
    """Create a new task template."""
    require_admin(current_user)

    task_obj = TaskTemplate(**task_data.model_dump())
    doc = task_obj.model_dump()
    doc['createdAt'] = doc['createdAt'].isoformat()

    await db.task_templates.insert_one(doc)

    # Send Telegram alerts to ALL eligible managers (best-effort, non-blocking)
    try:
        from services import telegram_alerts
        mgr_role = task_obj.assignedManagerType
        eligible_mgrs = await db.users.find(
            {'role': mgr_role, 'storeId': {'$nin': [None, '', 'null']}},
            {'_id': 0, 'id': 1, 'storeId': 1},
        ).to_list(2000)
        for m in eligible_mgrs:
            await telegram_alerts.notify_task_assigned(task_obj.id, m['storeId'], mgr_role)
    except Exception as e:
        logger.warning('telegram task_assigned notify failed: %s', e)

    return task_obj


@router.get('/tasks')
async def get_tasks(
    current_user: User = Depends(get_current_user)
):
    """Get all task templates with completion stats for one-time tasks."""
    require_admin(current_user)
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(500)

    # For one-time tasks: count eligible stores + submitted stores so the UI can show "Completed"
    one_time_ids = [t['id'] for t in tasks if t.get('frequency') == 'one_time']
    if one_time_ids:
        # Count distinct stores that have submitted each one-time task
        pipeline = [
            {'$match': {'taskTemplateId': {'$in': one_time_ids}}},
            {'$group': {'_id': {'task': '$taskTemplateId', 'store': '$storeId'}}},
            {'$group': {'_id': '$_id.task', 'submittedStores': {'$sum': 1}}},
        ]
        sub_counts = {}
        async for row in db.submissions.aggregate(pipeline):
            sub_counts[row['_id']] = row['submittedStores']

        # Count eligible stores per task (stores that have an active user of the
        # expected manager role assigned to them — robust to missing store-side
        # role pointers).
        for task in tasks:
            if task.get('frequency') != 'one_time':
                continue
            mgr_type = task.get('assignedManagerType', 'manager')
            eligible_store_ids = await db.users.distinct(
                'storeId', {'role': mgr_type, 'storeId': {'$nin': [None, '', 'null']}}
            )
            task['eligibleStores'] = len(eligible_store_ids)
            task['submittedStores'] = sub_counts.get(task['id'], 0)
            task['isOneTimeComplete'] = (
                task['eligibleStores'] > 0
                and task['submittedStores'] >= task['eligibleStores']
            )

    return tasks


@router.put('/tasks/{task_id}', response_model=TaskTemplate)
async def update_task(task_id: str, task_data: TaskTemplateCreate, current_user: User = Depends(get_current_user)):
    """Update a task template."""
    require_admin(current_user)

    await db.task_templates.update_one({'id': task_id}, {'$set': task_data.model_dump()})

    task = await db.task_templates.find_one({'id': task_id}, {'_id': 0})
    return TaskTemplate(**task)


@router.delete('/tasks/{task_id}')
async def delete_task(task_id: str, current_user: User = Depends(get_current_user)):
    """Delete a task template."""
    require_admin(current_user)
    await db.task_templates.delete_one({'id': task_id})
    return {'success': True}


# ==================== STORE MANAGEMENT ====================

@router.post('/stores', response_model=Store)
async def create_store(store_data: StoreCreate, current_user: User = Depends(get_current_user)):
    """Create a new store."""
    require_admin(current_user)

    retail_head = await db.users.find_one({'id': store_data.retailHeadId}, {'_id': 0})
    if not retail_head:
        raise HTTPException(status_code=404, detail='Retail head not found')

    # Resolve optional head/manager names
    head_names = {}
    for field, uid in [('retailHeadMobile', store_data.retailHeadMobileId),
                       ('marketingHead', store_data.marketingHeadId),
                       ('accountsHead', store_data.accountsHeadId),
                       ('storeManagerMobile', store_data.storeManagerMobileId),
                       ('storeAccounts', store_data.storeAccountsId)]:
        if uid:
            u = await db.users.find_one({'id': uid}, {'_id': 0, 'email': 1})
            head_names[f'{field}Name'] = u['email'] if u else ''

    store_obj = Store(
        storeId=store_data.storeId,
        name=store_data.name,
        retailHeadId=store_data.retailHeadId,
        retailHeadName=retail_head['email'],
        retailHeadMobileId=store_data.retailHeadMobileId,
        retailHeadMobileName=head_names.get('retailHeadMobileName'),
        marketingHeadId=store_data.marketingHeadId,
        marketingHeadName=head_names.get('marketingHeadName'),
        accountsHeadId=store_data.accountsHeadId,
        accountsHeadName=head_names.get('accountsHeadName'),
        storeManagerMobileId=store_data.storeManagerMobileId,
        storeManagerMobileName=head_names.get('storeManagerMobileName'),
        storeAccountsId=store_data.storeAccountsId,
        storeAccountsName=head_names.get('storeAccountsName'),
        latitude=store_data.latitude,
        longitude=store_data.longitude,
    )

    doc = store_obj.model_dump()
    doc['createdAt'] = doc['createdAt'].isoformat()
    await db.stores.insert_one(doc)

    # Add store to all assigned heads + managers
    for uid in [store_data.retailHeadId, store_data.retailHeadMobileId, store_data.marketingHeadId, store_data.accountsHeadId]:
        if uid:
            await db.users.update_one({'id': uid}, {'$addToSet': {'assignedStores': store_data.storeId}})
    # Set storeId for manager types
    for uid in [store_data.storeManagerMobileId, store_data.storeAccountsId]:
        if uid:
            await db.users.update_one({'id': uid}, {'$set': {'storeId': store_data.storeId}})

    return store_obj


async def _sync_head_assignments(old_store: dict | None, store_data: StoreCreate) -> None:
    """Sync assignedStores arrays when head assignments change."""
    head_fields = [
        ('retailHeadId', store_data.retailHeadId),
        ('retailHeadMobileId', store_data.retailHeadMobileId),
        ('marketingHeadId', store_data.marketingHeadId),
        ('accountsHeadId', store_data.accountsHeadId),
    ]
    if old_store:
        sid = old_store.get('storeId', '')
        for field_name, new_id in head_fields:
            old_id = old_store.get(field_name)
            if old_id and old_id != new_id:
                await db.users.update_one({'id': old_id}, {'$pull': {'assignedStores': sid}})
            if new_id:
                await db.users.update_one({'id': new_id}, {'$addToSet': {'assignedStores': store_data.storeId}})


async def _resolve_role_names(store_data: StoreCreate) -> dict[str, str | None]:
    """Look up display names for optional head/manager role fields."""
    name_map: dict[str, str | None] = {}
    for field, uid in [('retailHeadMobile', store_data.retailHeadMobileId),
                       ('marketingHead', store_data.marketingHeadId),
                       ('accountsHead', store_data.accountsHeadId),
                       ('storeManagerMobile', store_data.storeManagerMobileId),
                       ('storeAccounts', store_data.storeAccountsId)]:
        if uid:
            u = await db.users.find_one({'id': uid}, {'_id': 0, 'email': 1})
            name_map[f'{field}Name'] = u['email'] if u else ''
        else:
            name_map[f'{field}Name'] = None
    return name_map


@router.put('/stores/{store_id}', response_model=Store)
async def update_store(store_id: str, store_data: StoreCreate, current_user: User = Depends(get_current_user)):
    """Update a store."""
    require_admin(current_user)

    retail_head = await db.users.find_one({'id': store_data.retailHeadId}, {'_id': 0})
    if not retail_head:
        raise HTTPException(status_code=404, detail='Retail head not found')

    old_store = await db.stores.find_one({'id': store_id}, {'_id': 0})
    await _sync_head_assignments(old_store, store_data)
    head_names = await _resolve_role_names(store_data)

    # Set storeId for new manager types
    for uid in [store_data.storeManagerMobileId, store_data.storeAccountsId]:
        if uid:
            await db.users.update_one({'id': uid}, {'$set': {'storeId': store_data.storeId}})

    await db.stores.update_one(
        {'id': store_id},
        {'$set': {
            'storeId': store_data.storeId,
            'name': store_data.name,
            'retailHeadId': store_data.retailHeadId,
            'retailHeadName': retail_head['email'],
            'retailHeadMobileId': store_data.retailHeadMobileId,
            'retailHeadMobileName': head_names.get('retailHeadMobileName'),
            'marketingHeadId': store_data.marketingHeadId,
            'marketingHeadName': head_names.get('marketingHeadName'),
            'accountsHeadId': store_data.accountsHeadId,
            'accountsHeadName': head_names.get('accountsHeadName'),
            'storeManagerMobileId': store_data.storeManagerMobileId,
            'storeManagerMobileName': head_names.get('storeManagerMobileName'),
            'storeAccountsId': store_data.storeAccountsId,
            'storeAccountsName': head_names.get('storeAccountsName'),
            'latitude': store_data.latitude,
            'longitude': store_data.longitude,
        }}
    )

    updated_store = await db.stores.find_one({'id': store_id}, {'_id': 0})
    return Store(**updated_store)


@router.get('/stores')
async def get_stores(
    page: int = 1,
    page_size: int = 5000,
    current_user: User = Depends(get_current_user)
):
    """Get all stores."""
    require_admin(current_user)
    stores = await db.stores.find({}, {'_id': 0}).to_list(5000)
    return stores


@router.delete('/stores/{store_id}')
async def delete_store(store_id: str, current_user: User = Depends(get_current_user)):
    """Delete a store with cascade cleanup of user assignments."""
    require_admin(current_user)

    store = await db.stores.find_one({'id': store_id}, {'_id': 0})
    if not store:
        raise HTTPException(status_code=404, detail='Store not found')

    sid = store.get('storeId', '')

    # Check if store has active promoters — block deletion if so
    active_count = await db.promoters.count_documents({'storeId': sid, 'status': 'active'})
    if active_count > 0:
        raise HTTPException(status_code=400, detail=f'Cannot delete store with {active_count} active promoters. Deactivate them first.')

    # Remove storeId from heads' assignedStores arrays
    await db.users.update_many(
        {'assignedStores': sid},
        {'$pull': {'assignedStores': sid}}
    )

    # Clear storeId from managers assigned to this store
    await db.users.update_many(
        {'storeId': sid, 'role': {'$in': ['manager', 'manager_mobile', 'manager_accounts']}},
        {'$set': {'storeId': None, 'storeName': None}}
    )

    await db.stores.delete_one({'id': store_id})
    return {'success': True}


# ==================== ANALYTICS ====================

@router.get('/analytics')
async def get_admin_analytics(current_user: User = Depends(get_current_user)):
    """Get system overview analytics — uses estimated counts for speed."""
    require_admin(current_user)

    total_users = await db.users.estimated_document_count()
    total_stores = await db.stores.estimated_document_count()
    total_tasks = await db.task_templates.estimated_document_count()
    total_submissions = await db.submissions.estimated_document_count()

    return {
        'totalUsers': total_users,
        'totalStores': total_stores,
        'totalTasks': total_tasks,
        'totalSubmissions': total_submissions
    }


async def _build_submission_filters(
    date_from: Optional[str],
    date_to: Optional[str],
    status: Optional[str],
    store_id: Optional[str],
    retail_head_id: Optional[str],
) -> tuple[dict, bool]:
    """Build MongoDB query filters for submissions."""
    extra = {}
    if status and status != 'all':
        extra['status'] = status

    if retail_head_id and retail_head_id != 'all':
        head_stores = await db.stores.find(
            {'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}
        ).to_list(MAX_PAGE_SIZE)
        head_store_ids = [s['storeId'] for s in head_stores]
        if store_id and store_id != 'all':
            extra['storeId'] = store_id if store_id in head_store_ids else '__none__'
        else:
            extra['storeId'] = {'$in': head_store_ids} if head_store_ids else '__none__'
    elif store_id and store_id != 'all':
        extra['storeId'] = store_id

    if date_from or date_to:
        from_str = date_from or '2020-01-01'
        to_str = date_to or datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_f = build_date_filter(from_str, to_str)
    else:
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        date_f = build_date_filter(today, today)

    query = {'$and': [date_f, extra]} if extra else date_f
    return query, bool(date_from or date_to or extra)


@router.get('/all-submissions')
async def get_all_submissions(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    date_from: str = None,
    date_to: str = None,
    status: str = None,
    store_id: str = None,
    retail_head_id: str = None,
    current_user: User = Depends(get_current_user)
):
    """Get submissions with server-side filters. Defaults to today if no dates given."""
    require_admin(current_user)

    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size

    query, has_filters = await _build_submission_filters(date_from, date_to, status, store_id, retail_head_id)

    submissions = await db.submissions.find(query, {'_id': 0}).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)

    # Strip large images array for list view — keep only count and first thumbnail
    for sub in submissions:
        images = sub.get('images', [])
        sub['imageCount'] = len(images)
        sub['thumbnail'] = images[0] if images else None
        sub['images'] = images[:3]  # Keep first 3 for grid preview

    try:
        total = await db.submissions.count_documents(query, maxTimeMS=10000)
    except Exception:
        total = len(submissions) + skip

    return {'submissions': submissions, 'total': total, 'page': page, 'pageSize': page_size}


@router.get('/submission/{submission_id}')
async def get_submission_detail(submission_id: str, current_user: User = Depends(get_current_user)):
    """Get full submission detail including images."""
    require_admin(current_user)
    submission = await db.submissions.find_one({'id': submission_id}, {'_id': 0})
    if not submission:
        raise HTTPException(status_code=404, detail='Submission not found')
    return submission


@router.get('/detailed-analytics')
async def get_admin_detailed_analytics(
    period: str = 'monthly',
    start_date: str = None,
    end_date: str = None,
    store_id: str = None,
    current_user: User = Depends(get_current_user),
):
    """Get detailed analytics using MongoDB aggregation (production-optimized)."""
    require_admin(current_user)
    try:
        return await _get_detailed_analytics(period, start_date, end_date, store_id)
    except Exception as e:
        logger.error(f"Detailed analytics error: {e}")
        return {
            'storeSummary': {}, 'chartData': [], 'monthlyChartData': [],
            'totalSubmissions': 0, 'approvedSubmissions': 0, 'rejectedSubmissions': 0, 'pendingSubmissions': 0,
            'mobileAuditAnalytics': {'weekly': {'totalAudits': 0, 'verifiedAudits': 0, 'needsReviewAudits': 0, 'failedAudits': 0, 'correctPercentage': 0},
                                     'monthly': {'totalAudits': 0, 'verifiedAudits': 0, 'needsReviewAudits': 0, 'failedAudits': 0, 'correctPercentage': 0}},
            'error': str(e)[:200],
        }


async def _aggregate_status_counts(date_filter: dict, store_filter: dict) -> dict[str, int]:
    """Aggregate submission counts by status."""
    match = {'$and': [date_filter]} if not store_filter else {'$and': [date_filter, store_filter]}
    pipeline = [
        {'$match': match},
        {'$group': {'_id': '$status', 'count': {'$sum': 1}}}
    ]
    agg = await db.submissions.aggregate(pipeline).to_list(10)
    return {s['_id']: s['count'] for s in agg}


async def _aggregate_store_summary(date_filter: dict, store_filter: dict) -> list[dict]:
    """Aggregate per-store submission summaries."""
    match = {'$and': [date_filter]} if not store_filter else {'$and': [date_filter, store_filter]}
    pipeline = [
        {'$match': match},
        {'$group': {
            '_id': '$storeId',
            'total': {'$sum': 1},
            'approved': {'$sum': {'$cond': [{'$eq': ['$status', 'approved']}, 1, 0]}},
            'rejected': {'$sum': {'$cond': [{'$eq': ['$status', 'rejected']}, 1, 0]}},
            'pending': {'$sum': {'$cond': [{'$eq': ['$status', 'pending']}, 1, 0]}},
        }}
    ]
    return await db.submissions.aggregate(pipeline).to_list(500)


async def _aggregate_chart_data(date_filter_dict: dict, store_filter: dict, date_norm: dict, num_days: int, now_utc: datetime) -> list[dict]:
    """Aggregate daily chart data for a given range."""
    pipeline = [
        {'$match': {'$and': [date_filter_dict] + ([store_filter] if store_filter else [])}},
        {'$group': {
            '_id': date_norm,
            'completed': {'$sum': {'$cond': [{'$in': ['$status', ['approved', 'rejected']]}, 1, 0]}},
            'pending': {'$sum': {'$cond': [{'$eq': ['$status', 'pending']}, 1, 0]}},
            'total': {'$sum': 1},
        }}
    ]
    agg = await db.submissions.aggregate(pipeline).to_list(31)
    agg_map = {d['_id']: d for d in agg}

    chart_data = []
    for i in range(num_days):
        d = (now_utc - timedelta(days=num_days - 1 - i)).strftime('%Y-%m-%d')
        dd = agg_map.get(d, {})
        chart_data.append({'date': d, 'completed': dd.get('completed', 0), 'pending': dd.get('pending', 0), 'total': dd.get('total', 0)})
    return chart_data


async def _aggregate_audit_stats(date_from_str: str, end_date_str: str, store_filter: dict) -> dict[str, Any]:
    """Aggregate mobile audit statistics for a given date range."""
    audit_date_filter = build_date_filter(date_from_str, end_date_str)
    pipeline = [
        {'$match': {'$and': [audit_date_filter] + ([store_filter] if store_filter else [])}},
        {'$unwind': {'path': '$submittedImages', 'preserveNullAndEmptyArrays': False}},
        {'$group': {
            '_id': None,
            'total': {'$sum': 1},
            'verified': {'$sum': {'$cond': [{'$eq': ['$submittedImages.verificationStatus', 'verified']}, 1, 0]}},
            'needs_review': {'$sum': {'$cond': [{'$eq': ['$submittedImages.verificationStatus', 'needs_review']}, 1, 0]}},
            'failed': {'$sum': {'$cond': [{'$eq': ['$submittedImages.verificationStatus', 'failed']}, 1, 0]}},
        }}
    ]
    r = await db.mobile_audit_tasks.aggregate(pipeline).to_list(1)
    d = r[0] if r else {'total': 0, 'verified': 0, 'needs_review': 0, 'failed': 0}
    return {'totalAudits': d['total'], 'verifiedAudits': d['verified'], 'needsReviewAudits': d['needs_review'],
            'failedAudits': d['failed'], 'correctPercentage': round(d['verified'] / d['total'] * 100, 1) if d['total'] else 0}


async def _get_detailed_analytics(
    period: str = 'monthly',
    custom_start: Optional[str] = None,
    custom_end: Optional[str] = None,
    store_id: Optional[str] = None,
) -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    end_date_str = now_utc.strftime('%Y-%m-%d')

    if custom_start and custom_end:
        start_date_str = custom_start
        end_date_str = custom_end
    elif period == 'daily':
        start_date_str = end_date_str
    else:
        start_date_str = (now_utc - timedelta(days=30)).strftime('%Y-%m-%d')

    weekly_start = (now_utc - timedelta(days=7)).strftime('%Y-%m-%d')
    date_filter = build_date_filter(start_date_str, end_date_str)
    store_filter = {'storeId': store_id} if store_id and store_id != 'all' else {}
    date_norm = normalize_date_expr()

    # Status counts
    status_map = await _aggregate_status_counts(date_filter, store_filter)
    total_subs = sum(status_map.values())

    # Store-wise summary
    store_agg = await _aggregate_store_summary(date_filter, store_filter)
    stores = await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1, 'retailHeadName': 1}).to_list(MAX_PAGE_SIZE)
    store_name_map = {s['storeId']: s for s in stores}
    tasks_count = await db.task_templates.count_documents({})

    store_summary = {}
    for sa in store_agg:
        sid = sa['_id']
        st = store_name_map.get(sid, {})
        days_active = max(1, sa['total'] // max(tasks_count, 1))
        store_summary[sid] = {
            'storeName': st.get('name', sid), 'retailHeadName': st.get('retailHeadName', ''),
            'completedTasks': sa['total'], 'totalTasks': tasks_count * max(days_active, 1),
            'completionRate': round(sa['total'] / max(tasks_count * days_active, 1) * 100, 2),
            'approvedTasks': sa['approved'], 'rejectedTasks': sa['rejected'], 'pendingTasks': sa['pending'],
            'onTimeSubmissions': sa['approved'] + sa['rejected'],
            'pendingReviews': sa['pending'],
        }

    # Daily chart (last 7 days)
    daily_range_start = (now_utc - timedelta(days=6)).strftime('%Y-%m-%d')
    daily_date_filter = build_date_filter(daily_range_start, end_date_str)
    daily_chart_data = await _aggregate_chart_data(daily_date_filter, store_filter, date_norm, 7, now_utc)

    # Monthly chart (last 30 days)
    monthly_range_start = (now_utc - timedelta(days=29)).strftime('%Y-%m-%d')
    monthly_date_filter = build_date_filter(monthly_range_start, end_date_str)
    monthly_chart_data = await _aggregate_chart_data(monthly_date_filter, store_filter, date_norm, 30, now_utc)

    return {
        'storeSummary': store_summary,
        'chartData': daily_chart_data,
        'monthlyChartData': monthly_chart_data,
        'totalSubmissions': total_subs,
        'approvedSubmissions': status_map.get('approved', 0),
        'rejectedSubmissions': status_map.get('rejected', 0),
        'pendingSubmissions': status_map.get('pending', 0),
        # Head analytics compat fields
        'onTimeCount': status_map.get('approved', 0) + status_map.get('rejected', 0),
        'lateCount': 0,
        'notSubmittedCount': 0,
        'mobileAuditAnalytics': {
            'weekly': await _aggregate_audit_stats(weekly_start, end_date_str, store_filter),
            'monthly': await _aggregate_audit_stats(start_date_str, end_date_str, store_filter),
        }
    }


@router.get('/export-report')
async def export_admin_report(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    """Export admin report to Excel."""
    require_admin(current_user)

    if period == 'daily':
        start_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        end_date = start_date
    else:
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')

    submissions = await db.submissions.find(
        build_date_filter(start_date, end_date),
        {'_id': 0}
    ).sort('date', -1).to_list(5000)

    headers = ['Date', 'Store ID', 'Store', 'Manager', 'Task', 'Status', 'Rating', 'Submitted At', 'Reviewed By', 'Comments']
    wb, ws = create_styled_workbook('System Report', headers)

    for row_idx, submission in enumerate(submissions, 2):
        ws.cell(row=row_idx, column=1, value=submission.get('date', ''))
        ws.cell(row=row_idx, column=2, value=submission.get('storeId', ''))
        ws.cell(row=row_idx, column=3, value=submission.get('storeName', ''))
        ws.cell(row=row_idx, column=4, value=submission.get('storeManagerName', ''))
        ws.cell(row=row_idx, column=5, value=submission.get('taskTitle', ''))
        ws.cell(row=row_idx, column=6, value=submission.get('status', '').upper())
        ws.cell(row=row_idx, column=7, value=submission.get('rating', 'N/A'))
        ws.cell(row=row_idx, column=8, value=submission.get('submittedAt', ''))
        ws.cell(row=row_idx, column=9, value=submission.get('reviewedBy', 'N/A'))
        ws.cell(row=row_idx, column=10, value=submission.get('comments', ''))

        apply_status_style(ws.cell(row=row_idx, column=6), submission.get('status', 'pending'))

    set_column_widths(ws, {c: (15 if c in ['A', 'B', 'F', 'G'] else 25) for c in 'ABCDEFGHIJ'})
    ws.column_dimensions['J'].width = 40

    filename = f'RetailFlow_System_Report_{period}_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'
    return workbook_to_response(wb, filename)


@router.post('/cleanup-old-photos')
async def manual_cleanup_photos(current_user: User = Depends(get_current_user)):
    """Manually trigger cleanup of photos older than 30 days."""
    require_admin(current_user)

    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')

    count = await db.submissions.count_documents(
        {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}}
    )

    if count > 0:
        result = await db.submissions.update_many(
            {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}},
            {'$set': {'images': [], 'imagesCleanedAt': datetime.now(timezone.utc).isoformat()}}
        )
        return {'success': True, 'message': f'Cleaned up images from {result.modified_count} submissions', 'affected': result.modified_count}

    return {'success': True, 'message': 'No old submissions with images found', 'affected': 0}


@router.get('/yesterday-summary')
async def get_yesterday_summary(
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    current_user: User = Depends(get_current_user)
):
    """Get detailed summary of task completion by store for a given date or date range."""
    require_admin(current_user)
    try:
        return await _build_task_summary(date, start_date, end_date)
    except Exception as e:
        logger.error(f"Yesterday summary error: {e}")
        return {'date': date, 'dateRange': False, 'tasks': [], 'stores': [], 'stats': {},
                'error': str(e)}


def _check_on_time(submission: dict, task: dict) -> bool:
    """Check if a submission was made before the task deadline."""
    if not (task.get('hasDeadline') and task.get('deadlineTime')):
        return True
    try:
        submitted_time = submission.get('submittedAt', '')
        if isinstance(submitted_time, str):
            submitted_dt = datetime.fromisoformat(submitted_time.replace('Z', '+00:00')) if 'T' in submitted_time else datetime.strptime(submitted_time, '%Y-%m-%d %H:%M:%S')
        else:
            submitted_dt = submitted_time
        dh, dm = map(int, task.get('deadlineTime', '23:59').split(':'))
        return (submitted_dt.hour < dh) or (submitted_dt.hour == dh and submitted_dt.minute <= dm)
    except Exception:
        return True


def _is_green(submission: dict, task: dict) -> bool:
    """Return True if a submission qualifies as green."""
    if not submission:
        return False
    approved = submission.get('status') == 'approved'
    return (approved and _check_on_time(submission, task)) if task.get('hasDeadline') else approved


def _audit_verified_count(audit: dict) -> int:
    """Count verified images in an audit."""
    if not audit:
        return 0
    return sum(1 for img in audit.get('submittedImages', [])
               if img.get('verification', {}).get('status') == 'verified' or img.get('verification', {}).get('manuallyApproved'))


async def _build_task_summary(date: str = None, start_date: str = None, end_date: str = None) -> dict:
    """Build task completion summary using MongoDB aggregation instead of Python in-memory joins."""
    import asyncio

    is_range = bool(start_date and end_date)
    if is_range:
        query_start, query_end = start_date, end_date
    else:
        target_date = date or (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%d')
        query_start = query_end = target_date

    start_dt = datetime.strptime(query_start, '%Y-%m-%d')
    end_dt = datetime.strptime(query_end, '%Y-%m-%d')
    total_days = (end_dt - start_dt).days + 1

    date_filter = build_date_filter(query_start, query_end)

    # Phase 1: Parallel fetch of stores, tasks, and aggregated data
    sub_pipeline = [
        {'$match': date_filter},
        {'$project': {'_id': 0, 'storeId': 1, 'taskTemplateId': 1, 'date': 1, 'status': 1, 'submittedAt': 1}},
        {'$group': {
            '_id': {'storeId': '$storeId', 'taskTemplateId': '$taskTemplateId', 'date': '$date'},
            'status': {'$first': '$status'},
            'submittedAt': {'$first': '$submittedAt'},
        }},
    ]
    audit_pipeline = [
        {'$match': date_filter},
        {'$project': {'_id': 0, 'storeId': 1, 'date': 1, 'submittedImages': 1}},
        {'$group': {
            '_id': {'storeId': '$storeId', 'date': '$date'},
            'submittedImages': {'$first': '$submittedImages'},
        }},
    ]

    try:
        stores, tasks, sub_agg, audit_agg = await asyncio.gather(
            db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1, 'retailHeadId': 1, 'retailHeadName': 1, 'retailHeadEmail': 1}).to_list(MAX_PAGE_SIZE),
            db.task_templates.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE),
            db.submissions.aggregate(sub_pipeline, maxTimeMS=15000).to_list(MAX_PAGE_SIZE),
            db.mobile_audit_tasks.aggregate(audit_pipeline, maxTimeMS=15000).to_list(5000),
        )
    except Exception as e:
        logger.warning(f"Task summary aggregation timeout, falling back to simple query: {e}")
        # Fallback: simpler query without aggregation
        stores = await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1, 'retailHeadId': 1, 'retailHeadName': 1, 'retailHeadEmail': 1}).to_list(MAX_PAGE_SIZE)
        tasks = await db.task_templates.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
        sub_agg = []
        audit_agg = []

    # Build lookup maps from aggregated results
    # sub_map: (storeId, taskId, date) -> {status, submittedAt}
    sub_map = {}
    for s in sub_agg:
        key = (s['_id']['storeId'], s['_id']['taskTemplateId'], str(s['_id'].get('date', ''))[:10])
        sub_map[key] = s

    # audit_map: (storeId, date) -> submittedImages
    audit_map = {}
    for a in audit_agg:
        key = (a['_id']['storeId'], str(a['_id'].get('date', ''))[:10])
        audit_map[key] = a.get('submittedImages', [])

    task_list = [{'id': t['id'], 'title': t['title'], 'hasDeadline': t.get('hasDeadline', False),
                  'deadlineTime': t.get('deadlineTime')} for t in tasks]

    if not is_range:
        return _build_single_day_agg(query_start, stores, task_list, sub_map, audit_map)

    date_list = [(start_dt + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(total_days)]
    return _build_range_agg(query_start, query_end, total_days, date_list, stores, task_list, sub_map, audit_map)


def _sub_status(sub_entry: dict, task: dict) -> dict:
    """Build task status from a single aggregated submission entry."""
    if not sub_entry:
        return {
            'taskId': task['id'], 'taskTitle': task['title'],
            'hasDeadline': task.get('hasDeadline', False), 'deadlineTime': task.get('deadlineTime'),
            'submitted': False, 'approved': False, 'onTime': False, 'isGreen': False,
            'submittedAt': '', 'status': '',
        }
    status = sub_entry.get('status', 'pending')
    on_time = _check_on_time(sub_entry, task)
    approved = status == 'approved'
    is_green = (approved and on_time) if task.get('hasDeadline') else approved
    return {
        'taskId': task['id'], 'taskTitle': task['title'],
        'hasDeadline': task.get('hasDeadline', False), 'deadlineTime': task.get('deadlineTime'),
        'submitted': True, 'approved': approved, 'onTime': on_time, 'isGreen': is_green,
        'submittedAt': sub_entry.get('submittedAt', ''), 'status': status,
    }


def _audit_status_from_images(images: list) -> dict:
    """Build audit status from aggregated submitted images."""
    if images is None:
        return {'hasAudit': False, 'totalRequired': 3, 'verified': 0, 'totalSubmitted': 0, 'manuallyApproved': 0, 'isGreen': False}
    vc = sum(1 for img in images if img.get('verification', {}).get('status') == 'verified' or img.get('verification', {}).get('manuallyApproved'))
    return {'hasAudit': True, 'totalRequired': 3, 'verified': vc, 'totalSubmitted': len(images), 'manuallyApproved': 0, 'isGreen': vc >= 3}


def _build_single_day_agg(query_date: str, stores: list, tasks: list, sub_map: dict, audit_map: dict) -> dict:
    store_summaries = []
    for store in stores:
        sid = store['storeId']
        task_statuses = [_sub_status(sub_map.get((sid, t['id'], query_date)), t) for t in tasks]
        audit_images = audit_map.get((sid, query_date))
        store_summaries.append({
            'storeId': sid, 'storeName': store.get('name', 'Unknown'),
            'retailHeadId': store.get('retailHeadId', ''),
            'retailHeadName': store.get('retailHeadName', 'Unknown'),
            'retailHeadEmail': store.get('retailHeadEmail', ''),
            'tasks': task_statuses,
            'mobileAudit': _audit_status_from_images(audit_images),
        })

    total_green = sum(sum(1 for t in s['tasks'] if t['isGreen']) for s in store_summaries)
    total_possible = len(stores) * len(tasks)
    audit_green = sum(1 for s in store_summaries if s['mobileAudit']['isGreen'])
    return {
        'date': query_date, 'dateRange': False,
        'tasks': [{'id': t['id'], 'title': t['title'], 'hasDeadline': t.get('hasDeadline', False)} for t in tasks],
        'stores': store_summaries,
        'stats': {
            'totalStores': len(stores), 'totalTasks': len(tasks),
            'completedTasks': total_green, 'totalPossible': total_possible,
            'completionRate': round((total_green / total_possible * 100) if total_possible > 0 else 0, 1),
            'mobileAuditCompleted': audit_green,
            'mobileAuditRate': round((audit_green / len(stores) * 100) if stores else 0, 1),
        },
    }


def _build_range_agg(query_start: str, query_end: str, total_days: int, date_list: list, stores: list, tasks: list, sub_map: dict, audit_map: dict) -> dict:
    store_summaries = []
    for store in stores:
        sid = store['storeId']
        task_statuses = []
        for task in tasks:
            green_days = 0
            submitted_days = 0
            for d in date_list:
                entry = sub_map.get((sid, task['id'], d))
                if entry:
                    submitted_days += 1
                    status = entry.get('status', '')
                    on_time = _check_on_time(entry, task)
                    is_green = (status == 'approved' and on_time) if task.get('hasDeadline') else status == 'approved'
                    if is_green:
                        green_days += 1
            task_statuses.append({
                'taskId': task['id'], 'taskTitle': task['title'],
                'hasDeadline': task.get('hasDeadline', False),
                'greenDays': green_days, 'submittedDays': submitted_days,
                'totalDays': total_days, 'isGreen': green_days == total_days and total_days > 0,
            })

        audit_green_days = 0
        audit_has_days = 0
        for d in date_list:
            images = audit_map.get((sid, d))
            if images is not None:
                audit_has_days += 1
                vc = sum(1 for img in images if img.get('verification', {}).get('status') == 'verified' or img.get('verification', {}).get('manuallyApproved'))
                if vc >= 3:
                    audit_green_days += 1

        store_summaries.append({
            'storeId': sid, 'storeName': store.get('name', 'Unknown'),
            'retailHeadId': store.get('retailHeadId', ''), 'retailHeadName': store.get('retailHeadName', 'Unknown'),
            'retailHeadEmail': store.get('retailHeadEmail', ''),
            'tasks': task_statuses,
            'mobileAudit': {'greenDays': audit_green_days, 'totalDays': total_days, 'auditDays': audit_has_days,
                            'isGreen': audit_green_days == total_days and total_days > 0},
        })

    total_green = sum(sum(t['greenDays'] for t in s['tasks']) for s in store_summaries)
    total_possible = len(stores) * len(tasks) * total_days
    audit_green = sum(s['mobileAudit']['greenDays'] for s in store_summaries)
    audit_possible = len(stores) * total_days

    return {
        'startDate': query_start, 'endDate': query_end, 'totalDays': total_days, 'dateRange': True,
        'tasks': [{'id': t['id'], 'title': t['title'], 'hasDeadline': t.get('hasDeadline', False)} for t in tasks],
        'stores': store_summaries,
        'stats': {
            'totalStores': len(stores), 'totalTasks': len(tasks), 'totalDays': total_days,
            'completedTasks': total_green, 'totalPossible': total_possible,
            'completionRate': round((total_green / total_possible * 100) if total_possible > 0 else 0, 1),
            'mobileAuditCompleted': audit_green, 'mobileAuditTotal': audit_possible,
            'mobileAuditRate': round((audit_green / audit_possible * 100) if audit_possible > 0 else 0, 1),
        },
    }


# ==================== FAILED AUDIT MANAGEMENT ====================

@router.get('/failed-audits')
async def get_admin_failed_audits(current_user: User = Depends(get_current_user)):
    """Get all unresolved failed mobile audits for admin view.
    Shows store name, IMEI details, and date for audits not yet resolved by retail heads."""
    require_admin(current_user)

    # Get all unresolved failed audits (pending or resolution_submitted but not approved)
    query = {
        'status': {'$in': ['pending', 'resolution_submitted']}
    }

    failed_audits = await db.failed_audit_resolutions.find(query, {'_id': 0}).sort('createdAt', -1).to_list(500)

    # Enrich with additional store and retail head info
    store_ids = list(set(a.get('storeId') for a in failed_audits if a.get('storeId')))
    stores = await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0}).to_list(len(store_ids) or 1)
    store_map = {s['storeId']: s for s in stores}

    # Enrich audit data
    enriched_audits = []
    for audit in failed_audits:
        store = store_map.get(audit.get('storeId'), {})
        enriched_audit = {
            **audit,
            'storeName': store.get('name', audit.get('storeName', 'Unknown')),
            'storeCode': audit.get('storeId', ''),
            'retailHeadName': store.get('retailHeadName', audit.get('retailHeadEmail', 'Unknown')),
            'retailHeadId': store.get('retailHeadId', audit.get('retailHeadId', '')),
        }
        enriched_audits.append(enriched_audit)

    # Calculate stats
    pending_count = len([a for a in failed_audits if a.get('status') == 'pending'])
    awaiting_review = len([a for a in failed_audits if a.get('status') == 'resolution_submitted'])

    return {
        'failedAudits': enriched_audits,
        'stats': {
            'totalUnresolved': len(failed_audits),
            'pending': pending_count,
            'awaitingReview': awaiting_review,
            'uniqueStores': len(set(a.get('storeId') for a in failed_audits))
        }
    }


@router.get('/failed-audits/export')
async def export_failed_audits(current_user: User = Depends(get_current_user)):
    """Export all unresolved failed audits to Excel."""
    require_admin(current_user)

    # Get all unresolved failed audits
    failed_audits = await db.failed_audit_resolutions.find(
        {'status': {'$in': ['pending', 'resolution_submitted']}},
        {'_id': 0}
    ).sort('createdAt', -1).to_list(500)

    # Enrich with store info
    store_ids = list(set(a.get('storeId') for a in failed_audits if a.get('storeId')))
    stores = await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0}).to_list(len(store_ids) or 1)
    store_map = {s['storeId']: s for s in stores}

    headers = ['Date', 'Store Code', 'Store Name', 'Retail Head', 'Model Name', 'Expected IMEI', 'Found IMEIs', 'AI Confidence', 'Status', 'Manager Email', 'Created At']
    wb, ws = create_styled_workbook('Unresolved Failed Audits', headers)

    for row_idx, audit in enumerate(failed_audits, 2):
        store = store_map.get(audit.get('storeId'), {})
        ws.cell(row=row_idx, column=1, value=audit.get('auditDate', ''))
        ws.cell(row=row_idx, column=2, value=audit.get('storeId', ''))
        ws.cell(row=row_idx, column=3, value=store.get('name', audit.get('storeName', 'Unknown')))
        ws.cell(row=row_idx, column=4, value=store.get('retailHeadName', audit.get('retailHeadEmail', 'Unknown')))
        ws.cell(row=row_idx, column=5, value=audit.get('modelName', ''))
        ws.cell(row=row_idx, column=6, value=audit.get('expectedSerial', ''))
        ws.cell(row=row_idx, column=7, value=', '.join(audit.get('foundSerials', [])))
        ws.cell(row=row_idx, column=8, value=f"{audit.get('aiConfidence', 0)}%")
        ws.cell(row=row_idx, column=9, value=audit.get('status', '').upper().replace('_', ' '))
        ws.cell(row=row_idx, column=10, value=audit.get('managerEmail', ''))
        ws.cell(row=row_idx, column=11, value=audit.get('createdAt', ''))

        apply_status_style(ws.cell(row=row_idx, column=9), audit.get('status', 'pending'))

    set_column_widths(ws, {c: (18 if c in ['F', 'G', 'K'] else 15) for c in 'ABCDEFGHIJK'})

    filename = f'Unresolved_Failed_Audits_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'
    return workbook_to_response(wb, filename)


async def _update_original_audit_on_approve(resolution: dict, user_id: str, approval_type: str) -> None:
    """Update the original mobile audit task when a resolution is approved."""
    await db.mobile_audit_tasks.update_one(
        {
            'storeId': resolution.get('storeId'),
            'date': resolution.get('auditDate'),
            'submittedImages.mobileId': resolution.get('mobileId'),
        },
        {
            '$set': {
                'submittedImages.$.verification.status': 'verified',
                'submittedImages.$.verification.manuallyApproved': True,
                'submittedImages.$.verification.approvedBy': user_id,
                'submittedImages.$.verification.approvedAt': datetime.now(timezone.utc).isoformat(),
                'submittedImages.$.verification.approvalType': approval_type,
            }
        },
    )


@router.post('/failed-audits/review')
async def admin_review_failed_audit(
    resolution_id: str,
    action: str,
    note: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Admin reviews a failed audit resolution - can approve or reject directly."""
    require_admin(current_user)

    resolution = await db.failed_audit_resolutions.find_one({'id': resolution_id}, {'_id': 0})
    if not resolution:
        raise HTTPException(status_code=404, detail='Resolution not found')

    if action not in ('approve', 'reject', 'request_resubmit'):
        raise HTTPException(status_code=400, detail='Invalid action. Must be: approve, reject, or request_resubmit')

    now_iso = datetime.now(timezone.utc).isoformat()
    update_data = {
        'reviewedBy': current_user.id,
        'reviewedByEmail': current_user.email,
        'reviewedAt': now_iso,
        'reviewNote': note,
        'updatedAt': now_iso,
    }

    if action == 'approve':
        update_data['status'] = 'approved'
        is_direct = resolution.get('status', '') == 'pending' and not resolution.get('resolutionImageUrl')
        update_data['directApprovalByAdmin'] = is_direct or None
        update_data['approvalType'] = 'direct_admin_verification' if is_direct else 'admin_resolution_reviewed'
        if is_direct:
            logger.info(f"Admin direct approval for resolution {resolution_id}")
        await _update_original_audit_on_approve(resolution, current_user.id, update_data['approvalType'])
    elif action == 'reject':
        update_data['status'] = 'rejected'
    else:
        update_data['status'] = 'pending'
        update_data['resolutionImageUrl'] = None
        update_data['resolutionSubmittedAt'] = None

    await db.failed_audit_resolutions.update_one({'id': resolution_id}, {'$set': update_data})

    return {
        'success': True,
        'message': f'Resolution {action}d successfully by admin',
        'newStatus': update_data.get('status', 'updated'),
        'approvalType': update_data.get('approvalType') if action == 'approve' else None,
    }


@router.post('/failed-audits/approve-all')
async def approve_all_failed_audits(current_user: User = Depends(get_current_user)):
    """Approve ALL unresolved failed audits at once."""
    require_admin(current_user)
    now = datetime.now(timezone.utc).isoformat()
    resolutions = await db.failed_audit_resolutions.find(
        {'status': {'$in': ['pending', 'resolution_submitted']}}, {'_id': 0}
    ).to_list(5000)

    approved = 0
    for res in resolutions:
        await db.failed_audit_resolutions.update_one({'id': res['id']}, {'$set': {
            'status': 'approved', 'reviewedBy': current_user.id,
            'reviewedByEmail': current_user.email, 'reviewedAt': now,
            'reviewNote': 'Bulk approved by admin', 'approvalType': 'admin_bulk_approve',
            'updatedAt': now,
        }})
        await db.mobile_audit_tasks.update_one(
            {'storeId': res.get('storeId'), 'date': res.get('auditDate'),
             'submittedImages.mobileId': res.get('mobileId')},
            {'$set': {
                'submittedImages.$.verification.status': 'verified',
                'submittedImages.$.verification.manuallyApproved': True,
                'submittedImages.$.verification.approvedBy': current_user.id,
                'submittedImages.$.verification.approvedAt': now,
                'submittedImages.$.verification.approvalType': 'admin_bulk_approve',
            }}
        )
        approved += 1

    return {'success': True, 'approved': approved}



# ==================== SAP INTEGRATION ====================

@router.post('/sap/test-connection')
async def test_sap_connection_endpoint(current_user: User = Depends(get_current_user)):
    """Test SAP B1 Service Layer connectivity."""
    require_admin(current_user)
    from services.sap_integration import test_sap_connection
    return await test_sap_connection()


@router.post('/sap/sync')
async def trigger_sap_sync(current_user: User = Depends(get_current_user)):
    """Manually trigger SAP inventory sync."""
    require_admin(current_user)
    from services.sap_integration import sync_sap_inventory
    return await sync_sap_inventory()


def _parse_sap_item(item: dict, idx: int) -> tuple[dict | None, dict | None]:
    """Parse and validate a single SAP inventory item. Returns (doc, error)."""
    whs = item.get('WhsCode', '').strip()
    model = item.get('ItemName', '').strip()
    serial = item.get('MnfSerial', '').strip()

    if not whs or not serial:
        return None, {'index': idx, 'error': 'Missing WhsCode or MnfSerial'}

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    return {
        'id': str(uuid.uuid4()),
        'storeId': whs,
        'modelName': model,
        'serialNumber': serial,
        'uploadDate': today,
        'source': 'sap_push',
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }, None


@router.post('/sap/push-inventory')
async def sap_push_inventory(
    request: dict,
    x_api_key: str = Header(alias='X-API-Key'),
):
    """Receive daily inventory push from SAP.
    Uses X-API-Key header for authentication (no JWT needed).
    Expects: {"items": [{"WhsCode": "S1", "ItemName": "Phone", "MnfSerial": "IMEI123"}, ...]}
    """
    from core.config import SAP_PUSH_API_KEY
    from routes.audit import generate_mobile_audit_tasks

    if not SAP_PUSH_API_KEY or x_api_key != SAP_PUSH_API_KEY:
        raise HTTPException(status_code=401, detail='Invalid API key')

    items = request.get('items', [])
    if not items:
        raise HTTPException(status_code=400, detail='No items provided. Expected {"items": [...]}')

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    await db.mobile_inventory.delete_many({'uploadDate': today, 'source': 'sap_push'})

    inserted = 0
    errors: list[dict] = []
    for idx, item in enumerate(items):
        doc, err = _parse_sap_item(item, idx)
        if err:
            errors.append(err)
            continue
        await db.mobile_inventory.insert_one(doc)
        inserted += 1

    if inserted > 0:
        await generate_mobile_audit_tasks(today)

    return {
        'success': True,
        'message': f'Received {inserted} items, generated audit tasks',
        'date': today,
        'itemsReceived': inserted,
        'errors': errors,
    }





HEAD_FIELD_MAP = {
    'Retail Head': 'retailHeadId',
    'Head Mobile': 'retailHeadMobileId',
    'Accounts Head': 'accountsHeadId',
    'Marketing Head': 'marketingHeadId',
}

# Map head label -> set of reviewerHeadType values that belong to that head purview.
# Empty string / None defaults to Retail Head.
HEAD_REVIEWER_TYPES = {
    'Retail Head': {'', 'head', None},
    'Head Mobile': {'head_mobile'},
    'Accounts Head': {'head_accounts'},
    'Marketing Head': {'head_marketing'},
}

# Map head label -> manager role that reports to that head.
HEAD_MANAGER_ROLE = {
    'Retail Head': 'manager',
    'Head Mobile': 'manager_mobile',
    'Accounts Head': 'manager_accounts',
    'Marketing Head': None,  # marketing has no store-level managers
}


async def _fetch_tracker_data(query_date: str, store_filter: dict = None) -> dict:
    """Fetch all data needed for the daily tracker — parallelized for production."""
    import asyncio

    sf = store_filter or {}
    store_fields = {'_id': 0, 'storeId': 1, 'name': 1}
    for field in HEAD_FIELD_MAP.values():
        store_fields[field] = 1
    stores = await db.stores.find(sf, store_fields).to_list(500)

    # Build head -> stores mapping for ALL head types (head can span multiple labels,
    # so each head node is keyed by (headId, label) to disambiguate).
    head_store_map: dict[tuple[str, str], list] = {}
    for s in stores:
        for label, field in HEAD_FIELD_MAP.items():
            hid = s.get(field) or ''
            if hid:
                head_store_map.setdefault((hid, label), []).append(s)

    head_ids = list({hid for (hid, _) in head_store_map.keys()})
    all_store_ids = [s['storeId'] for s in stores]
    sub_filter = {'date': query_date}
    audit_filter = {'date': query_date}
    conf_filter = {'date': query_date}
    if all_store_ids:
        sub_filter['storeId'] = {'$in': all_store_ids}
        audit_filter['storeId'] = {'$in': all_store_ids}
        conf_filter['storeId'] = {'$in': all_store_ids}

    # Fire all independent queries in parallel
    head_users, managers, task_templates, submissions, audits, confirmations = await asyncio.gather(
        db.users.find({'id': {'$in': head_ids}}, {'_id': 0, 'id': 1, 'email': 1}).to_list(200),
        db.users.find(
            {'role': {'$in': ['manager', 'manager_mobile', 'manager_accounts']}, 'storeId': {'$in': all_store_ids}},
            {'_id': 0, 'id': 1, 'email': 1, 'role': 1, 'storeId': 1}
        ).to_list(2000),
        db.task_templates.find(
            {'$or': [{'isActive': True}, {'isActive': {'$exists': False}}]},
            {'_id': 0, 'id': 1, 'reviewerHeadType': 1}
        ).to_list(500),
        db.submissions.find(sub_filter, {'_id': 0, 'storeId': 1, 'storeManagerId': 1, 'taskTemplateId': 1}).to_list(MAX_PAGE_SIZE),
        db.mobile_audit_tasks.find(audit_filter, {'_id': 0, 'storeId': 1, 'status': 1}).to_list(500),
        db.attendance_confirmations.find(conf_filter, {'_id': 0, 'storeId': 1}).to_list(500),
    )

    # Group task template IDs per head label based on reviewerHeadType
    tasks_per_head: dict[str, set] = {label: set() for label in HEAD_FIELD_MAP}
    for t in task_templates:
        rtype = t.get('reviewerHeadType')
        for label, allowed in HEAD_REVIEWER_TYPES.items():
            if rtype in allowed:
                tasks_per_head[label].add(t['id'])

    # Group managers by storeId AND role
    store_managers_by_role: dict[tuple[str, str], list] = {}
    for m in managers:
        key = (m.get('storeId', ''), m.get('role', ''))
        store_managers_by_role.setdefault(key, []).append(m)

    return {
        'stores': stores,
        'head_store_map': head_store_map,
        'head_email_map': {h['id']: h['email'] for h in head_users},
        'store_managers_by_role': store_managers_by_role,
        'managers': managers,
        'tasks_per_head': tasks_per_head,
        'total_tasks': len(task_templates),
        'store_sub_tasks': _build_submission_index(submissions),
        'audit_status_map': {a['storeId']: a.get('status', '') for a in audits},
        'att_confirmed_stores': {c['storeId'] for c in confirmations},
    }


def _build_submission_index(submissions: list) -> dict[str, set]:
    """Index submissions by storeId -> set of taskTemplateIds submitted."""
    index: dict[str, set] = {}
    for sub in submissions:
        sid = sub.get('storeId', '')
        task_id = sub.get('taskTemplateId') or sub.get('taskId') or ''
        if sid and task_id:
            index.setdefault(sid, set()).add(task_id)
    return index


def _build_store_detail(store: dict, store_mgrs: list, expected_task_ids: set,
                        store_sub_tasks: dict, audit_status_map: dict,
                        att_confirmed_stores: set) -> dict:
    """Build detail dict for a single store under a specific head's purview."""
    sid = store['storeId']
    submitted_ids = store_sub_tasks.get(sid, set()) & expected_task_ids
    tasks_submitted = len(submitted_ids)
    has_submissions = tasks_submitted > 0
    return {
        'storeId': sid, 'storeName': store.get('name', sid),
        'managers': len(store_mgrs),
        'tasksSubmitted': tasks_submitted,
        'expectedTasks': len(expected_task_ids),
        'hasSubmissions': has_submissions,
        'managerEmails': [m['email'] for m in store_mgrs],
        'auditComplete': audit_status_map.get(sid, '') == 'completed',
        'attendanceConfirmed': sid in att_confirmed_stores,
    }


def _build_tracker_result(data: dict) -> list[dict]:
    """Build the per-head tracker result. Each head node is filtered to tasks + managers
    relevant to that head's purview (Retail / Mobile / Accounts / Marketing).
    """
    result = []
    for (hid, label), head_stores in data['head_store_map'].items():
        expected_task_ids = data['tasks_per_head'].get(label, set())
        manager_role = HEAD_MANAGER_ROLE.get(label)

        # Deduplicate stores under this head+label
        seen_stores = set()
        unique_stores = []
        for store in head_stores:
            if store['storeId'] not in seen_stores:
                seen_stores.add(store['storeId'])
                unique_stores.append(store)

        store_details = []
        total_mgrs, sub_stores, audit_done, att_done = 0, 0, 0, 0
        all_pending: list[str] = []

        for store in unique_stores:
            mgrs = data['store_managers_by_role'].get((store['storeId'], manager_role), []) if manager_role else []
            sd = _build_store_detail(store, mgrs, expected_task_ids,
                                     data['store_sub_tasks'], data['audit_status_map'],
                                     data['att_confirmed_stores'])
            store_details.append(sd)
            total_mgrs += sd['managers']
            if sd['hasSubmissions']:
                sub_stores += 1
            else:
                all_pending.extend(sd['managerEmails'])
            if sd['auditComplete']:
                audit_done += 1
            if sd['attendanceConfirmed']:
                att_done += 1

        result.append({
            'retailHeadId': hid,
            'retailHeadEmail': data['head_email_map'].get(hid, hid),
            'headType': label,
            'expectedTasks': len(expected_task_ids),
            'totalStores': len(unique_stores), 'totalManagers': total_mgrs,
            'submittedStores': sub_stores, 'pendingStores': len(unique_stores) - sub_stores,
            'pendingNames': all_pending, 'auditDone': audit_done, 'attendanceDone': att_done,
            'stores': store_details,
        })

    result.sort(key=lambda x: (x['headType'], -x['pendingStores']))
    return result


def _build_global_totals(data: dict) -> dict:
    """Compute de-duplicated global totals across ALL stores (no double counting)."""
    stores = data['stores']
    total_stores = len(stores)
    all_store_ids = {s['storeId'] for s in stores}

    # Managers per role (unique user ids)
    retail_mgrs, mobile_mgrs, accounts_mgrs = set(), set(), set()
    for m in data['managers']:
        if m.get('storeId') not in all_store_ids:
            continue
        role = m.get('role', '')
        mid = m.get('id', '')
        if role == 'manager':
            retail_mgrs.add(mid)
        elif role == 'manager_mobile':
            mobile_mgrs.add(mid)
        elif role == 'manager_accounts':
            accounts_mgrs.add(mid)

    # A store is globally "submitted" if ANY task was submitted for it
    submitted_stores = sum(1 for sid in all_store_ids if data['store_sub_tasks'].get(sid))
    audit_done = sum(1 for sid in all_store_ids if data['audit_status_map'].get(sid, '') == 'completed')
    att_done = sum(1 for sid in all_store_ids if sid in data['att_confirmed_stores'])

    return {
        'totalStores': total_stores,
        'totalManagers': len(retail_mgrs) + len(mobile_mgrs) + len(accounts_mgrs),
        'retailManagers': len(retail_mgrs),
        'mobileManagers': len(mobile_mgrs),
        'accountsManagers': len(accounts_mgrs),
        'submittedStores': submitted_stores,
        'pendingStores': total_stores - submitted_stores,
        'auditDone': audit_done,
        'attendanceDone': att_done,
    }


@router.get('/daily-tracker')
async def daily_tracker(date: str = None, current_user: User = Depends(get_current_user)):
    """Retail-head-wise daily task tracker for admin.

    Response structure:
      - `totals`: de-duplicated company-wide counts (use for top cards).
      - `heads`: per-head nodes, each filtered to tasks + managers for that head's purview.
    """
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')

    ist = datetime.now(timezone.utc) + IST_OFFSET
    query_date = date or ist.strftime('%Y-%m-%d')

    data = await _fetch_tracker_data(query_date)
    return {
        'date': query_date,
        'expectedTasks': data['total_tasks'],
        'totals': _build_global_totals(data),
        'heads': _build_tracker_result(data),
    }



@router.get('/permission-audit')
async def permission_audit(current_user: User = Depends(get_current_user)):
    """Lightweight permission audit — shows which users have access to which stores.

    Fetches all users and stores, builds a role→store mapping entirely server-side.
    Used for compliance reviews and quick access checks.
    """
    require_admin(current_user)
    import asyncio

    users_task = db.users.find({}, {'_id': 0, 'password': 0}).to_list(MAX_PAGE_SIZE)
    stores_task = db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1, 'retailHeadId': 1,
                                       'storeManagerMobileId': 1, 'storeAccountsId': 1}).to_list(MAX_PAGE_SIZE)
    users, stores = await asyncio.gather(users_task, stores_task)

    store_map = {s['storeId']: s.get('name', s['storeId']) for s in stores}
    head_to_stores = {}
    for s in stores:
        hid = s.get('retailHeadId')
        if hid:
            head_to_stores.setdefault(hid, []).append(s['storeId'])

    role_groups = {
        'admins': [], 'power_users': [], 'heads': [],
        'managers': [], 'promoter_incharges': [], 'crm': [],
    }

    for u in users:
        entry = {
            'id': u.get('id', ''),
            'email': u.get('email', ''),
            'role': u.get('role', ''),
        }

        if u['role'] == 'admin':
            entry['access'] = 'All stores (unrestricted)'
            entry['storeCount'] = len(stores)
            role_groups['admins'].append(entry)

        elif u['role'] == 'power_user':
            head_ids = u.get('assignedRetailHeads', [])
            accessible = []
            for hid in head_ids:
                accessible.extend(head_to_stores.get(hid, []))
            accessible = list(set(accessible))
            entry['assignedRetailHeads'] = head_ids
            entry['stores'] = [{'storeId': sid, 'storeName': store_map.get(sid, sid)} for sid in accessible]
            entry['storeCount'] = len(accessible)
            role_groups['power_users'].append(entry)

        elif u['role'] in ('head', 'head_mobile', 'head_marketing', 'head_accounts'):
            assigned = u.get('assignedStores', [])
            entry['stores'] = [{'storeId': sid, 'storeName': store_map.get(sid, sid)} for sid in assigned]
            entry['storeCount'] = len(assigned)
            role_groups['heads'].append(entry)

        elif u['role'] in ('manager', 'manager_mobile', 'manager_accounts'):
            sid = u.get('storeId', '')
            entry['stores'] = [{'storeId': sid, 'storeName': store_map.get(sid, sid)}] if sid else []
            entry['storeCount'] = 1 if sid else 0
            role_groups['managers'].append(entry)

        elif u['role'] == 'promoter_incharge':
            entry['access'] = 'All stores (unrestricted)'
            entry['storeCount'] = len(stores)
            role_groups['promoter_incharges'].append(entry)

        elif u['role'] == 'crm':
            entry['access'] = 'Lead management (no store restriction)'
            entry['storeCount'] = 0
            role_groups['crm'].append(entry)

    # Detect anomalies
    anomalies = []
    for h in role_groups['heads']:
        if h['storeCount'] == 0:
            anomalies.append({'type': 'head_no_stores', 'email': h['email'], 'message': f"Head {h['email']} has 0 assigned stores"})
    for m in role_groups['managers']:
        if m['storeCount'] == 0:
            anomalies.append({'type': 'manager_no_store', 'email': m['email'], 'message': f"Manager {m['email']} has no store assigned"})

    # Orphaned stores (no head assigned)
    stores_with_heads = set()
    for sids in head_to_stores.values():
        stores_with_heads.update(sids)
    orphaned = [{'storeId': s['storeId'], 'storeName': store_map.get(s['storeId'], '')}
                for s in stores if s['storeId'] not in stores_with_heads]
    if orphaned:
        anomalies.append({'type': 'orphaned_stores', 'count': len(orphaned), 'stores': orphaned[:20],
                          'message': f"{len(orphaned)} stores have no retail head assigned"})

    return {
        'totalUsers': len(users),
        'totalStores': len(stores),
        'roleGroups': role_groups,
        'anomalies': anomalies,
        'summary': {
            'admins': len(role_groups['admins']),
            'powerUsers': len(role_groups['power_users']),
            'heads': len(role_groups['heads']),
            'managers': len(role_groups['managers']),
            'promoterIncharges': len(role_groups['promoter_incharges']),
            'crm': len(role_groups['crm']),
        }
    }
