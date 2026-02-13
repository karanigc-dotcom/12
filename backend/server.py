from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import jwt
import bcrypt
import base64
import json
import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import openpyxl
import asyncio
from contextlib import asynccontextmanager
from pywebpush import webpush, WebPushException
import httpx
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env', override=False)  # Explicit override=False for Kubernetes compatibility

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# VAPID keys for push notifications
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_CLAIMS_EMAIL = os.environ.get('VAPID_CLAIMS_EMAIL', 'admin@valueplus.com')

app = FastAPI()
api_router = APIRouter(prefix="/api")
security = HTTPBearer()

# JWT configuration - require JWT_SECRET in production, fallback only for development
JWT_SECRET = os.environ.get('JWT_SECRET')
if not JWT_SECRET:
    JWT_SECRET = 'retail-flow-secret-key-change-in-production'
    logging.warning("JWT_SECRET not set in environment. Using default value. Set JWT_SECRET for production!")
JWT_ALGORITHM = 'HS256'

# Pagination defaults
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 500

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    role: str
    storeId: Optional[str] = None
    storeName: Optional[str] = None
    assignedStores: Optional[List[str]] = []
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    email: str
    password: str
    role: str
    storeId: Optional[str] = None
    storeName: Optional[str] = None
    assignedStores: Optional[List[str]] = []

class LoginRequest(BaseModel):
    email: str
    password: str

class LoginResponse(BaseModel):
    token: str
    user: User

class TaskTemplate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    requiresImages: bool
    maxImages: int = 3
    hasDeadline: bool = False
    deadlineTime: Optional[str] = None
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class TaskTemplateCreate(BaseModel):
    title: str
    description: str
    requiresImages: bool
    maxImages: int = 3
    hasDeadline: bool = False
    deadlineTime: Optional[str] = None

