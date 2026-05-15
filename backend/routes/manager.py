"""Store Manager routes - task submission and status."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from datetime import datetime, timezone, timedelta
import base64
import logging
import traceback

from core.security import User, get_current_user
from models.submission import DailySubmission, SubmissionCreate
from core.database import db
from core.config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, GEOFENCE_RADIUS_METERS, IST_OFFSET
from services.geo import calculate_distance_meters

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/manager", tags=["Store Manager"])


MANAGER_ROLES = ['manager', 'manager_mobile', 'manager_accounts']

# Maps manager role to the head reviewer types they handle
MANAGER_ROLE_TO_HEAD_TYPES = {
    'manager': ['head', 'head_marketing'],  # SM handles retail head + marketing tasks
    'manager_mobile': ['head_mobile'],       # SM Mobile handles mobile head tasks
    'manager_accounts': ['head_accounts'],   # SM Accounts handles accounts head tasks
}


def require_manager(current_user: User):
    """Verify user is any manager type."""
    if current_user.role not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail='Manager access required')


async def _fresh_store_id(user: User) -> str:
    """Get the manager's current storeId from DB (JWT claim may be stale)."""
    fresh = await db.users.find_one({'id': user.id}, {'_id': 0, 'storeId': 1})
    return (fresh or {}).get('storeId') or user.storeId or ''


@router.get('/tasks', )
async def get_manager_tasks(current_user: User = Depends(get_current_user)):
    """Get tasks assigned to this manager type."""
    require_manager(current_user)

    store_id = await _fresh_store_id(current_user)

    if current_user.role == 'manager':
        # Regular manager: gets own tasks + legacy tasks + fallback for missing specialized managers
        query = {'$or': [
            {'assignedManagerType': 'manager'},
            {'assignedManagerType': {'$exists': False}},  # legacy tasks
        ]}
        if store_id:
            store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
            if store:
                extra_types = []
                if not store.get('storeManagerMobileId'):
                    extra_types.append('manager_mobile')
                if not store.get('storeAccountsId'):
                    extra_types.append('manager_accounts')
                if extra_types:
                    query['$or'].append({'assignedManagerType': {'$in': extra_types}})
    else:
        # Specialized managers: ONLY see tasks explicitly assigned to them
        query = {'assignedManagerType': current_user.role}

    tasks = await db.task_templates.find(query, {'_id': 0}).to_list(500)
    return await _filter_active_tasks(tasks, store_id, current_user)


async def _filter_active_tasks(tasks: list[dict], store_id: str, user: User) -> list[dict]:
    """Apply frequency rules — weekly + one_time — to filter what the manager sees today."""
    ist_now = datetime.now(timezone.utc) + IST_OFFSET
    today_dow = ist_now.weekday()  # 0=Mon … 6=Sun

    # 1. Drop weekly tasks NOT scheduled for today's day-of-week
    active: list[dict] = []
    one_time_ids: list[str] = []
    for t in tasks:
        freq = t.get('frequency', 'daily')
        if freq == 'weekly':
            allowed_days = t.get('weeklyDays') or []
            if today_dow not in allowed_days:
                continue  # not scheduled today
        elif freq == 'one_time':
            one_time_ids.append(t['id'])
        active.append(t)

    # 2. For one_time tasks: drop if every eligible store already submitted (any status)
    if one_time_ids:
        # Eligible stores depend on assignedManagerType. Manager only sees if their
        # own store has NOT yet submitted; once they submit, the task naturally
        # disappears on next refresh. So this manager check is cheap:
        my_subs = await db.submissions.find(
            {'taskTemplateId': {'$in': one_time_ids}, 'storeId': store_id},
            {'_id': 0, 'taskTemplateId': 1}
        ).to_list(500)
        my_submitted = {s['taskTemplateId'] for s in my_subs}
        active = [t for t in active
                  if t.get('frequency') != 'one_time' or t['id'] not in my_submitted]

    return active


