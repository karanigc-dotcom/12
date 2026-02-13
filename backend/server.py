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

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")
security = HTTPBearer()

JWT_SECRET = os.environ.get('JWT_SECRET', 'retail-flow-secret-key-change-in-production')
JWT_ALGORITHM = 'HS256'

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
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StoreCreate(BaseModel):
    storeId: str
    name: str
    retailHeadId: str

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

class ReviewSubmission(BaseModel):
    submissionId: str
    status: str
    rating: int
    comments: str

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

@api_router.get('/admin/users', response_model=List[User])
async def get_users(current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    users = await db.users.find({}, {'_id': 0, 'password': 0}).to_list(1000)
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
async def get_tasks(current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(1000)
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
        retailHeadName=retail_head['email']
    )
    
    doc = store_obj.model_dump()
    doc['createdAt'] = doc['createdAt'].isoformat()
    
    await db.stores.insert_one(doc)
    
    await db.users.update_one(
        {'id': store_data.retailHeadId},
        {'$addToSet': {'assignedStores': store_data.storeId}}
    )
    
    return store_obj

@api_router.get('/admin/stores', response_model=List[Store])
async def get_stores(current_user: User = Depends(get_current_user)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')
    
    stores = await db.stores.find({}, {'_id': 0}).to_list(1000)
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
    
    await db.submissions.insert_one(doc)
    return submission_obj

@api_router.get('/manager/submissions', response_model=List[DailySubmission])
async def get_manager_submissions(current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    submissions = await db.submissions.find(
        {'storeManagerId': current_user.id},
        {'_id': 0}
    ).sort('submittedAt', -1).to_list(1000)
    
    return [DailySubmission(**s) for s in submissions]

@api_router.get('/manager/today-status')
async def get_today_status(current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    tasks = await db.task_templates.find({}, {'_id': 0}).to_list(1000)
    submissions = await db.submissions.find(
        {'storeManagerId': current_user.id, 'date': today},
        {'_id': 0}
    ).to_list(1000)
    
    submitted_task_ids = {s['taskTemplateId'] for s in submissions}
    
    return {
        'totalTasks': len(tasks),
        'completedTasks': len(submissions),
        'pendingTasks': len(tasks) - len(submissions),
        'submittedTaskIds': list(submitted_task_ids)
    }

@api_router.get('/head/submissions', response_model=List[DailySubmission])
async def get_head_submissions(current_user: User = Depends(get_current_user)):
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')
    
    submissions = await db.submissions.find(
        {'storeId': {'$in': current_user.assignedStores or []}},
        {'_id': 0}
    ).sort('submittedAt', -1).to_list(1000)
    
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
        ).to_list(1000)
    else:
        start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
        submissions = await db.submissions.find(
            {'storeId': {'$in': current_user.assignedStores or []}, 'date': {'$gte': start_date}},
            {'_id': 0}
        ).to_list(1000)
    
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