class Store(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeId: str
    name: str
    retailHeadId: str
    retailHeadName: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StoreCreate(BaseModel):
    storeId: str
    name: str
    retailHeadId: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None

class MobileInventoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeId: str
    modelName: str
    serialNumber: str
    uploadDate: str  # YYYY-MM-DD
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class MobileAuditTask(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeId: str
    date: str  # YYYY-MM-DD
    assignedMobiles: List[dict]  # [{id, modelName, serialNumber}]
    submittedImages: List[dict] = []  # [{mobileId, imageUrl, submittedAt}]
    status: str = 'pending'  # pending, partial, completed
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class DailySubmission(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeManagerId: str
    storeManagerName: str
    storeId: str
    storeName: str
    taskTemplateId: str
    taskTitle: str
    taskDescription: str
    date: str
    images: List[str] = []
    status: str = 'pending'
    rating: Optional[int] = None
    comments: Optional[str] = None
    reviewedBy: Optional[str] = None
    reviewedAt: Optional[datetime] = None
    submittedAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SubmissionCreate(BaseModel):
    taskTemplateId: str
    images: List[str] = []
    latitude: float
    longitude: float

class ReviewSubmission(BaseModel):
    submissionId: str
    status: str
    rating: int
    comments: str

# Haversine formula to calculate distance between two GPS coordinates
import math

def calculate_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two GPS coordinates in meters using Haversine formula"""
    R = 6371000  # Earth's radius in meters
    
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    
    a = math.sin(delta_phi / 2) ** 2 + \
        math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c

GEOFENCE_RADIUS_METERS = 100  # Store managers must be within 100 meters

# Push notification subscription model
class PushSubscription(BaseModel):
    endpoint: str
    keys: dict

class PushSubscriptionCreate(BaseModel):
    subscription: dict
    userId: str

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())

def create_token(user_id: str, role: str) -> str:
    payload = {
        'user_id': user_id,
        'role': role,
        'exp': datetime.now(timezone.utc) + timedelta(days=7)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user = await db.users.find_one({'id': payload['user_id']}, {'_id': 0, 'password': 0})
        if not user:
            raise HTTPException(status_code=401, detail='User not found')
        return User(**user)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail='Token expired')
    except Exception:
        raise HTTPException(status_code=401, detail='Invalid token')

@api_router.post('/auth/login', response_model=LoginResponse)
async def login(request: LoginRequest):
    user = await db.users.find_one({'email': request.email}, {'_id': 0})
    if not user or not verify_password(request.password, user['password']):
        raise HTTPException(status_code=401, detail='Invalid credentials')
    
    token = create_token(user['id'], user['role'])
    user_obj = User(**{k: v for k, v in user.items() if k != 'password'})
    return LoginResponse(token=token, user=user_obj)

@api_router.get('/auth/me', response_model=User)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user

@api_router.post('/admin/users', response_model=User)
async def create_user(user_data: UserCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    existing = await db.users.find_one({'email': user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail='User already exists')
    
    user_dict = user_data.model_dump()
    user_dict['password'] = hash_password(user_dict['password'])
    user_obj = User(**{k: v for k, v in user_dict.items() if k != 'password'})
    
    doc = user_obj.model_dump()
    doc['password'] = user_dict['password']
    doc['createdAt'] = doc['createdAt'].isoformat()
    
    await db.users.insert_one(doc)
    return user_obj

@api_router.put('/admin/users/{user_id}', response_model=User)
async def update_user(user_id: str, user_data: UserCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    user_dict = user_data.model_dump()
    
    # Only hash password if it's being updated (not empty)
    if user_dict.get('password'):
        user_dict['password'] = hash_password(user_dict['password'])
    else:
        # If password is empty, don't update it
        user_dict.pop('password', None)
    
    # Remove fields that shouldn't be updated
    update_dict = {k: v for k, v in user_dict.items() if k != 'password' or user_dict.get('password')}
    
    await db.users.update_one(
        {'id': user_id},
        {'$set': update_dict}
    )
    
    updated_user = await db.users.find_one({'id': user_id}, {'_id': 0, 'password': 0})
    return User(**updated_user)

@api_router.get('/admin/users', response_model=List[User])
async def get_users(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    # Ensure page_size doesn't exceed maximum
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size
    
    users = await db.users.find({}, {'_id': 0, 'password': 0}).skip(skip).limit(page_size).to_list(page_size)
    return [User(**u) for u in users]

@api_router.delete('/admin/users/{user_id}')
async def delete_user(user_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    await db.users.delete_one({'id': user_id})
    return {'success': True}

@api_router.post('/admin/tasks', response_model=TaskTemplate)
async def create_task(task_data: TaskTemplateCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    task_obj = TaskTemplate(**task_data.model_dump())
    doc = task_obj.model_dump()
    doc['createdAt'] = doc['createdAt'].isoformat()
    
    await db.task_templates.insert_one(doc)
    return task_obj

@api_router.get('/admin/tasks', response_model=List[TaskTemplate])
async def get_tasks(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size
    
    tasks = await db.task_templates.find({}, {'_id': 0}).skip(skip).limit(page_size).to_list(page_size)
    return [TaskTemplate(**t) for t in tasks]

@api_router.put('/admin/tasks/{task_id}', response_model=TaskTemplate)
async def update_task(task_id: str, task_data: TaskTemplateCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    await db.task_templates.update_one(
        {'id': task_id},
        {'$set': task_data.model_dump()}
    )
    
    task = await db.task_templates.find_one({'id': task_id}, {'_id': 0})
    return TaskTemplate(**task)

@api_router.delete('/admin/tasks/{task_id}')
async def delete_task(task_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    await db.task_templates.delete_one({'id': task_id})
    return {'success': True}

@api_router.post('/admin/stores', response_model=Store)
async def create_store(store_data: StoreCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    retail_head = await db.users.find_one({'id': store_data.retailHeadId}, {'_id': 0})
    if not retail_head:
        raise HTTPException(status_code=404, detail='Retail head not found')
    
    store_obj = Store(
        storeId=store_data.storeId,
        name=store_data.name,
        retailHeadId=store_data.retailHeadId,
        retailHeadName=retail_head['email'],
        latitude=store_data.latitude,
        longitude=store_data.longitude
    )
    
    doc = store_obj.model_dump()
    doc['createdAt'] = doc['createdAt'].isoformat()
    
    await db.stores.insert_one(doc)
    
    await db.users.update_one(
        {'id': store_data.retailHeadId},
        {'$addToSet': {'assignedStores': store_data.storeId}}
    )
    
    return store_obj

@api_router.put('/admin/stores/{store_id}', response_model=Store)
async def update_store(store_id: str, store_data: StoreCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    retail_head = await db.users.find_one({'id': store_data.retailHeadId}, {'_id': 0})
    if not retail_head:
        raise HTTPException(status_code=404, detail='Retail head not found')
    
    # Get old store to remove old retail head assignment
    old_store = await db.stores.find_one({'id': store_id}, {'_id': 0})
    if old_store and old_store.get('retailHeadId') != store_data.retailHeadId:
        # Remove store from old retail head
        await db.users.update_one(
            {'id': old_store['retailHeadId']},
            {'$pull': {'assignedStores': old_store['storeId']}}
        )
        # Add store to new retail head
        await db.users.update_one(
            {'id': store_data.retailHeadId},
            {'$addToSet': {'assignedStores': store_data.storeId}}
        )
    
    await db.stores.update_one(
        {'id': store_id},
        {'$set': {
            'storeId': store_data.storeId,
            'name': store_data.name,
            'retailHeadId': store_data.retailHeadId,
            'retailHeadName': retail_head['email'],
            'latitude': store_data.latitude,
            'longitude': store_data.longitude
        }}
    )
    
    updated_store = await db.stores.find_one({'id': store_id}, {'_id': 0})
    return Store(**updated_store)

@api_router.get('/admin/stores', response_model=List[Store])
async def get_stores(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size
    
    stores = await db.stores.find({}, {'_id': 0}).skip(skip).limit(page_size).to_list(page_size)
    return [Store(**s) for s in stores]

@api_router.delete('/admin/stores/{store_id}')
async def delete_store(store_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    await db.stores.delete_one({'id': store_id})
    return {'success': True}

@api_router.get('/admin/analytics')
async def get_admin_analytics(current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    total_users = await db.users.count_documents({})
    total_stores = await db.stores.count_documents({})
    total_tasks = await db.task_templates.count_documents({})
    total_submissions = await db.submissions.count_documents({})
    
    return {
        'totalUsers': total_users,
        'totalStores': total_stores,
        'totalTasks': total_tasks,
        'totalSubmissions': total_submissions
    }

@api_router.get('/admin/all-submissions', response_model=List[DailySubmission])
async def get_all_submissions(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size
    
    submissions = await db.submissions.find({}, {'_id': 0}).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)
    return [DailySubmission(**s) for s in submissions]

@api_router.get('/admin/detailed-analytics')
async def get_admin_detailed_analytics(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    # Get date range - always get 30 days for monthly chart
    end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    weekly_start_date = (datetime.now(timezone.utc) - timedelta(days=7)).strftime('%Y-%m-%d')
    
    # Get all submissions for 30 days
    submissions = await db.submissions.find(
        {'date': {'$gte': start_date, '$lte': end_date}},
        {'_id': 0}
    ).to_list(1000)
    
    # Get all stores
    stores = await db.stores.find({}, {'_id': 0}).to_list(1000)
    
    # Get all tasks
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(1000)
    
    # ============ MOBILE AUDIT ANALYTICS ============
    # Get mobile audit tasks for weekly and monthly periods
    monthly_audit_tasks = await db.mobile_audit_tasks.find(
        {'date': {'$gte': start_date, '$lte': end_date}},
        {'_id': 0}
    ).to_list(5000)
    
    weekly_audit_tasks = [t for t in monthly_audit_tasks if t.get('date', '') >= weekly_start_date]
    
    # Calculate audit statistics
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
    
    # Store-wise summary
    store_summary = {}
    for store in stores:
        store_submissions = [s for s in submissions if s.get('storeId') == store['storeId']]
        completed = len(store_submissions)
        total_expected = len(tasks) * (len(set(s['date'] for s in store_submissions)) if store_submissions else 1)
        
        store_summary[store['storeId']] = {
            'storeName': store['name'],
            'retailHeadName': store['retailHeadName'],
            'completedTasks': completed,
            'totalTasks': total_expected,
            'completionRate': round((completed / total_expected * 100) if total_expected > 0 else 0, 2),
            'approvedTasks': len([s for s in store_submissions if s.get('status') == 'approved']),
            'rejectedTasks': len([s for s in store_submissions if s.get('status') == 'rejected']),
            'pendingTasks': len([s for s in store_submissions if s.get('status') == 'pending'])
        }
    
    # Daily chart data (7 days)
    daily_chart_data = []
    for i in range(7):
        date = (datetime.now(timezone.utc) - timedelta(days=6-i)).strftime('%Y-%m-%d')
        day_submissions = [s for s in submissions if s['date'] == date]
        
        daily_chart_data.append({
            'date': date,
            'completed': len([s for s in day_submissions if s.get('status') in ['approved', 'rejected']]),
            'pending': len([s for s in day_submissions if s.get('status') == 'pending'])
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
        'storeSummary': store_summary,
        'chartData': daily_chart_data,
        'monthlyChartData': monthly_chart_data,
        'totalSubmissions': len(submissions),
        'approvedSubmissions': len([s for s in submissions if s.get('status') == 'approved']),
        'rejectedSubmissions': len([s for s in submissions if s.get('status') == 'rejected']),
        'pendingSubmissions': len([s for s in submissions if s.get('status') == 'pending']),
        'mobileAuditAnalytics': {
            'weekly': weekly_audit_stats,
            'monthly': monthly_audit_stats
        }
    }


@api_router.get('/manager/tasks', response_model=List[TaskTemplate])
async def get_manager_tasks(current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(1000)
    return [TaskTemplate(**t) for t in tasks]

@api_router.post('/manager/upload-image')
async def upload_image(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    contents = await file.read()
    base64_encoded = base64.b64encode(contents).decode('utf-8')
    image_url = f"data:{file.content_type};base64,{base64_encoded}"
    
    return {'imageUrl': image_url}

@api_router.post('/manager/submit', response_model=DailySubmission)
async def submit_task(submission_data: SubmissionCreate, current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    task = await db.task_templates.find_one({'id': submission_data.taskTemplateId}, {'_id': 0})
    if not task:
        raise HTTPException(status_code=404, detail='Task not found')
    
    # Verify manager's location against store's geo-tagged location
    store = await db.stores.find_one({'storeId': current_user.storeId}, {'_id': 0})
    if store and store.get('latitude') and store.get('longitude'):
        store_lat = store['latitude']
        store_lon = store['longitude']
        user_lat = submission_data.latitude
        user_lon = submission_data.longitude
        
        distance = calculate_distance_meters(user_lat, user_lon, store_lat, store_lon)
        
        if distance > GEOFENCE_RADIUS_METERS:
            raise HTTPException(
                status_code=403, 
                detail=f'You must be within {GEOFENCE_RADIUS_METERS} meters of the store to submit tasks. Current distance: {int(distance)} meters'
            )
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    existing = await db.submissions.find_one({
        'storeManagerId': current_user.id,
        'taskTemplateId': submission_data.taskTemplateId,
        'date': today
    })
    
    if existing:
        raise HTTPException(status_code=400, detail='Task already submitted today')
    
    submission_obj = DailySubmission(
        storeManagerId=current_user.id,
        storeManagerName=current_user.email,
        storeId=current_user.storeId or '',
        storeName=current_user.storeName or '',
        taskTemplateId=submission_data.taskTemplateId,
        taskTitle=task['title'],
        taskDescription=task['description'],
        date=today,
        images=submission_data.images
    )
    
    doc = submission_obj.model_dump()
    doc['submittedAt'] = doc['submittedAt'].isoformat()
    # Store the submission location for audit purposes
    doc['submissionLocation'] = {
        'latitude': submission_data.latitude,
        'longitude': submission_data.longitude
    }
    
    await db.submissions.insert_one(doc)
    return submission_obj

@api_router.get('/manager/submissions', response_model=List[DailySubmission])
async def get_manager_submissions(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size
    
    submissions = await db.submissions.find(
        {'storeManagerId': current_user.id},
        {'_id': 0}
    ).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)
    
    return [DailySubmission(**s) for s in submissions]

@api_router.get('/manager/today-status')
async def get_today_status(current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    tasks = await db.task_templates.find({}, {'_id': 0}).limit(MAX_PAGE_SIZE).to_list(MAX_PAGE_SIZE)
    submissions = await db.submissions.find(
        {'storeManagerId': current_user.id, 'date': today},
        {'_id': 0}
    ).limit(MAX_PAGE_SIZE).to_list(MAX_PAGE_SIZE)
    
    submitted_task_ids = {s['taskTemplateId'] for s in submissions}
    
    return {
        'totalTasks': len(tasks),
        'completedTasks': len(submissions),
        'pendingTasks': len(tasks) - len(submissions),
        'submittedTaskIds': list(submitted_task_ids)
    }

@api_router.get('/head/submissions', response_model=List[DailySubmission])
async def get_head_submissions(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size
    
    submissions = await db.submissions.find(
        {'storeId': {'$in': current_user.assignedStores or []}},
        {'_id': 0}
    ).sort('submittedAt', -1).skip(skip).limit(page_size).to_list(page_size)
    
    return [DailySubmission(**s) for s in submissions]

@api_router.post('/head/review')
async def review_submission(review_data: ReviewSubmission, current_user: User = Depends(get_current_user)):
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    await db.submissions.update_one(
        {'id': review_data.submissionId},
        {'$set': {
            'status': review_data.status,
            'rating': review_data.rating,
            'comments': review_data.comments,
            'reviewedBy': current_user.email,
            'reviewedAt': datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return {'success': True}

@api_router.get('/head/analytics')
async def get_head_analytics(period: str = 'daily', current_user: User = Depends(get_current_user)):
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    if period == 'daily':
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        submissions = await db.submissions.find(
            {'storeId': {'$in': current_user.assignedStores or []}, 'date': today},
            {'_id': 0}
        ).limit(MAX_PAGE_SIZE).to_list(MAX_PAGE_SIZE)
    else:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
        submissions = await db.submissions.find(
            {'storeId': {'$in': current_user.assignedStores or []}, 'date': {'$gte': start_date}},
            {'_id': 0}
        ).limit(5000).to_list(5000)  # Higher limit for analytics aggregation
    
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

@api_router.get('/head/detailed-analytics')
async def get_head_detailed_analytics(period: str = 'daily', current_user: User = Depends(get_current_user)):
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    # Always get 30 days of data for monthly chart
    end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    weekly_start_date = (datetime.now(timezone.utc) - timedelta(days=7)).strftime('%Y-%m-%d')
    
    # Get all task templates
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(1000)
    
    # Get all submissions for assigned stores (30 days)
    submissions = await db.submissions.find(
        {
            'storeId': {'$in': current_user.assignedStores or []},
            'date': {'$gte': start_date, '$lte': end_date}
        },
        {'_id': 0}
    ).to_list(1000)
    
    # Get store managers for assigned stores
    managers = await db.users.find(
        {'role': 'manager', 'storeId': {'$in': current_user.assignedStores or []}},
        {'_id': 0}
    ).to_list(1000)
    
    # ============ MOBILE AUDIT ANALYTICS ============
    # Get mobile audit tasks for weekly and monthly periods (only for assigned stores)
    monthly_audit_tasks = await db.mobile_audit_tasks.find(
        {
            'storeId': {'$in': current_user.assignedStores or []},
            'date': {'$gte': start_date, '$lte': end_date}
        },
        {'_id': 0}
    ).to_list(5000)
    
    weekly_audit_tasks = [t for t in monthly_audit_tasks if t.get('date', '') >= weekly_start_date]
    
    # Calculate audit statistics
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
    
    # Calculate on-time vs late submissions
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
    
    # Store-wise completion summary
    store_summary = {}
    for store_id in current_user.assignedStores or []:
        store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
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

@api_router.get('/head/export-report')
async def export_head_report(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    # Get date range
    if period == 'daily':
        start_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        end_date = start_date
    else:
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    
    # Get all data
    submissions = await db.submissions.find(
        {
            'storeId': {'$in': current_user.assignedStores or []},
            'date': {'$gte': start_date, '$lte': end_date}
        },
        {'_id': 0}
    ).sort('date', -1).to_list(1000)
    
    # Create Excel workbook
    wb = Workbook()
    ws = wb.active
    ws.title = 'Task Report'
    
    # Header styling
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    # Headers
    headers = ['Date', 'Store', 'Manager', 'Task', 'Status', 'Rating', 'Submitted At', 'Reviewed By', 'Comments']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Data rows
    for row_idx, submission in enumerate(submissions, 2):
        ws.cell(row=row_idx, column=1, value=submission.get('date', ''))
        ws.cell(row=row_idx, column=2, value=submission.get('storeName', ''))
        ws.cell(row=row_idx, column=3, value=submission.get('storeManagerName', ''))
        ws.cell(row=row_idx, column=4, value=submission.get('taskTitle', ''))
        ws.cell(row=row_idx, column=5, value=submission.get('status', '').upper())
        ws.cell(row=row_idx, column=6, value=submission.get('rating', 'N/A'))
        ws.cell(row=row_idx, column=7, value=submission.get('submittedAt', ''))
        ws.cell(row=row_idx, column=8, value=submission.get('reviewedBy', 'N/A'))
        ws.cell(row=row_idx, column=9, value=submission.get('comments', ''))
        
        # Status color coding
        status_cell = ws.cell(row=row_idx, column=5)
        if submission.get('status') == 'approved':
            status_cell.fill = PatternFill(start_color='ECFDF5', end_color='ECFDF5', fill_type='solid')
            status_cell.font = Font(color='10B981', bold=True)
        elif submission.get('status') == 'rejected':
            status_cell.fill = PatternFill(start_color='FEF2F2', end_color='FEF2F2', fill_type='solid')
            status_cell.font = Font(color='EF4444', bold=True)
        else:
            status_cell.fill = PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid')
            status_cell.font = Font(color='F59E0B', bold=True)
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 12
    ws.column_dimensions['B'].width = 20
    ws.column_dimensions['C'].width = 25
    ws.column_dimensions['D'].width = 30
    ws.column_dimensions['E'].width = 12
    ws.column_dimensions['F'].width = 10
    ws.column_dimensions['G'].width = 20
    ws.column_dimensions['H'].width = 25
    ws.column_dimensions['I'].width = 40
    
    # Save to bytes
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    filename = f'RetailFlow_Report_{period}_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )

@api_router.post('/admin/bulk-upload-users')
async def bulk_upload_users(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        results = {
            'success': [],
            'errors': [],
            'total': 0
        }
        
        # Expected columns: Email, Password, Role, StoreId, StoreName
        headers = [cell.value for cell in ws[1]]
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):  # Skip empty rows
                continue
            
            results['total'] += 1
            
            try:
                email = str(row[0]).strip() if row[0] else None
                password = str(row[1]).strip() if row[1] else None
                role = str(row[2]).strip().lower() if row[2] else 'manager'
                store_id = str(row[3]).strip() if row[3] and len(row) > 3 else None
                store_name = str(row[4]).strip() if row[4] and len(row) > 4 else None
                
                if not email or not password:
                    results['errors'].append({
                        'row': row_idx,
                        'email': email or 'N/A',
                        'error': 'Email and password are required'
                    })
                    continue
                
                # Check if user already exists
                existing = await db.users.find_one({'email': email})
                if existing:
                    results['errors'].append({
                        'row': row_idx,
                        'email': email,
                        'error': 'User already exists'
                    })
                    continue
                
                # Create user
                user_dict = {
                    'email': email,
                    'password': hash_password(password),
                    'role': role,
                    'storeId': store_id,
                    'storeName': store_name,
                    'assignedStores': [],
                    'id': str(uuid.uuid4()),
                    'createdAt': datetime.now(timezone.utc).isoformat()
                }
                
                await db.users.insert_one(user_dict)
                results['success'].append({
                    'row': row_idx,
                    'email': email,
                    'role': role
                })
                
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'email': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')

@api_router.post('/admin/bulk-upload-stores')
async def bulk_upload_stores(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        results = {
            'success': [],
            'errors': [],
            'total': 0
        }
        
        # Expected columns: StoreId, Name, RetailHeadEmail, Latitude (optional), Longitude (optional)
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):  # Skip empty rows
                continue
            
            results['total'] += 1
            
            try:
                store_id = str(row[0]).strip() if row[0] else None
                name = str(row[1]).strip() if row[1] else None
                retail_head_email = str(row[2]).strip() if row[2] else None
                latitude = float(row[3]) if len(row) > 3 and row[3] else None
                longitude = float(row[4]) if len(row) > 4 and row[4] else None
                
                if not store_id or not name or not retail_head_email:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id or 'N/A',
                        'error': 'StoreId, Name, and RetailHeadEmail are required'
                    })
                    continue
                
                # Find retail head by email
                retail_head = await db.users.find_one({'email': retail_head_email, 'role': 'head'}, {'_id': 0})
                if not retail_head:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Retail head with email {retail_head_email} not found'
                    })
                    continue
                
                # Check if store already exists
                existing = await db.stores.find_one({'storeId': store_id})
                if existing:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': 'Store already exists'
                    })
                    continue
                
                # Create store with coordinates
                store_dict = {
                    'id': str(uuid.uuid4()),
                    'storeId': store_id,
                    'name': name,
                    'retailHeadId': retail_head['id'],
                    'retailHeadName': retail_head['email'],
                    'latitude': latitude,
                    'longitude': longitude,
                    'createdAt': datetime.now(timezone.utc).isoformat()
                }
                
                await db.stores.insert_one(store_dict)
                
                # Update retail head's assigned stores
                await db.users.update_one(
                    {'id': retail_head['id']},
                    {'$addToSet': {'assignedStores': store_id}}
                )
                
                results['success'].append({
                    'row': row_idx,
                    'storeId': store_id,
                    'name': name
                })
                
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeId': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')

@api_router.post('/admin/bulk-update-coordinates')
async def bulk_update_coordinates(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk update coordinates for existing stores"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        results = {
            'success': [],
            'errors': [],
            'total': 0
        }
        
        # Expected columns: StoreId, Latitude, Longitude
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):  # Skip empty rows
                continue
            
            results['total'] += 1
            
            try:
                store_id = str(row[0]).strip() if row[0] else None
                latitude = float(row[1]) if row[1] else None
                longitude = float(row[2]) if row[2] else None
                
                if not store_id:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': 'N/A',
                        'error': 'StoreId is required'
                    })
                    continue
                
                if latitude is None or longitude is None:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': 'Both Latitude and Longitude are required'
                    })
                    continue
                
                # Validate coordinates
                if not (-90 <= latitude <= 90):
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Invalid latitude: {latitude}. Must be between -90 and 90'
                    })
                    continue
                
                if not (-180 <= longitude <= 180):
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Invalid longitude: {longitude}. Must be between -180 and 180'
                    })
                    continue
                
                # Find and update store
                result = await db.stores.update_one(
                    {'storeId': store_id},
                    {'$set': {'latitude': latitude, 'longitude': longitude}}
                )
                
                if result.matched_count == 0:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Store with ID {store_id} not found'
                    })
                    continue
                
                results['success'].append({
                    'row': row_idx,
                    'storeId': store_id,
                    'latitude': latitude,
                    'longitude': longitude
                })
                
            except ValueError as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeId': str(row[0]) if row[0] else 'N/A',
                    'error': f'Invalid number format: {str(e)}'
                })
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeId': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')

@api_router.get('/admin/export-stores-for-coordinates')
async def export_stores_for_coordinates(current_user: User = Depends(get_current_user)):
    """Export existing stores to Excel for adding coordinates"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    stores = await db.stores.find({}, {'_id': 0}).to_list(1000)
    
    wb = Workbook()
    ws = wb.active
    ws.title = 'Store Coordinates'
    
    # Header styling
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    headers = ['StoreId', 'Latitude', 'Longitude', 'StoreName (Reference)']
    ws.append(headers)
    
    # Add existing stores with current coordinates (if any)
    for store in stores:
        ws.append([
            store.get('storeId', ''),
            store.get('latitude', ''),
            store.get('longitude', ''),
            store.get('name', '')
        ])
    
    # Style headers
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Add note about reference column
    ws.cell(row=1, column=4).comment = openpyxl.comments.Comment(
        'This column is for reference only - it will not be updated', 'System'
    )
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 25
    
    # Save to bytes
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=stores_coordinates.xlsx'}
    )

@api_router.get('/admin/download-template/{template_type}')
async def download_template(template_type: str, current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    wb = Workbook()
    ws = wb.active
    
    # Header styling
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    if template_type == 'users':
        ws.title = 'Users Template'
        headers = ['Email', 'Password', 'Role', 'StoreId', 'StoreName']
        ws.append(headers)
        
        # Example rows
        ws.append(['manager1@store.com', 'password123', 'manager', 'STR001', 'Downtown Store'])
        ws.append(['manager2@store.com', 'password123', 'manager', 'STR002', 'Uptown Store'])
        ws.append(['head1@store.com', 'password123', 'head', '', ''])
        
    elif template_type == 'stores':
        ws.title = 'Stores Template'
        headers = ['StoreId', 'Name', 'RetailHeadEmail', 'Latitude', 'Longitude']
        ws.append(headers)
        
        # Example rows with sample coordinates (Lucknow area)
        ws.append(['STR001', 'Downtown Store', 'head@retailflow.com', 26.8467, 80.9462])
        ws.append(['STR002', 'Uptown Store', 'head@retailflow.com', 26.8500, 80.9500])
        ws.append(['STR003', 'Mall Store', 'head@retailflow.com', 26.8550, 80.9550])
    
    else:
        raise HTTPException(status_code=400, detail='Invalid template type')
    
    # Style headers
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Adjust column widths
    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            if cell.value:
                max_length = max(max_length, len(str(cell.value)))
        ws.column_dimensions[column_letter].width = max_length + 2
    
    # Save to bytes
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    filename = f'{template_type}_template.xlsx'
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )
async def get_admin_detailed_analytics(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    # Get date range
    if period == 'daily':
        start_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        end_date = start_date
    else:
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    
    # Get all submissions
    submissions = await db.submissions.find(
        {'date': {'$gte': start_date, '$lte': end_date}},
        {'_id': 0}
    ).to_list(1000)
    
    # Get all stores
    stores = await db.stores.find({}, {'_id': 0}).to_list(1000)
    
    # Get all tasks
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(1000)
    
    # Store-wise summary
    store_summary = {}
    for store in stores:
        store_submissions = [s for s in submissions if s.get('storeId') == store['storeId']]
        completed = len(store_submissions)
        total_expected = len(tasks) * (len(set(s['date'] for s in store_submissions)) if store_submissions else 1)
        
        store_summary[store['storeId']] = {
            'storeName': store['name'],
            'retailHeadName': store['retailHeadName'],
            'completedTasks': completed,
            'totalTasks': total_expected,
            'completionRate': round((completed / total_expected * 100) if total_expected > 0 else 0, 2),
            'approvedTasks': len([s for s in store_submissions if s.get('status') == 'approved']),
            'rejectedTasks': len([s for s in store_submissions if s.get('status') == 'rejected']),
            'pendingTasks': len([s for s in store_submissions if s.get('status') == 'pending'])
        }
    
    # Daily chart data
    chart_data = []
    for i in range(7):
        date = (datetime.now(timezone.utc) - timedelta(days=6-i)).strftime('%Y-%m-%d')
        day_submissions = [s for s in submissions if s['date'] == date]
        
        chart_data.append({
            'date': date,
            'completed': len([s for s in day_submissions if s.get('status') in ['approved', 'rejected']]),
            'pending': len([s for s in day_submissions if s.get('status') == 'pending'])
        })
    
    return {
        'storeSummary': store_summary,
        'chartData': chart_data,
        'totalSubmissions': len(submissions),
        'approvedSubmissions': len([s for s in submissions if s.get('status') == 'approved']),
        'rejectedSubmissions': len([s for s in submissions if s.get('status') == 'rejected']),
        'pendingSubmissions': len([s for s in submissions if s.get('status') == 'pending'])
    }

@api_router.get('/admin/export-report')
async def export_admin_report(period: str = 'monthly', current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    # Get date range
    if period == 'daily':
        start_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        end_date = start_date
    else:
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    
    # Get all submissions
    submissions = await db.submissions.find(
        {'date': {'$gte': start_date, '$lte': end_date}},
        {'_id': 0}
    ).sort('date', -1).to_list(1000)
    
    # Create Excel workbook
    wb = Workbook()
    ws = wb.active
    ws.title = 'System Report'
    
    # Header styling
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    # Headers
    headers = ['Date', 'Store ID', 'Store', 'Manager', 'Task', 'Status', 'Rating', 'Submitted At', 'Reviewed By', 'Comments']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    # Data rows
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
        
        # Status color coding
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
    
    # Adjust column widths
    for col in ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']:
        ws.column_dimensions[col].width = 15 if col in ['A', 'B', 'F', 'G'] else 25
    ws.column_dimensions['J'].width = 40
    
    # Save to bytes
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    filename = f'RetailFlow_System_Report_{period}_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )

# Background task to cleanup old photos (older than 30 days)
async def cleanup_old_photos():
    """Remove images from submissions older than 30 days"""
    while True:
        try:
            cutoff_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
            
            # Find submissions older than 30 days with images
            old_submissions = await db.submissions.find(
                {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}}
            ).to_list(1000)
            
            if old_submissions:
                # Update submissions to remove images
                result = await db.submissions.update_many(
                    {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}},
                    {'$set': {'images': [], 'imagesCleanedAt': datetime.now(timezone.utc).isoformat()}}
                )
                logger.info(f"Cleaned up images from {result.modified_count} submissions older than 30 days")
            
        except Exception as e:
            logger.error(f"Error during photo cleanup: {e}")
        
        # Run cleanup once per day (86400 seconds)
        await asyncio.sleep(86400)

# Manual endpoint to trigger cleanup (for admin)
@api_router.post('/admin/cleanup-old-photos')
async def manual_cleanup_photos(current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    cutoff_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
    
    # Count submissions that will be affected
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

# ============ MOBILE INVENTORY & AUDIT ENDPOINTS ============

@api_router.post('/admin/upload-mobile-inventory')
async def upload_mobile_inventory(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Upload daily mobile inventory stock sheet"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        
        results = {
            'success': [],
            'errors': [],
            'total': 0,
            'date': today
        }
        
        # Delete previous inventory for today (replace mode)
        await db.mobile_inventory.delete_many({'uploadDate': today})
        
        # Expected columns: StoreCode, ModelName, SerialNumber
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            
            results['total'] += 1
            
            try:
                store_code = str(row[0]).strip() if row[0] else None
                model_name = str(row[1]).strip() if row[1] else None
                serial_number = str(row[2]).strip() if row[2] else None
                
                if not store_code or not model_name or not serial_number:
                    results['errors'].append({
                        'row': row_idx,
                        'error': 'StoreCode, ModelName, and SerialNumber are required'
                    })
                    continue
                
                # Verify store exists
                store = await db.stores.find_one({'storeId': store_code})
                if not store:
                    results['errors'].append({
                        'row': row_idx,
                        'storeCode': store_code,
                        'error': f'Store {store_code} not found'
                    })
                    continue
                
                # Insert inventory item
                inventory_item = {
                    'id': str(uuid.uuid4()),
                    'storeId': store_code,
                    'modelName': model_name,
                    'serialNumber': serial_number,
                    'uploadDate': today,
                    'createdAt': datetime.now(timezone.utc).isoformat()
                }
                
                await db.mobile_inventory.insert_one(inventory_item)
                results['success'].append({
                    'row': row_idx,
                    'storeCode': store_code,
                    'model': model_name,
                    'serial': serial_number
                })
                
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'error': str(e)
                })
        
        # After uploading inventory, generate audit tasks for all stores
        await generate_mobile_audit_tasks(today)
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')

async def generate_mobile_audit_tasks(date: str):
    """Generate random mobile audit tasks for each store"""
    import random
    
    # Get all stores
    stores = await db.stores.find({}, {'_id': 0}).to_list(1000)
    
    for store in stores:
        store_id = store['storeId']
        
        # Get inventory for this store today
        inventory = await db.mobile_inventory.find(
            {'storeId': store_id, 'uploadDate': date},
            {'_id': 0}
        ).to_list(1000)
        
        if len(inventory) < 3:
            continue  # Skip stores with less than 3 phones
        
        # Randomly select 3 phones
        selected_mobiles = random.sample(inventory, 3)
        
        # Check if audit task already exists for today
        existing = await db.mobile_audit_tasks.find_one({
            'storeId': store_id,
            'date': date
        })
        
        if existing:
            # Update existing task with new mobiles
            await db.mobile_audit_tasks.update_one(
                {'storeId': store_id, 'date': date},
                {'$set': {
                    'assignedMobiles': [
                        {'id': m['id'], 'modelName': m['modelName'], 'serialNumber': m['serialNumber']}
                        for m in selected_mobiles
                    ],
                    'status': 'pending',
                    'submittedImages': []
                }}
            )
        else:
            # Create new audit task
            audit_task = {
                'id': str(uuid.uuid4()),
                'storeId': store_id,
                'date': date,
                'assignedMobiles': [
                    {'id': m['id'], 'modelName': m['modelName'], 'serialNumber': m['serialNumber']}
                    for m in selected_mobiles
                ],
                'submittedImages': [],
                'status': 'pending',
                'createdAt': datetime.now(timezone.utc).isoformat()
            }
            await db.mobile_audit_tasks.insert_one(audit_task)

@api_router.get('/admin/mobile-inventory')
async def get_mobile_inventory(date: str = None, store_id: str = None, current_user: User = Depends(get_current_user)):
    """Get mobile inventory for admin"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    query = {}
    if date:
        query['uploadDate'] = date
    if store_id:
        query['storeId'] = store_id
    
    inventory = await db.mobile_inventory.find(query, {'_id': 0}).to_list(1000)
    return inventory

@api_router.get('/admin/mobile-inventory-stats')
async def get_mobile_inventory_stats(current_user: User = Depends(get_current_user)):
    """Get mobile inventory statistics"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    # Get today's inventory count by store
    pipeline = [
        {'$match': {'uploadDate': today}},
        {'$group': {'_id': '$storeId', 'count': {'$sum': 1}}}
    ]
    store_counts = await db.mobile_inventory.aggregate(pipeline).to_list(100)
    
    # Get today's audit task status
    audit_tasks = await db.mobile_audit_tasks.find({'date': today}, {'_id': 0}).to_list(100)
    
    return {
        'date': today,
        'totalPhones': sum(s['count'] for s in store_counts),
        'storeInventory': {s['_id']: s['count'] for s in store_counts},
        'auditTasks': len(audit_tasks),
        'completedAudits': len([t for t in audit_tasks if t['status'] == 'completed']),
        'pendingAudits': len([t for t in audit_tasks if t['status'] in ['pending', 'partial']])
    }

@api_router.get('/admin/download-inventory-template')
async def download_inventory_template(current_user: User = Depends(get_current_user)):
    """Download mobile inventory Excel template"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    wb = Workbook()
    ws = wb.active
    ws.title = 'Mobile Inventory'
    
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    headers = ['StoreCode', 'ModelName', 'SerialNumber']
    ws.append(headers)
    
    # Example rows
    ws.append(['STR001', 'iPhone 15 Pro', 'IMEI123456789'])
    ws.append(['STR001', 'Samsung Galaxy S24', 'IMEI987654321'])
    ws.append(['STR002', 'iPhone 15', 'IMEI111222333'])
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 25
    ws.column_dimensions['C'].width = 20
    
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=mobile_inventory_template.xlsx'}
    )

@api_router.get('/manager/mobile-audit')
async def get_manager_mobile_audit(current_user: User = Depends(get_current_user)):
    """Get today's mobile audit task for store manager"""
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    audit_task = await db.mobile_audit_tasks.find_one(
        {'storeId': current_user.storeId, 'date': today},
        {'_id': 0}
    )
    
    if not audit_task:
        return {'hasAudit': False, 'message': 'No mobile audit assigned for today'}
    
    return {
        'hasAudit': True,
        'auditTask': audit_task
    }

async def verify_serial_number_in_image(image_url: str, expected_serial: str) -> dict:
    """Use OpenAI Vision to verify if the image contains the expected serial number"""
    try:
        # Check if it's a base64 data URL or a regular URL
        if image_url.startswith('data:'):
            # Extract base64 data from data URL
            # Format: data:image/jpeg;base64,/9j/4AAQ...
            try:
                header, image_base64 = image_url.split(',', 1)
            except ValueError:
                return {'verified': False, 'error': 'Invalid image data URL format', 'confidence': 0}
        else:
            # Download the image from URL
            async with httpx.AsyncClient() as client:
                response = await client.get(image_url, timeout=30.0)
                if response.status_code != 200:
                    return {'verified': False, 'error': 'Could not download image', 'confidence': 0}
                
                image_data = response.content
                image_base64 = base64.b64encode(image_data).decode('utf-8')
        
        # Initialize LlmChat with OpenAI Vision
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            logger.error("EMERGENT_LLM_KEY not found")
            return {'verified': False, 'error': 'AI verification not configured', 'confidence': 0}
        
        chat = LlmChat(
            api_key=api_key,
            session_id=f"audit-verify-{uuid.uuid4()}",
            system_message="""You are a serial number verification assistant. Your job is to:
1. Look at the image of a mobile phone
2. Find any serial numbers, IMEI numbers, or identification codes visible in the image
3. Check if the expected serial number is present in the image
4. Respond in JSON format only."""
        ).with_model("openai", "gpt-4o")
        
        # Create message with image
        image_content = ImageContent(image_base64=image_base64)
        
        user_message = UserMessage(
            text=f"""Analyze this image of a mobile phone and check if you can see the serial number: "{expected_serial}"

Look for:
- Serial numbers on stickers
- IMEI numbers
- Any text that matches or contains "{expected_serial}"

Respond ONLY with JSON in this exact format:
{{
    "found_serials": ["list of any serial/IMEI numbers you can see"],
    "expected_serial_found": true or false,
    "confidence": 0-100 (how confident you are),
    "match_type": "exact" or "partial" or "none",
    "notes": "brief explanation"
}}""",
            file_contents=[image_content]
        )
        
        response = await chat.send_message(user_message)
        
        # Parse the response
        try:
            # Clean up response - remove markdown code blocks if present
            response_text = response.strip()
            if response_text.startswith('```'):
                response_text = response_text.split('\n', 1)[1]
            if response_text.endswith('```'):
                response_text = response_text.rsplit('\n', 1)[0]
            response_text = response_text.replace('```json', '').replace('```', '').strip()
            
            result = json.loads(response_text)
            
            verified = result.get('expected_serial_found', False)
            confidence = result.get('confidence', 0)
            
            return {
                'verified': verified,
                'confidence': confidence,
                'found_serials': result.get('found_serials', []),
                'match_type': result.get('match_type', 'none'),
                'notes': result.get('notes', ''),
                'error': None
            }
        except json.JSONDecodeError:
            logger.error(f"Failed to parse AI response: {response}")
            return {
                'verified': False,
                'error': 'Failed to parse verification result',
                'confidence': 0,
                'raw_response': response[:500]
            }
            
    except Exception as e:
        logger.error(f"Error verifying serial number: {e}")
        return {'verified': False, 'error': str(e), 'confidence': 0}

@api_router.post('/manager/submit-mobile-audit')
async def submit_mobile_audit(audit_data: dict, current_user: User = Depends(get_current_user)):
    """Submit mobile audit photo with AI verification"""
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    mobile_id = audit_data.get('mobileId')
    image_url = audit_data.get('imageUrl')
    latitude = audit_data.get('latitude')
    longitude = audit_data.get('longitude')
    
    if not mobile_id or not image_url:
        raise HTTPException(status_code=400, detail='mobileId and imageUrl are required')
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    # Get audit task
    audit_task = await db.mobile_audit_tasks.find_one(
        {'storeId': current_user.storeId, 'date': today}
    )
    
    if not audit_task:
        raise HTTPException(status_code=404, detail='No audit task found for today')
    
    # Find the mobile in assigned list
    assigned_mobile = None
    for m in audit_task['assignedMobiles']:
        if m['id'] == mobile_id:
            assigned_mobile = m
            break
    
    if not assigned_mobile:
        raise HTTPException(status_code=400, detail='This mobile is not assigned for audit')
    
    # Verify location if store has coordinates
    store = await db.stores.find_one({'storeId': current_user.storeId}, {'_id': 0})
    if store and store.get('latitude') and store.get('longitude') and latitude and longitude:
        distance = calculate_distance_meters(latitude, longitude, store['latitude'], store['longitude'])
        if distance > GEOFENCE_RADIUS_METERS:
            raise HTTPException(
                status_code=403,
                detail=f'You must be within {GEOFENCE_RADIUS_METERS} meters of the store. Current distance: {int(distance)} meters'
            )
    
    # Check if already submitted for this mobile
    existing_submissions = audit_task.get('submittedImages', [])
    already_submitted = any(s['mobileId'] == mobile_id for s in existing_submissions)
    
    if already_submitted:
        raise HTTPException(status_code=400, detail='Photo already submitted for this mobile')
    
    # Verify serial number using AI Vision
    expected_serial = assigned_mobile['serialNumber']
    verification_result = await verify_serial_number_in_image(image_url, expected_serial)
    
    # Determine verification status
    if verification_result.get('error'):
        verification_status = 'error'
    elif verification_result.get('verified') and verification_result.get('confidence', 0) >= 70:
        verification_status = 'verified'
    elif verification_result.get('confidence', 0) >= 40:
        verification_status = 'review_needed'
    else:
        verification_status = 'failed'
    
    # Add submission with verification result
    submission = {
        'mobileId': mobile_id,
        'imageUrl': image_url,
        'submittedAt': datetime.now(timezone.utc).isoformat(),
        'location': {'latitude': latitude, 'longitude': longitude} if latitude and longitude else None,
        'verification': {
            'status': verification_status,
            'verified': verification_result.get('verified', False),
            'confidence': verification_result.get('confidence', 0),
            'found_serials': verification_result.get('found_serials', []),
            'match_type': verification_result.get('match_type', 'none'),
            'notes': verification_result.get('notes', ''),
            'error': verification_result.get('error')
        }
    }
    
    existing_submissions.append(submission)
    
    # Update status - only mark complete if all are verified
    all_verified = all(
        s.get('verification', {}).get('status') == 'verified' 
        for s in existing_submissions
    )
    
    if len(existing_submissions) >= 3:
        if all_verified:
            new_status = 'completed'
        else:
            new_status = 'review_needed'
    else:
        new_status = 'partial'
    
    await db.mobile_audit_tasks.update_one(
        {'storeId': current_user.storeId, 'date': today},
        {'$set': {
            'submittedImages': existing_submissions,
            'status': new_status
        }}
    )
    
    # Prepare response message based on verification
    if verification_status == 'verified':
        message = f'Photo verified! Serial number {expected_serial} confirmed.'
    elif verification_status == 'review_needed':
        message = f'Photo submitted for review. Could not fully verify serial number.'
    elif verification_status == 'failed':
        message = f'Warning: Serial number {expected_serial} not found in photo. Photo submitted for admin review.'
    else:
        message = 'Photo submitted. Verification encountered an error - will be reviewed manually.'
    
    return {
        'success': True,
        'message': message,
        'submittedCount': len(existing_submissions),
        'totalRequired': 3,
        'status': new_status,
        'verification': {
            'status': verification_status,
            'verified': verification_result.get('verified', False),
            'confidence': verification_result.get('confidence', 0)
        }
    }

@api_router.get('/admin/mobile-audit-results')
async def get_mobile_audit_results(date: str = None, current_user: User = Depends(get_current_user)):
    """Get mobile audit results for admin"""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    if not date:
        date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    audit_tasks = await db.mobile_audit_tasks.find({'date': date}, {'_id': 0}).to_list(1000)
    
    # Enrich with store names
    stores = {s['storeId']: s['name'] for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(1000)}
    
    for task in audit_tasks:
        task['storeName'] = stores.get(task['storeId'], task['storeId'])
    
    return audit_tasks

@api_router.get('/head/mobile-audit-results')
async def get_head_mobile_audit_results(date: str = None, current_user: User = Depends(get_current_user)):
    """Get mobile audit results for retail head's stores"""
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    if not date:
        date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    audit_tasks = await db.mobile_audit_tasks.find(
        {'date': date, 'storeId': {'$in': current_user.assignedStores or []}},
        {'_id': 0}
    ).to_list(1000)
    
    # Enrich with store names
    stores = {s['storeId']: s['name'] for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(1000)}
    
    for task in audit_tasks:
        task['storeName'] = stores.get(task['storeId'], task['storeId'])
    
    return audit_tasks

# ============ PUSH NOTIFICATION ENDPOINTS ============

@api_router.get('/push/vapid-public-key')
async def get_vapid_public_key():
    """Return the VAPID public key for push notification subscription"""
    return {'publicKey': VAPID_PUBLIC_KEY}

@api_router.post('/push/subscribe')
async def subscribe_push(subscription_data: dict, current_user: User = Depends(get_current_user)):
    """Subscribe a user to push notifications"""
    subscription = subscription_data.get('subscription')
    if not subscription:
        raise HTTPException(status_code=400, detail='Subscription data required')
    
    try:
        # Store or update subscription for this user
        await db.push_subscriptions.update_one(
            {'userId': current_user.id},
            {
                '$set': {
                    'userId': current_user.id,
                    'email': current_user.email,
                    'subscription': subscription,
                    'updatedAt': datetime.now(timezone.utc).isoformat()
                }
            },
            upsert=True
        )
        
        return {'success': True, 'message': 'Push subscription saved'}
    except Exception as e:
        logger.error(f"Error saving push subscription: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post('/push/unsubscribe')
async def unsubscribe_push(current_user: User = Depends(get_current_user)):
    """Unsubscribe a user from push notifications"""
    await db.push_subscriptions.delete_one({'userId': current_user.id})
    return {'success': True, 'message': 'Push subscription removed'}

async def send_push_notification(user_id: str, title: str, body: str, url: str = '/'):
    """Send a push notification to a specific user"""
    try:
        subscription_doc = await db.push_subscriptions.find_one({'userId': user_id})
        if not subscription_doc:
            logger.info(f"No push subscription found for user {user_id}")
            return False
        
        subscription = subscription_doc['subscription']
        
        payload = json.dumps({
            'title': title,
            'body': body,
            'icon': '/logo192.png',
            'badge': '/logo192.png',
            'url': url,
            'timestamp': datetime.now(timezone.utc).isoformat()
        })
        
        webpush(
            subscription_info=subscription,
            data=payload,
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims={'sub': f'mailto:{VAPID_CLAIMS_EMAIL}'}
        )
        
        logger.info(f"Push notification sent to user {user_id}")
        return True
        
    except WebPushException as e:
        logger.error(f"WebPush error for user {user_id}: {e}")
        # If subscription is invalid, remove it
        if e.response and e.response.status_code in [404, 410]:
            await db.push_subscriptions.delete_one({'userId': user_id})
            logger.info(f"Removed invalid subscription for user {user_id}")
        return False
    except Exception as e:
        logger.error(f"Error sending push notification: {e}")
        return False

# Background task to check deadlines and send notifications
async def check_deadline_notifications():
    """Check for tasks with deadlines approaching in 30 minutes and send notifications"""
    notified_tasks = set()  # Track which user+task combos we've notified today
    
    while True:
        try:
            now = datetime.now(timezone.utc)
            today = now.strftime('%Y-%m-%d')
            current_time = now.strftime('%H:%M')
            
            # Reset notified tasks at midnight
            if current_time == '00:00':
                notified_tasks.clear()
            
            # Get tasks with deadlines
            tasks_with_deadline = await db.task_templates.find(
                {'hasDeadline': True, 'deadlineTime': {'$exists': True}}
            ).to_list(100)
            
            for task in tasks_with_deadline:
                deadline_time_str = task.get('deadlineTime', '')
                if not deadline_time_str:
                    continue
                
                try:
                    deadline_hour, deadline_minute = map(int, deadline_time_str.split(':'))
                    deadline_dt = now.replace(hour=deadline_hour, minute=deadline_minute, second=0, microsecond=0)
                    
                    # Calculate time until deadline
                    time_diff = (deadline_dt - now).total_seconds() / 60  # in minutes
                    
                    # Send notification if deadline is 25-35 minutes away (30 min window)
                    if 25 <= time_diff <= 35:
                        # Get all store managers who haven't submitted this task today
                        managers = await db.users.find({'role': 'manager'}).to_list(100)
                        
                        for manager in managers:
                            task_key = f"{today}_{manager['id']}_{task['id']}"
                            
                            if task_key in notified_tasks:
                                continue
                            
                            # Check if manager has already submitted this task today
                            existing_submission = await db.submissions.find_one({
                                'storeManagerId': manager['id'],
                                'taskTemplateId': task['id'],
                                'date': today
                            })
                            
                            if not existing_submission:
                                # Send notification
                                await send_push_notification(
                                    user_id=manager['id'],
                                    title='Task Deadline Reminder',
                                    body=f'"{task["title"]}" is due in 30 minutes! Deadline: {deadline_time_str}',
                                    url='/manager'
                                )
                                notified_tasks.add(task_key)
                                logger.info(f"Sent deadline reminder to {manager['email']} for task {task['title']}")
                
                except ValueError:
                    logger.warning(f"Invalid deadline time format: {deadline_time_str}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error in deadline notification check: {e}")
        
        # Check every minute
        await asyncio.sleep(60)

@app.on_event('startup')
async def start_background_tasks():
    asyncio.create_task(cleanup_old_photos())
    asyncio.create_task(check_deadline_notifications())
    logger.info("Background tasks started: photo cleanup, deadline notifications")

# Remove the old startup event since we're combining them
# @app.on_event('startup')
# async def start_cleanup_task():
#     asyncio.create_task(cleanup_old_photos())
#     logger.info("Photo cleanup background task started")

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=['*'],
    allow_headers=['*'],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event('shutdown')
async def shutdown_db_client():
    client.close()