@router.post('/upload-image')
async def upload_image(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Upload an image and return base64 data URL."""
    try:
        require_manager(current_user)

        logger.info(f"Upload image request from user {current_user.id}, file: {file.filename}, content_type: {file.content_type}")

        contents = await file.read()
        logger.info(f"Read {len(contents)} bytes from uploaded file")

        base64_data = base64.b64encode(contents).decode()
        data_url = f"data:{file.content_type};base64,{base64_data}"

        logger.info(f"Successfully created data URL, length: {len(data_url)}")
        return {'imageUrl': data_url}
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Upload image error: {str(e)}\n{traceback.format_exc()}"
        logger.error(error_msg)
        raise HTTPException(status_code=500, detail=f"Image upload failed: {str(e)}")


@router.post('/submit', response_model=DailySubmission)
async def submit_task(submission_data: SubmissionCreate, current_user: User = Depends(get_current_user)):
    """Submit a completed task."""
    try:
        require_manager(current_user)
        logger.info(f"Submit task request from user {current_user.id} for task {submission_data.taskTemplateId}")
        logger.info(f"Location: lat={submission_data.latitude}, lon={submission_data.longitude}")
        logger.info(f"Images count: {len(submission_data.images)}")

        # Always fetch fresh user data from DB for the storeId — JWT claims may be stale
        manager_store_id = await _fresh_store_id(current_user)
        if not manager_store_id:
            raise HTTPException(status_code=400, detail='No store assigned to your account. Contact admin.')

        task = await db.task_templates.find_one({'id': submission_data.taskTemplateId}, {'_id': 0})
        if not task:
            logger.warning(f"Task not found: {submission_data.taskTemplateId}")
            raise HTTPException(status_code=404, detail='Task not found')
        logger.info(f"Found task: {task.get('title')}")

        # Start time enforcement (start times are in IST)
        if task.get('hasStartTime') and task.get('startTime'):
            ist_now = datetime.now(timezone.utc) + IST_OFFSET
            try:
                sh, sm = map(int, task['startTime'].split(':'))
                if (ist_now.hour < sh) or (ist_now.hour == sh and ist_now.minute < sm):
                    raise HTTPException(
                        status_code=400,
                        detail=f"This task cannot be submitted before {task['startTime']} IST. Please try again later."
                    )
            except ValueError:
                pass  # If time format is invalid, skip check

        store = await db.stores.find_one({'storeId': manager_store_id}, {'_id': 0})
        if not store:
            logger.warning(f"Store not found: {manager_store_id}")
            raise HTTPException(status_code=404, detail='Store not found. Your store assignment may have changed — please log out and log back in.')
        logger.info(f"Found store: {store.get('name')}, coords: lat={store.get('latitude')}, lon={store.get('longitude')}")

        # Geo-fencing check
        if store.get('latitude') and store.get('longitude'):
            distance = calculate_distance_meters(
                submission_data.latitude,
                submission_data.longitude,
                store['latitude'],
                store['longitude']
            )
            logger.info(f"Geo-fence check: distance={round(distance)}m, limit={GEOFENCE_RADIUS_METERS}m")

            if distance > GEOFENCE_RADIUS_METERS:
                logger.warning(f"Geo-fence violation: {round(distance)}m > {GEOFENCE_RADIUS_METERS}m")
                raise HTTPException(
                    status_code=400,
                    detail=f'You must be within {GEOFENCE_RADIUS_METERS} meters of the store to submit tasks. Current distance: {round(distance)} meters'
                )
        else:
            logger.info("Store has no coordinates, skipping geo-fence check")

        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

        existing = await db.submissions.find_one({
            'storeManagerId': current_user.id,
            'taskTemplateId': submission_data.taskTemplateId,
            'date': today
        })

        if existing:
            logger.warning(f"Task already submitted today: {submission_data.taskTemplateId}")
            raise HTTPException(status_code=400, detail='Task already submitted today')

        submission = DailySubmission(
            storeManagerId=current_user.id,
            storeManagerName=current_user.email,
            storeId=manager_store_id,
            storeName=store.get('name', 'Unknown Store'),
            taskTemplateId=task['id'],
            taskTitle=task['title'],
            taskDescription=task['description'],
            date=today,
            images=submission_data.images,
            textResponse=submission_data.textResponse,
            textPrompt=task.get('textPrompt'),
            status='pending'
        )

        doc = submission.model_dump()
        doc['submittedAt'] = doc['submittedAt'].isoformat()
        doc['latitude'] = submission_data.latitude
        doc['longitude'] = submission_data.longitude

        await db.submissions.insert_one(doc)
        logger.info(f"Successfully submitted task {submission_data.taskTemplateId}")

        # Telegram: notify reviewer head that submission landed (best-effort)
        try:
            from services import telegram_alerts
            await telegram_alerts.notify_task_completed(
                submission_data.taskTemplateId,
                doc.get('storeId') or current_user.storeId,
                current_user.role,
                current_user.email,
            )
        except Exception as e:
            logger.warning('telegram task_completed notify failed: %s', e)

        return submission
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Submit task error: {str(e)}\n{traceback.format_exc()}"
        logger.error(error_msg)
        raise HTTPException(status_code=500, detail=f"Task submission failed: {str(e)}")


@router.get('/submissions', )
async def get_manager_submissions(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    """Get manager's submission history with pagination."""
    require_manager(current_user)

    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size

    submissions = await db.submissions.find(
        {'storeManagerId': current_user.id},
        {'_id': 0}
    ).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)

    return submissions


@router.get('/today-status')
async def get_today_status(current_user: User = Depends(get_current_user)):
    """Get today's task completion status, filtered by manager type."""
    require_manager(current_user)

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    store_id = await _fresh_store_id(current_user)

    if current_user.role == 'manager':
        task_query = {'$or': [
            {'assignedManagerType': 'manager'},
            {'assignedManagerType': {'$exists': False}},
        ]}
        if store_id:
            store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
            if store:
                extra = []
                if not store.get('storeManagerMobileId'):
                    extra.append('manager_mobile')
                if not store.get('storeAccountsId'):
                    extra.append('manager_accounts')
                if extra:
                    task_query['$or'].append({'assignedManagerType': {'$in': extra}})
    else:
        task_query = {'assignedManagerType': current_user.role}
    tasks = await db.task_templates.find(task_query, {'_id': 0}).to_list(500)
    store_id_for_filter = await _fresh_store_id(current_user)
    tasks = await _filter_active_tasks(tasks, store_id_for_filter, current_user)
    submissions = await db.submissions.find(
        {'storeManagerId': current_user.id, 'date': today},
        {'_id': 0}
    ).limit(MAX_PAGE_SIZE).to_list(MAX_PAGE_SIZE)

    submitted_task_ids = {s['taskTemplateId'] for s in submissions}

    return {
        'totalTasks': len(tasks),
        'completedTasks': len(submissions),
        'pendingTasks': len(tasks) - len(submissions),
        'tasks': [
            {
                **task,
                'isCompleted': task['id'] in submitted_task_ids,
                'submission': next((s for s in submissions if s['taskTemplateId'] == task['id']), None)
            }
            for task in tasks
        ]
    }

# Debug log at module load
import logging
_logger = logging.getLogger(__name__)
_logger.info(f"Manager routes loaded - GEOFENCE_RADIUS_METERS = {GEOFENCE_RADIUS_METERS}")
