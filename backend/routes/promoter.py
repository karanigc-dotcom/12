"""Promoter Management routes — master, attendance, verification, analytics, approval."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
from typing import Optional
from pydantic import BaseModel
import uuid
import io
import logging
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
import openpyxl

from core.security import User, hash_password, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE, GEOFENCE_RADIUS_METERS
from services.geo import calculate_distance_meters
from routes.utils import build_date_filter

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Promoter Management"])

IST_OFFSET = timedelta(hours=5, minutes=30)
CATEGORIES = ['Retail', 'Mobile', 'Finance']
ACTIVE_STATUS = {'$in': ['active', 'Active', 'ACTIVE']}


# ==================== MODELS ====================

class PromoterCreate(BaseModel):
    name: str
    mobile: str
    email: str
    password: str
    brand: str
    storeId: str
    category: str
    weeklyOffDay: str = 'Sunday'
    joiningDate: str = ''
    status: str = 'Active'


class PromoterSelfAttendance(BaseModel):
    photo: str
    latitude: float
    longitude: float


class PromoterVerification(BaseModel):
    promoterId: str
    attendanceDate: str
    grooming: int
    uniform: int
    productKnowledge: int
    salesPush: int
    remarks: Optional[str] = None


class PromoterRequest(BaseModel):
    """Manager request to add/remove promoter."""
    name: Optional[str] = None
    mobile: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    promoterId: Optional[str] = None  # for removal
    action: str  # 'add' or 'remove'
    reason: Optional[str] = None


def _require_admin(u):
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')

def _require_manager(u):
    if u.role not in ('manager', 'manager_mobile', 'manager_accounts'):
        raise HTTPException(status_code=403, detail='Manager access required')

def _require_head(u):
    if u.role not in ('head', 'head_mobile', 'head_marketing', 'head_accounts'):
        raise HTTPException(status_code=403, detail='Head access required')


def _require_promoter_incharge(u):
    if u.role != 'promoter_incharge':
        raise HTTPException(status_code=403, detail='Promoter Incharge access required')


def _require_head_or_incharge(u):
    if u.role not in ('head', 'head_mobile', 'head_marketing', 'head_accounts', 'promoter_incharge'):
        raise HTTPException(status_code=403, detail='Access required')


async def _log_promoter_event(action, promoter_data, performed_by):
    """Log add/delete events for audit trail."""
    await db.promoter_audit_log.insert_one({
        'id': str(uuid.uuid4()),
        'action': action,  # 'added' / 'deleted' / 'master_reset'
        'promoterName': promoter_data.get('name', ''),
        'promoterEmail': promoter_data.get('email', ''),
        'brand': promoter_data.get('brand', ''),
        'storeId': promoter_data.get('storeId', ''),
        'storeName': promoter_data.get('storeName', ''),
        'category': promoter_data.get('category', ''),
        'performedBy': performed_by,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    })


# ==================== ADMIN - BRAND MASTER ====================

class BrandCreate(BaseModel):
    name: str
    category: str  # Retail / Mobile / Finance


@router.get('/admin/brands')
async def get_brands(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)


@router.post('/admin/brands')
async def create_brand(data: BrandCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    existing = await db.brands.find_one({'name': data.name})
    if existing:
        raise HTTPException(status_code=400, detail=f'Brand "{data.name}" already exists')
    doc = {'id': str(uuid.uuid4()), 'name': data.name, 'category': data.category,
           'createdAt': datetime.now(timezone.utc).isoformat()}
    await db.brands.insert_one(doc)
    doc.pop('_id', None)
    return doc


@router.put('/admin/brands/{brand_id}')
async def update_brand(brand_id: str, data: BrandCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.brands.update_one({'id': brand_id}, {'$set': {'name': data.name, 'category': data.category}})
    return await db.brands.find_one({'id': brand_id}, {'_id': 0})


@router.delete('/admin/brands/{brand_id}')
async def delete_brand(brand_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.brands.delete_one({'id': brand_id})
    return {'success': True}


@router.get('/brands')
async def get_brands_public(current_user: User = Depends(get_current_user)):
    """Any logged-in user can fetch brands list (for dropdowns)."""
    return await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)


@router.get('/admin/export-brands')
async def export_brands(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    brands = await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Brands'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['Brand Name', 'Category'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    for b in brands:
        ws.append([b.get('name', ''), b.get('category', '')])
    ws.column_dimensions['A'].width = 30
    ws.column_dimensions['B'].width = 15
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': 'attachment; filename=brand_master.xlsx'})


@router.get('/admin/export-promoters')
async def export_promoters(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    promoters = await db.promoters.find({}, {'_id': 0}).sort('name', 1).to_list(MAX_PAGE_SIZE)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Promoters'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = ['Name', 'Login ID', 'Password (leave blank for existing)', 'Mobile', 'Brand', 'StoreId', 'Category', 'Weekly Off Day', 'Joining Date']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    for p in promoters:
        ws.append([p.get('name', ''), p.get('email', ''), '', p.get('mobile', ''), p.get('brand', ''),
                   p.get('storeId', ''), p.get('category', ''), p.get('weeklyOffDay', ''), p.get('joiningDate', '')])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 20
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': 'attachment; filename=promoter_master.xlsx'})


@router.post('/admin/bulk-upload-brands')
async def bulk_upload_brands(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk upload brands. Updates existing by name, creates new ones."""
    _require_admin(current_user)
    contents = await file.read()
    wb_file = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    ws = wb_file.active
    results = {'created': 0, 'updated': 0, 'errors': [], 'total': 0}

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            name = str(row[0]).strip() if row[0] else None
            category = str(row[1]).strip() if len(row) > 1 and row[1] else 'Retail'
            if not name:
                results['errors'].append({'row': row_idx, 'error': 'Brand name required'})
                continue
            if category not in ('Retail', 'Mobile', 'Finance'):
                category = 'Retail'
            existing = await db.brands.find_one({'name': {'$regex': f'^{name}$', '$options': 'i'}})
            if existing:
                await db.brands.update_one({'id': existing['id']}, {'$set': {'name': name, 'category': category}})
                results['updated'] += 1
            else:
                await db.brands.insert_one({'id': str(uuid.uuid4()), 'name': name, 'category': category,
                                            'createdAt': datetime.now(timezone.utc).isoformat()})
                results['created'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'error': str(e)})
    return results


# ==================== ADMIN - PROMOTER MASTER ====================

@router.get('/admin/promoters')
async def get_promoters(store_id: str = None, category: str = None, status: str = None,
                        page: int = 1, page_size: int = 50, search: str = None,
                        current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    query = {}
    if store_id and store_id != 'all':
        query['storeId'] = store_id
    if category and category != 'all':
        query['category'] = category
    if status and status != 'all':
        query['status'] = status
    if search:
        query['$or'] = [{'name': {'$regex': search, '$options': 'i'}}, {'brand': {'$regex': search, '$options': 'i'}}, {'email': {'$regex': search, '$options': 'i'}}]
    page_size = min(page_size, 100)
    skip = (page - 1) * page_size
    total = await db.promoters.count_documents(query)
    promoters = await db.promoters.find(query, {'_id': 0}).sort('name', 1).skip(skip).limit(page_size).to_list(page_size)
    return {'promoters': promoters, 'total': total, 'page': page, 'pageSize': page_size}


@router.post('/admin/promoters')
async def create_promoter(data: PromoterCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)

    # Check duplicate email
    existing = await db.users.find_one({'email': data.email})
    if existing:
        raise HTTPException(status_code=400, detail=f'User with email {data.email} already exists')

    store = await db.stores.find_one({'storeId': data.storeId}, {'_id': 0, 'name': 1})
    promoter_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    # Create user account
    await db.users.insert_one({
        'id': user_id,
        'email': data.email,
        'password': hash_password(data.password),
        'role': 'promoter',
        'storeId': data.storeId,
        'storeName': store.get('name', '') if store else '',
        'promoterId': promoter_id,
        'assignedStores': [],
        'assignedRetailHeads': [],
        'createdAt': datetime.now(timezone.utc).isoformat(),
    })

    doc = {
        'id': promoter_id,
        'userId': user_id,
        'name': data.name,
        'mobile': data.mobile,
        'email': data.email,
        'brand': data.brand,
        'storeId': data.storeId,
        'storeName': store.get('name', '') if store else '',
        'category': data.category,
        'weeklyOffDay': data.weeklyOffDay,
        'joiningDate': data.joiningDate,
        'status': data.status,
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }
    await db.promoters.insert_one(doc)
    doc.pop('_id', None)
    doc['plainPassword'] = data.password
    await _log_promoter_event('added', doc, current_user.email)
    return doc


@router.put('/admin/promoters/{promoter_id}')
async def update_promoter(promoter_id: str, data: PromoterCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    store = await db.stores.find_one({'storeId': data.storeId}, {'_id': 0, 'name': 1})
    await db.promoters.update_one({'id': promoter_id}, {'$set': {
        'name': data.name, 'mobile': data.mobile, 'email': data.email, 'brand': data.brand,
        'storeId': data.storeId, 'storeName': store.get('name', '') if store else '',
        'category': data.category, 'weeklyOffDay': data.weeklyOffDay,
        'joiningDate': data.joiningDate, 'status': data.status,
    }})
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if promoter and promoter.get('userId'):
        await db.users.update_one({'id': promoter['userId']}, {'$set': {'storeId': data.storeId, 'storeName': store.get('name', '') if store else ''}})
    return await db.promoters.find_one({'id': promoter_id}, {'_id': 0})


@router.post('/admin/promoters/{promoter_id}/reset-password')
async def reset_promoter_password(promoter_id: str, new_password: str, current_user: User = Depends(get_current_user)):
    """Reset a promoter's login password."""
    _require_admin(current_user)
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')
    if not promoter.get('userId'):
        raise HTTPException(status_code=400, detail='Promoter has no user account')
    await db.users.update_one({'id': promoter['userId']}, {'$set': {'password': hash_password(new_password)}})
    return {'success': True, 'message': f'Password reset for {promoter.get("name", "")}'}


@router.delete('/admin/promoters/{promoter_id}')
async def delete_promoter(promoter_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if promoter:
        await _log_promoter_event('deleted', promoter, current_user.email)
        if promoter.get('userId'):
            await db.users.delete_one({'id': promoter['userId']})
    await db.promoters.delete_one({'id': promoter_id})
    return {'success': True}


class SetCredentials(BaseModel):
    email: str
    password: str


@router.post('/admin/promoters/{promoter_id}/set-credentials')
async def set_promoter_credentials(promoter_id: str, data: SetCredentials, current_user: User = Depends(get_current_user)):
    """Set login credentials for a promoter created via store request."""
    _require_admin(current_user)
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    existing_user = await db.users.find_one({'email': data.email})
    if existing_user:
        raise HTTPException(status_code=400, detail=f'{data.email} already exists')

    if promoter.get('userId'):
        # Update existing user
        await db.users.update_one({'id': promoter['userId']}, {'$set': {
            'email': data.email, 'password': hash_password(data.password),
        }})
        await db.promoters.update_one({'id': promoter_id}, {'$set': {
            'email': data.email, 'pendingCredentials': False,
        }})
    else:
        # Create new user
        user_id = str(uuid.uuid4())
        await db.users.insert_one({
            'id': user_id, 'email': data.email, 'password': hash_password(data.password),
            'role': 'promoter', 'storeId': promoter.get('storeId', ''),
            'storeName': promoter.get('storeName', ''), 'promoterId': promoter_id,
            'assignedStores': [], 'assignedRetailHeads': [],
            'createdAt': datetime.now(timezone.utc).isoformat(),
        })
        await db.promoters.update_one({'id': promoter_id}, {'$set': {
            'userId': user_id, 'email': data.email, 'pendingCredentials': False,
        }})

    return {'success': True, 'loginId': data.email}

# Bulk upload template
@router.get('/admin/download-template/promoters')
async def download_promoter_template(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Promoters'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = ['Name', 'Login ID', 'Password', 'Mobile', 'Brand', 'StoreId', 'Category (Retail/Mobile/Finance)', 'Weekly Off Day', 'Joining Date']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    ws.append(['John Doe', 'john_samsung', 'pass123', '9876543210', 'Samsung', 'STR001', 'Mobile', 'Sunday', '2026-01-15'])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 20
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': 'attachment; filename=promoters_template.xlsx'})



def _parse_promoter_headers(ws):
    """Parse Excel headers into column map."""
    headers = [str(c.value or '').strip().lower() for c in ws[1]]
    col_map = {}
    for i, h in enumerate(headers):
        if 'name' in h and 'store' not in h and 'brand' not in h:
            col_map['name'] = i
        elif 'login' in h or h == 'email':
            col_map['email'] = i
        elif 'password' in h or 'pwd' in h:
            col_map['password'] = i
        elif 'categ' in h:
            col_map['category'] = i
        elif ('mobile' in h or 'phone' in h) and 'categ' not in h:
            col_map['mobile'] = i
        elif 'brand' in h:
            col_map['brand'] = i
        elif 'store' in h and ('id' in h or 'code' in h):
            col_map['storeId'] = i
        elif 'off' in h or 'weekly' in h:
            col_map['offDay'] = i
        elif 'join' in h or 'date' in h:
            col_map['joining'] = i
    return col_map


def _get_cell(row, col_map, key, default=''):
    idx = col_map.get(key)
    if idx is not None and idx < len(row) and row[idx] is not None:
        val = str(row[idx]).strip()
        if val in ('#REF!', '#N/A', '#VALUE!', '#NAME?', '#NULL!', '#DIV/0!', 'None', 'nan'):
            return default
        return val
    return default


@router.post('/admin/bulk-add-promoters')
async def bulk_add_promoters(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Add NEW promoters only. Skips if Login ID already exists."""
    _require_admin(current_user)
    from pymongo import InsertOne
    contents = await file.read()
    ws = openpyxl.load_workbook(io.BytesIO(contents), data_only=True).active
    col_map = _parse_promoter_headers(ws)
    results = {'created': 0, 'skipped': 0, 'errors': [], 'total': 0}

    store_names = {s['storeId']: s.get('name', '') for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(5000)}
    existing_emails = {p['email'] for p in await db.promoters.find({'email': {'$ne': ''}}, {'_id': 0, 'email': 1}).to_list(10000)}
    existing_users = {u['email'] for u in await db.users.find({'role': 'promoter'}, {'_id': 0, 'email': 1}).to_list(10000)}
    promoter_ops = []
    user_ops = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            name = _get_cell(row, col_map, 'name')
            email = _get_cell(row, col_map, 'email')
            password = _get_cell(row, col_map, 'password')
            mobile = _get_cell(row, col_map, 'mobile')
            brand = _get_cell(row, col_map, 'brand')
            store_id = _get_cell(row, col_map, 'storeId')
            category = _get_cell(row, col_map, 'category', 'Retail')
            off_day = _get_cell(row, col_map, 'offDay', 'Sunday')
            joining = _get_cell(row, col_map, 'joining')

            if not name:
                results['errors'].append({'row': row_idx, 'name': '', 'error': 'Name required'})
                continue
            if not store_id:
                results['errors'].append({'row': row_idx, 'name': name, 'error': 'StoreId required'})
                continue
            if email and email in existing_emails:
                results['skipped'] += 1
                continue

            pid = str(uuid.uuid4())
            uid = None
            sn = store_names.get(store_id, '')

            if email and email not in existing_users:
                uid = str(uuid.uuid4())
                user_ops.append(InsertOne({
                    'id': uid, 'email': email, 'password': hash_password(password or '123'),
                    'role': 'promoter', 'storeId': store_id, 'storeName': sn,
                    'promoterId': pid, 'assignedStores': [], 'assignedRetailHeads': [],
                    'createdAt': datetime.now(timezone.utc).isoformat(),
                }))
                existing_users.add(email)
                existing_emails.add(email)

            promoter_ops.append(InsertOne({
                'id': pid, 'userId': uid, 'name': name, 'email': email or '', 'mobile': mobile,
                'brand': brand, 'storeId': store_id, 'storeName': sn,
                'category': category, 'weeklyOffDay': off_day, 'joiningDate': joining,
                'status': 'Active', 'createdAt': datetime.now(timezone.utc).isoformat(),
            }))
            results['created'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'name': _get_cell(row, col_map, 'name'), 'error': str(e)})

    if promoter_ops:
        await db.promoters.bulk_write(promoter_ops, ordered=False)
    if user_ops:
        await db.users.insert_many([op._doc for op in user_ops], ordered=False)

    return results


@router.post('/admin/bulk-update-promoters')
async def bulk_update_promoters(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Update EXISTING promoters only. Matches by Login ID. Skips if not found."""
    _require_admin(current_user)
    from pymongo import UpdateOne
    contents = await file.read()
    ws = openpyxl.load_workbook(io.BytesIO(contents), data_only=True).active
    col_map = _parse_promoter_headers(ws)
    results = {'updated': 0, 'notFound': 0, 'credentialsCreated': 0, 'errors': [], 'total': 0}

    all_promoters = await db.promoters.find({}, {'_id': 0}).to_list(10000)
    email_map = {p['email']: p for p in all_promoters if p.get('email')}
    store_names = {s['storeId']: s.get('name', '') for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(5000)}
    existing_users = {u['email'] for u in await db.users.find({'role': 'promoter'}, {'_id': 0, 'email': 1}).to_list(10000)}
    promoter_ops = []
    user_inserts = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            name = _get_cell(row, col_map, 'name')
            email = _get_cell(row, col_map, 'email')
            password = _get_cell(row, col_map, 'password')
            mobile = _get_cell(row, col_map, 'mobile')
            brand = _get_cell(row, col_map, 'brand')
            store_id = _get_cell(row, col_map, 'storeId')
            category = _get_cell(row, col_map, 'category')
            off_day = _get_cell(row, col_map, 'offDay')
            joining = _get_cell(row, col_map, 'joining')

            if not email:
                results['errors'].append({'row': row_idx, 'name': name, 'error': 'Login ID required for update'})
                continue

            if email not in email_map:
                results['notFound'] += 1
                continue

            existing = email_map[email]
            update = {}
            if name:
                update['name'] = name
            if mobile:
                update['mobile'] = mobile
            if brand:
                update['brand'] = brand
            if store_id:
                update['storeId'] = store_id
                update['storeName'] = store_names.get(store_id, '')
            if category:
                update['category'] = category
            if off_day:
                update['weeklyOffDay'] = off_day
            if joining:
                update['joiningDate'] = joining

            if update:
                promoter_ops.append(UpdateOne({'email': email}, {'$set': update}))

            # Create user account if needed
            if not existing.get('userId') and email not in existing_users:
                uid = str(uuid.uuid4())
                user_inserts.append({
                    'id': uid, 'email': email, 'password': hash_password(password or '123'),
                    'role': 'promoter', 'storeId': store_id or existing.get('storeId', ''),
                    'storeName': store_names.get(store_id, '') if store_id else existing.get('storeName', ''),
                    'promoterId': existing['id'], 'assignedStores': [], 'assignedRetailHeads': [],
                    'createdAt': datetime.now(timezone.utc).isoformat(),
                })
                promoter_ops.append(UpdateOne({'email': email}, {'$set': {'userId': uid, 'pendingCredentials': False}}))
                existing_users.add(email)
                results['credentialsCreated'] += 1
            elif password and existing.get('userId'):
                await db.users.update_one({'id': existing['userId']}, {'$set': {'password': hash_password(password)}})

            results['updated'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'name': _get_cell(row, col_map, 'name'), 'error': str(e)})

    if promoter_ops:
        await db.promoters.bulk_write(promoter_ops, ordered=False)
    if user_inserts:
        await db.users.insert_many(user_inserts, ordered=False)

    return results



@router.post('/admin/bulk-delete-promoters')
async def bulk_delete_promoters(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Delete promoters listed in the uploaded file. Matches by Login ID or Name+Store."""
    _require_admin(current_user)
    contents = await file.read()
    wb_file = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    ws = wb_file.active
    results = {'deleted': 0, 'notFound': 0, 'errors': [], 'total': 0}

    headers = [str(c.value or '').strip().lower() for c in ws[1]]
    col_map = {}
    for i, h in enumerate(headers):
        if 'name' in h and 'store' not in h and 'brand' not in h:
            col_map['name'] = i
        elif 'login' in h or h == 'email':
            col_map['email'] = i
        elif 'store' in h and ('id' in h or 'code' in h):
            col_map['storeId'] = i

    def get(row, key, default=''):
        idx = col_map.get(key)
        if idx is not None and idx < len(row) and row[idx] is not None:
            val = str(row[idx]).strip()
            if val in ('#REF!', '#N/A', '#VALUE!', 'None', 'nan'):
                return default
            return val
        return default

    # Pre-load for fast matching
    all_promoters = await db.promoters.find({}, {'_id': 0}).to_list(10000)
    email_map = {p['email']: p for p in all_promoters if p.get('email')}

    to_delete = []
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            name = get(row, 'name')
            email = get(row, 'email')
            store_id = get(row, 'storeId')

            if not name and not email:
                results['errors'].append({'row': row_idx, 'error': 'Name or Login ID required'})
                continue

            matched = None
            if email and email in email_map:
                matched = email_map[email]
            elif name:
                for p in all_promoters:
                    if p.get('name', '').upper() == name.upper() and (not store_id or p.get('storeId') == store_id):
                        matched = p
                        break

            if matched:
                to_delete.append(matched)
            else:
                results['notFound'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'error': str(e)})

    # Delete matched promoters + their user accounts
    for p in to_delete:
        if p.get('userId'):
            await db.users.delete_one({'id': p['userId']})
        await db.promoters.delete_one({'id': p['id']})
        await _log_promoter_event('deleted', p, current_user.email)
        results['deleted'] += 1

    return results



@router.post('/admin/bulk-overwrite-promoters')
async def bulk_overwrite_promoters(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Overwrite: Upload replaces ALL promoter data. IDs not in the file are DELETED."""
    _require_admin(current_user)
    contents = await file.read()
    wb_file = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    ws = wb_file.active
    results = {'created': 0, 'updated': 0, 'deleted': 0, 'errors': [], 'total': 0}

    # Read headers
    headers = [str(c.value or '').strip().lower() for c in ws[1]]
    col_map = {}
    for i, h in enumerate(headers):
        if 'name' in h and 'store' not in h and 'brand' not in h:
            col_map['name'] = i
        elif 'login' in h or h == 'email':
            col_map['email'] = i
        elif 'password' in h or 'pwd' in h:
            col_map['password'] = i
        elif 'categ' in h:
            col_map['category'] = i
        elif ('mobile' in h or 'phone' in h) and 'categ' not in h:
            col_map['mobile'] = i
        elif 'brand' in h:
            col_map['brand'] = i
        elif 'store' in h and ('id' in h or 'code' in h):
            col_map['storeId'] = i
        elif 'off' in h or 'weekly' in h:
            col_map['offDay'] = i
        elif 'join' in h or 'date' in h:
            col_map['joining'] = i

    def get(row, key, default=''):
        idx = col_map.get(key)
        if idx is not None and idx < len(row) and row[idx] is not None:
            val = str(row[idx]).strip()
            if val in ('#REF!', '#N/A', '#VALUE!', '#NAME?', '#NULL!', '#DIV/0!', 'None', 'nan'):
                return default
            return val
        return default

    # Track all promoter IDs that should be kept
    kept_promoter_ids = set()

    # Process all rows
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            import re
            name = get(row, 'name')
            email = get(row, 'email')
            password = get(row, 'password')
            mobile = get(row, 'mobile')
            brand = get(row, 'brand')
            store_id = get(row, 'storeId')
            category = get(row, 'category', 'Retail')
            off_day = get(row, 'offDay', 'Sunday')
            joining = get(row, 'joining')

            if not name:
                results['errors'].append({'row': row_idx, 'name': '', 'error': 'Name required'})
                continue

            store = None
            if store_id:
                store = await db.stores.find_one({'storeId': store_id}, {'_id': 0, 'name': 1})

            if email:
                pass  # email tracked via kept_promoter_ids

            # Try match by Login ID
            existing = None
            if email:
                existing = await db.promoters.find_one({'email': email}, {'_id': 0})
            if not existing:
                escaped = re.escape(name)
                if store_id:
                    existing = await db.promoters.find_one({'name': {'$regex': f'^{escaped}$', '$options': 'i'}, 'storeId': store_id}, {'_id': 0})
                if not existing:
                    existing = await db.promoters.find_one({'name': {'$regex': f'^{escaped}$', '$options': 'i'}}, {'_id': 0})

            if existing:
                kept_promoter_ids.add(existing['id'])
                if existing.get('email'):
                    pass
                update = {'name': name}
                if email:
                    update['email'] = email
                if mobile:
                    update['mobile'] = mobile
                if brand:
                    update['brand'] = brand
                if store_id:
                    update['storeId'] = store_id
                    update['storeName'] = store.get('name', '') if store else ''
                if category:
                    update['category'] = category
                if off_day:
                    update['weeklyOffDay'] = off_day
                if joining:
                    update['joiningDate'] = joining
                await db.promoters.update_one({'id': existing['id']}, {'$set': update})

                # Create user account if needed
                if email and not existing.get('userId'):
                    pwd = password or '123'
                    if not await db.users.find_one({'email': email}):
                        uid = str(uuid.uuid4())
                        await db.users.insert_one({
                            'id': uid, 'email': email, 'password': hash_password(pwd), 'role': 'promoter',
                            'storeId': store_id or existing.get('storeId', ''),
                            'storeName': (store.get('name', '') if store else '') or existing.get('storeName', ''),
                            'promoterId': existing['id'], 'assignedStores': [], 'assignedRetailHeads': [],
                            'createdAt': datetime.now(timezone.utc).isoformat(),
                        })
                        await db.promoters.update_one({'id': existing['id']}, {'$set': {'userId': uid, 'pendingCredentials': False}})

                results['updated'] += 1
            else:
                # Create new
                if not store_id:
                    results['errors'].append({'row': row_idx, 'name': name, 'error': 'StoreId required for new'})
                    continue
                pid = str(uuid.uuid4())
                uid = None
                if email:
                    pwd = password or '123'
                    if not await db.users.find_one({'email': email}):
                        uid = str(uuid.uuid4())
                        await db.users.insert_one({
                            'id': uid, 'email': email, 'password': hash_password(pwd), 'role': 'promoter',
                            'storeId': store_id, 'storeName': store.get('name', '') if store else '',
                            'promoterId': pid, 'assignedStores': [], 'assignedRetailHeads': [],
                            'createdAt': datetime.now(timezone.utc).isoformat(),
                        })
                await db.promoters.insert_one({
                    'id': pid, 'userId': uid, 'name': name, 'email': email or '', 'mobile': mobile,
                    'brand': brand, 'storeId': store_id, 'storeName': store.get('name', '') if store else '',
                    'category': category, 'weeklyOffDay': off_day, 'joiningDate': joining,
                    'status': 'Active', 'createdAt': datetime.now(timezone.utc).isoformat(),
                })
                kept_promoter_ids.add(pid)
                results['created'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'name': get(row, 'name'), 'error': str(e)})

    # Delete promoters NOT in the uploaded file
    all_promoters = await db.promoters.find({}, {'_id': 0, 'id': 1, 'userId': 1}).to_list(MAX_PAGE_SIZE)
    for p in all_promoters:
        if p['id'] in kept_promoter_ids:
            continue
        if p.get('userId'):
            await db.users.delete_one({'id': p['userId']})
        await db.promoters.delete_one({'id': p['id']})
        results['deleted'] += 1

    return results

# ==================== PROMOTER - SELF ATTENDANCE ====================

@router.get('/promoter/today')
async def get_promoter_today(current_user: User = Depends(get_current_user)):
    """Get promoter's info and today's attendance status."""
    if current_user.role != 'promoter':
        raise HTTPException(status_code=403, detail='Promoter access required')

    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    promoter = await db.promoters.find_one({'userId': current_user.id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter profile not found')

    attendance = await db.promoter_attendance.find_one(
        {'promoterId': promoter['id'], 'date': today}, {'_id': 0}
    )

    return {
        'promoter': promoter,
        'date': today,
        'attendance': attendance,
        'marked': attendance is not None,
    }


@router.post('/promoter/mark-attendance')
async def promoter_mark_attendance(data: PromoterSelfAttendance, current_user: User = Depends(get_current_user)):
    """Promoter marks their own attendance with selfie + geo-check."""
    if current_user.role != 'promoter':
        raise HTTPException(status_code=403, detail='Promoter access required')

    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    promoter = await db.promoters.find_one({'userId': current_user.id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter profile not found')

    # Check if already marked
    existing = await db.promoter_attendance.find_one({'promoterId': promoter['id'], 'date': today})
    if existing:
        raise HTTPException(status_code=400, detail='Attendance already marked for today')

    # Geo-fencing
    store = await db.stores.find_one({'storeId': promoter['storeId']}, {'_id': 0})
    if store and store.get('latitude') and store.get('longitude'):
        distance = calculate_distance_meters(data.latitude, data.longitude, store['latitude'], store['longitude'])
        if distance > GEOFENCE_RADIUS_METERS:
            raise HTTPException(status_code=400, detail=f'You must be within {GEOFENCE_RADIUS_METERS}m of your store. Distance: {round(distance)}m')

    await db.promoter_attendance.insert_one({
        'id': str(uuid.uuid4()),
        'promoterId': promoter['id'],
        'promoterName': promoter.get('name', ''),
        'brand': promoter.get('brand', ''),
        'category': promoter.get('category', ''),
        'storeId': promoter['storeId'],
        'storeName': promoter.get('storeName', ''),
        'date': today,
        'present': True,
        'weekOff': False,
        'timeIn': ist.strftime('%H:%M'),
        'photo': data.photo,
        'reason': None,
        'markedBy': current_user.email,
        'selfMarked': True,
        'latitude': data.latitude,
        'longitude': data.longitude,
        'markedAt': datetime.now(timezone.utc).isoformat(),
    })

    return {'success': True, 'message': 'Attendance marked successfully', 'timeIn': ist.strftime('%H:%M')}


# ==================== MANAGER - VIEW PROMOTERS + ADD/REMOVE REQUESTS ====================

@router.get('/manager/store-promoters')
async def get_manager_store_promoters(current_user: User = Depends(get_current_user)):
    """Store manager sees promoters at their store filtered by manager type."""
    _require_manager(current_user)

    # manager_accounts should not see promoters
    if current_user.role == 'manager_accounts':
        return {'promoters': [], 'date': '', 'pendingRequests': [], 'attendanceConfirmed': False, 'confirmedAt': None}

    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    # Filter by category based on manager type
    p_query = {'storeId': current_user.storeId, 'status': ACTIVE_STATUS}
    if current_user.role == 'manager_mobile':
        p_query['category'] = 'Mobile'
    elif current_user.role == 'manager':
        p_query['category'] = {'$in': ['Retail', 'Finance']}

    promoters = await db.promoters.find(p_query, {'_id': 0}).sort('name', 1).to_list(5000)

    attendance = await db.promoter_attendance.find(
        {'storeId': current_user.storeId, 'date': today}, {'_id': 0}
    ).to_list(200)
    att_map = {a['promoterId']: a for a in attendance}

    result = []
    for p in promoters:
        att = att_map.get(p['id'])
        result.append({**p, 'attendance': att, 'present': att.get('present') if att else None})

    # Pending requests
    requests = await db.promoter_requests.find(
        {'storeId': current_user.storeId, 'status': 'pending'}, {'_id': 0}
    ).to_list(50)

    # Check if manager has confirmed today's attendance
    confirmation = await db.attendance_confirmations.find_one(
        {'storeId': current_user.storeId, 'date': today, 'confirmedBy': current_user.id}, {'_id': 0}
    )

    return {'promoters': result, 'date': today, 'pendingRequests': requests,
            'attendanceConfirmed': confirmation is not None,
            'confirmedAt': confirmation.get('confirmedAt') if confirmation else None}


class PromoterQuickUpdate(BaseModel):
    weeklyOffDay: Optional[str] = None
    mobile: Optional[str] = None
    brand: Optional[str] = None


@router.put('/manager/promoter-update/{promoter_id}')
async def manager_update_promoter(promoter_id: str, data: PromoterQuickUpdate, current_user: User = Depends(get_current_user)):
    """Manager can update promoter's weekly off day, mobile, and brand (brand change needs approval)."""
    _require_manager(current_user)
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if not promoter or promoter.get('storeId') != current_user.storeId:
        raise HTTPException(status_code=403, detail='Not authorized for this promoter')
    update = {}
    if data.weeklyOffDay:
        update['weeklyOffDay'] = data.weeklyOffDay
    if data.mobile:
        update['mobile'] = data.mobile

    # Brand change goes through approval
    if data.brand and data.brand != promoter.get('brand', ''):
        review_head_type = 'head'
        brand_doc = await db.brands.find_one({'name': data.brand}, {'_id': 0})
        if brand_doc and brand_doc.get('category') == 'Mobile':
            review_head_type = 'head_mobile'
        await db.promoter_requests.insert_one({
            'id': str(uuid.uuid4()),
            'action': 'brand_change',
            'storeId': current_user.storeId,
            'storeName': current_user.storeName or '',
            'promoterId': promoter_id,
            'name': promoter.get('name', ''),
            'brand': data.brand,
            'oldBrand': promoter.get('brand', ''),
            'category': brand_doc.get('category', 'Retail') if brand_doc else promoter.get('category', 'Retail'),
            'reviewHeadType': review_head_type,
            'requestedBy': current_user.email,
            'requestedAt': datetime.now(timezone.utc).isoformat(),
            'status': 'pending',
            'reason': f'Brand change: {promoter.get("brand", "")} → {data.brand}',
        })

    if update:
        await db.promoters.update_one({'id': promoter_id}, {'$set': update})
    return await db.promoters.find_one({'id': promoter_id}, {'_id': 0})


@router.post('/manager/confirm-attendance')
async def confirm_store_attendance(current_user: User = Depends(get_current_user)):
    """Manager confirms that today's promoter attendance is accurate."""
    _require_manager(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    await db.attendance_confirmations.update_one(
        {'storeId': current_user.storeId, 'date': today, 'confirmedBy': current_user.id},
        {'$set': {
            'storeId': current_user.storeId,
            'storeName': current_user.storeName or '',
            'date': today,
            'confirmedBy': current_user.id,
            'confirmedByEmail': current_user.email,
            'confirmedAt': datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    return {'success': True, 'message': 'Attendance confirmed'}


@router.post('/manager/promoter-request')
async def submit_promoter_request(data: PromoterRequest, current_user: User = Depends(get_current_user)):
    """Manager requests to add or remove a promoter — goes to head for approval."""
    _require_manager(current_user)

    store = await db.stores.find_one({'storeId': current_user.storeId}, {'_id': 0})
    # Determine which head reviews based on category
    review_head_type = 'head'
    if data.category == 'Mobile':
        review_head_type = 'head_mobile'

    doc = {
        'id': str(uuid.uuid4()),
        'action': data.action,
        'storeId': current_user.storeId,
        'storeName': store.get('name', '') if store else '',
        'requestedBy': current_user.email,
        'requestedAt': datetime.now(timezone.utc).isoformat(),
        'reviewHeadType': review_head_type,
        'status': 'pending',
        # For add
        'name': data.name,
        'mobile': data.mobile,
        'brand': data.brand,
        'category': data.category or 'Retail',
        # For remove
        'promoterId': data.promoterId,
        'reason': data.reason,
    }

    if data.action == 'remove' and data.promoterId:
        promoter = await db.promoters.find_one({'id': data.promoterId}, {'_id': 0})
        if promoter:
            doc['name'] = promoter.get('name', '')
            doc['brand'] = promoter.get('brand', '')
            doc['category'] = promoter.get('category', '')
            if promoter.get('category') == 'Mobile':
                doc['reviewHeadType'] = 'head_mobile'

    await db.promoter_requests.insert_one(doc)
    return {'success': True, 'message': f'Request to {data.action} submitted for review'}


# ==================== HEAD - REVIEW REQUESTS + VERIFICATION ====================

@router.get('/head/promoters')
async def get_head_promoters(store_id: str = None, category: str = None,
                             current_user: User = Depends(get_current_user)):
    """Retail head views promoters for their assigned stores."""
    _require_head(current_user)
    store_ids = current_user.assignedStores or []
    query = {'storeId': {'$in': store_ids}, 'status': ACTIVE_STATUS}
    if store_id and store_id != 'all':
        query['storeId'] = store_id
    if category and category != 'all':
        query['category'] = category
    return await db.promoters.find(query, {'_id': 0}).sort('name', 1).to_list(MAX_PAGE_SIZE)



@router.get('/head/promoter-requests')
async def get_head_promoter_requests(current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    store_ids = current_user.assignedStores or []
    # Filter by head type
    query = {'storeId': {'$in': store_ids}, 'status': 'pending'}
    if current_user.role == 'head_mobile':
        query['reviewHeadType'] = 'head_mobile'
    else:
        query['reviewHeadType'] = {'$in': ['head', None]}

    return await db.promoter_requests.find(query, {'_id': 0}).sort('requestedAt', -1).to_list(100)


@router.post('/head/promoter-request-review')
async def review_promoter_request(request_id: str, action: str, current_user: User = Depends(get_current_user)):
    """Head approves/rejects a promoter add/remove request."""
    _require_head(current_user)

    req = await db.promoter_requests.find_one({'id': request_id}, {'_id': 0})
    if not req:
        raise HTTPException(status_code=404, detail='Request not found')
    if action not in ('approve', 'reject'):
        raise HTTPException(status_code=400, detail='Action must be approve or reject')

    await db.promoter_requests.update_one({'id': request_id}, {'$set': {
        'status': 'approved' if action == 'approve' else 'rejected',
        'reviewedBy': current_user.email,
        'reviewedAt': datetime.now(timezone.utc).isoformat(),
    }})

    # If approved removal, delete promoter and their user account
    if action == 'approve' and req.get('action') == 'remove' and req.get('promoterId'):
        promoter = await db.promoters.find_one({'id': req['promoterId']}, {'_id': 0})
        if promoter and promoter.get('userId'):
            await db.users.delete_one({'id': promoter['userId']})
        await db.promoters.delete_one({'id': req['promoterId']})

    # If approved addition, create promoter in master (without login — admin adds credentials later)
    if action == 'approve' and req.get('action') == 'add':
        store = await db.stores.find_one({'storeId': req.get('storeId', '')}, {'_id': 0, 'name': 1})
        await db.promoters.insert_one({
            'id': str(uuid.uuid4()),
            'userId': None,  # No login yet — pending admin setup
            'name': req.get('name', ''),
            'email': '',
            'mobile': req.get('mobile', ''),
            'brand': req.get('brand', ''),
            'storeId': req.get('storeId', ''),
            'storeName': store.get('name', '') if store else req.get('storeName', ''),
            'category': req.get('category', 'Retail'),
            'weeklyOffDay': 'Sunday',
            'joiningDate': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            'status': 'Active',
            'pendingCredentials': True,  # Flag: admin needs to set login
            'createdVia': 'store_request',
            'requestedBy': req.get('requestedBy', ''),
            'approvedBy': current_user.email,
            'createdAt': datetime.now(timezone.utc).isoformat(),
        })

    # If approved brand change, update the promoter's brand
    if action == 'approve' and req.get('action') == 'brand_change' and req.get('promoterId'):
        new_brand = req.get('brand', '')
        new_cat = req.get('category', '')
        update_fields = {'brand': new_brand}
        if new_cat:
            update_fields['category'] = new_cat
        await db.promoters.update_one({'id': req['promoterId']}, {'$set': update_fields})

    return {'success': True, 'message': f'Request {action}d'}


@router.get('/head/promoters-for-verification')
async def get_promoters_for_verification(store_id: str, current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    categories = ['Mobile'] if current_user.role == 'head_mobile' else ['Retail', 'Finance']

    promoters = await db.promoters.find(
        {'storeId': store_id, 'status': ACTIVE_STATUS, 'category': {'$in': categories}}, {'_id': 0}
    ).sort('name', 1).to_list(200)

    attendance = await db.promoter_attendance.find({'storeId': store_id, 'date': today}, {'_id': 0}).to_list(200)
    att_map = {a['promoterId']: a for a in attendance}

    verifications = await db.promoter_verifications.find(
        {'storeId': store_id, 'date': today, 'verifiedBy': current_user.id}, {'_id': 0}
    ).to_list(200)
    ver_map = {v['promoterId']: v for v in verifications}

    return {'date': today, 'promoters': [{**p, 'attendance': att_map.get(p['id']),
            'verification': ver_map.get(p['id']), 'verified': p['id'] in ver_map} for p in promoters]}


@router.post('/head/verify-promoter')
async def verify_promoter(data: PromoterVerification, current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    promoter = await db.promoters.find_one({'id': data.promoterId}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    avg = round((data.grooming + data.uniform + data.productKnowledge + data.salesPush) / 4, 1)
    await db.promoter_verifications.update_one(
        {'promoterId': data.promoterId, 'date': data.attendanceDate, 'verifiedBy': current_user.id},
        {'$set': {
            'promoterId': data.promoterId, 'promoterName': promoter.get('name', ''),
            'brand': promoter.get('brand', ''), 'category': promoter.get('category', ''),
            'storeId': promoter.get('storeId', ''), 'storeName': promoter.get('storeName', ''),
            'date': data.attendanceDate,
            'grooming': data.grooming, 'uniform': data.uniform,
            'productKnowledge': data.productKnowledge, 'salesPush': data.salesPush,
            'averageRating': avg, 'remarks': data.remarks,
            'verifiedBy': current_user.id, 'verifiedByEmail': current_user.email,
            'verifiedAt': datetime.now(timezone.utc).isoformat(),
        }}, upsert=True)
    return {'success': True, 'averageRating': avg}


# ==================== DASHBOARD ====================

@router.get('/admin/promoter-dashboard')
async def admin_promoter_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await _build_promoter_dashboard(brand=brand)


@router.get('/head/promoter-dashboard')
async def head_promoter_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    return await _build_promoter_dashboard(current_user.assignedStores or [], brand=brand)


@router.get('/power/promoter-dashboard')
async def power_promoter_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    store_ids = [s['storeId'] for s in stores]
    return await _build_promoter_dashboard(store_ids, brand=brand)


async def _build_promoter_dashboard(store_ids: list = None, brand: str = None):
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')
    thirty_days_ago = (ist - timedelta(days=30)).strftime('%Y-%m-%d')

    p_query = {'status': ACTIVE_STATUS}
    if store_ids:
        p_query['storeId'] = {'$in': store_ids}
    if brand and brand != 'all':
        p_query['brand'] = brand

    # Use count + aggregation instead of loading all docs
    total = await db.promoters.count_documents(p_query)
    all_brands = await db.promoters.distinct('brand', {'status': ACTIVE_STATUS} | ({'storeId': {'$in': store_ids}} if store_ids else {}))

    att_query = {'date': today}
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    if brand and brand != 'all':
        att_query['brand'] = brand

    # Attendance counts via aggregation
    att_pipeline = [
        {'$match': att_query},
        {'$group': {'_id': None,
                    'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                    'weekOff': {'$sum': {'$cond': [{'$eq': ['$weekOff', True]}, 1, 0]}},
                    'presentIds': {'$addToSet': {'$cond': [{'$eq': ['$present', True]}, '$promoterId', None]}},
        }}
    ]
    att_agg = await db.promoter_attendance.aggregate(att_pipeline).to_list(1)
    att_data = att_agg[0] if att_agg else {'present': 0, 'weekOff': 0, 'presentIds': []}
    present_today = att_data['present']
    week_off_today = att_data['weekOff']
    absent_today = max(total - present_today - week_off_today, 0)

    # Brand stats via aggregation
    brand_pipeline = [
        {'$match': p_query},
        {'$group': {'_id': '$brand', 'total': {'$sum': 1}}}
    ]
    brand_agg = await db.promoters.aggregate(brand_pipeline).to_list(100)
    brand_totals = {b['_id']: b['total'] for b in brand_agg}

    brand_present_pipeline = [
        {'$match': {**att_query, 'present': True, 'weekOff': {'$ne': True}}},
        {'$group': {'_id': '$brand', 'present': {'$sum': 1}}}
    ]
    brand_present = await db.promoter_attendance.aggregate(brand_present_pipeline).to_list(100)
    brand_present_map = {b['_id']: b['present'] for b in brand_present}

    brand_stats = [{'brand': b, 'total': brand_totals.get(b, 0),
                    'present': brand_present_map.get(b, 0),
                    'percentage': round(brand_present_map.get(b, 0) / brand_totals[b] * 100) if brand_totals.get(b) else 0}
                   for b in brand_totals]

    # Frequent absent (aggregation)
    freq_pipeline = [
        {'$match': {'date': {'$gte': thirty_days_ago, '$lte': today}, 'present': False, 'weekOff': {'$ne': True}} | ({'storeId': {'$in': store_ids}} if store_ids else {})},
        {'$group': {'_id': '$promoterId', 'promoterName': {'$first': '$promoterName'}, 'brand': {'$first': '$brand'},
                    'storeName': {'$first': '$storeName'}, 'count': {'$sum': 1}}},
        {'$match': {'count': {'$gte': 3}}},
        {'$sort': {'count': -1}}, {'$limit': 50}
    ]
    frequent_absent = await db.promoter_attendance.aggregate(freq_pipeline).to_list(50)

    # Verification pending count
    ver_count = await db.promoter_verifications.count_documents({'date': today} | ({'storeId': {'$in': store_ids}} if store_ids else {}))
    pending_ver = max(present_today - ver_count, 0)

    # Store gaps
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


@router.get('/admin/promoter-detail-list')
async def admin_promoter_detail(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await _get_promoter_detail_list(list_type, brand=brand)


@router.get('/power/promoter-detail-list')
async def power_promoter_detail(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    return await _get_promoter_detail_list(list_type, [s['storeId'] for s in stores], brand)


@router.get('/head/promoter-detail-list')
async def head_promoter_detail(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    return await _get_promoter_detail_list(list_type, current_user.assignedStores, brand)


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
        return await db.promoters.find(p_query, fields).sort('name', 1).to_list(5000)

    att_query = {'date': today}
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    today_att = await db.promoter_attendance.find(att_query, {'_id': 0}).to_list(5000)
    present_map = {a['promoterId']: a for a in today_att if a.get('present') and not a.get('weekOff')}
    weekoff_ids = {a['promoterId'] for a in today_att if a.get('weekOff')}

    if list_type == 'present':
        promoters = await db.promoters.find({**p_query, 'id': {'$in': list(present_map.keys())}}, {**fields, 'id': 1}).to_list(5000)
        for p in promoters:
            att = present_map.get(p.get('id'))
            time_in = att.get('timeIn', '') if att else ''
            # Fallback: derive timeIn from markedAt if missing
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
        promoters = await db.promoters.find(p_query, {**fields, 'id': 1}).to_list(5000)
        return [p for p in promoters if p.get('id') not in all_present_ids]

    if list_type == 'weekoff':
        return await db.promoters.find({**p_query, 'id': {'$in': list(weekoff_ids)}}, fields).to_list(5000)

    if list_type == 'pending':
        ver_ids = set()
        vers = await db.promoter_verifications.find({'date': today} | ({'storeId': {'$in': store_ids}} if store_ids else {}), {'_id': 0, 'promoterId': 1}).to_list(5000)
        ver_ids = {v['promoterId'] for v in vers}
        unverified = set(present_map.keys()) - ver_ids
        return await db.promoters.find({**p_query, 'id': {'$in': list(unverified)}}, fields).to_list(5000)

    return []



# ==================== ATTENDANCE ANALYTICS ====================

async def _attendance_analytics(
    date_from: str, date_to: str,
    store_ids: list = None, brand: str = None, store_id: str = None, promoter_id: str = None
) -> dict:
    """Core analytics engine — aggregates attendance data across a date range."""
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
    all_brands = await db.promoters.distinct('brand', p_query)
    all_stores = await db.promoters.distinct('storeId', p_query)

    # Daily trend aggregation
    trend_pipeline = [
        {'$match': att_query},
        {'$group': {
            '_id': '$date',
            'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
            'weekOff': {'$sum': {'$cond': [{'$eq': ['$weekOff', True]}, 1, 0]}},
            'total': {'$sum': 1},
        }},
        {'$sort': {'_id': 1}},
    ]
    trend_data = await db.promoter_attendance.aggregate(trend_pipeline).to_list(366)

    # Brand-wise aggregation
    brand_pipeline = [
        {'$match': att_query},
        {'$group': {
            '_id': '$brand',
            'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
            'total': {'$sum': 1},
        }},
        {'$sort': {'_id': 1}},
    ]
    brand_data = await db.promoter_attendance.aggregate(brand_pipeline).to_list(100)

    # Store-wise aggregation (group by storeId only to avoid dupes from inconsistent storeName)
    store_pipeline = [
        {'$match': att_query},
        {'$group': {
            '_id': '$storeId',
            'storeName': {'$first': '$storeName'},
            'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
            'total': {'$sum': 1},
        }},
        {'$sort': {'storeName': 1}},
    ]
    store_data = await db.promoter_attendance.aggregate(store_pipeline).to_list(500)

    # Compute averages — divide by totalPromoters*days, not totalRecords
    # (On production, only present promoters have attendance records)
    num_days = len(trend_data) or 1
    total_present = sum(d['present'] for d in trend_data)
    total_records = sum(d['total'] for d in trend_data)
    expected_total = total_promoters * num_days
    avg_attendance_pct = round(total_present / expected_total * 100) if expected_total else 0

    # Get actual promoter count per brand and per store for correct %
    brand_promoter_counts = {}
    brand_cursor = db.promoters.aggregate([
        {'$match': p_query},
        {'$group': {'_id': '$brand', 'count': {'$sum': 1}}}
    ])
    async for doc in brand_cursor:
        brand_promoter_counts[doc['_id']] = doc['count']

    store_promoter_counts = {}
    store_cursor = db.promoters.aggregate([
        {'$match': p_query},
        {'$group': {'_id': '$storeId', 'count': {'$sum': 1}}}
    ])
    async for doc in store_cursor:
        store_promoter_counts[doc['_id']] = doc['count']

    return {
        'dateFrom': date_from,
        'dateTo': date_to,
        'totalPromoters': total_promoters,
        'totalDays': num_days,
        'avgAttendancePct': avg_attendance_pct,
        'totalPresent': total_present,
        'totalRecords': total_records,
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
    """Paginated daily attendance log with filters."""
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

    # Enrich timeIn from markedAt if missing, and normalize date fields
    for r in records:
        d = r.get('date', '')
        r['date'] = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        if not r.get('timeIn') and r.get('markedAt'):
            try:
                dt = datetime.fromisoformat(r['markedAt'].replace('Z', '+00:00'))
                ist_time = dt + IST_OFFSET
                r['timeIn'] = ist_time.strftime('%H:%M')
            except (ValueError, TypeError):
                pass

    return {
        'records': records,
        'total': total,
        'page': page,
        'pageSize': page_size,
        'totalPages': (total + page_size - 1) // page_size,
    }


async def _promoter_drilldown(promoter_id: str, date_from: str, date_to: str) -> dict:
    """Individual promoter attendance drilldown — calendar data, stats."""
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    records = await db.promoter_attendance.find(
        {**build_date_filter(date_from, date_to), 'promoterId': promoter_id},
        {'_id': 0}
    ).sort('date', 1).to_list(366)

    # Normalize date fields (BSON datetime → string)
    for r in records:
        d = r.get('date', '')
        r['date'] = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]

    present_days = sum(1 for r in records if r.get('present') and not r.get('weekOff'))
    weekoff_days = sum(1 for r in records if r.get('weekOff'))
    absent_days = len(records) - present_days - weekoff_days
    # Calculate total calendar days in range for correct percentage
    from datetime import datetime as dt_cls
    start_dt = dt_cls.strptime(date_from, '%Y-%m-%d')
    end_dt = dt_cls.strptime(date_to, '%Y-%m-%d')
    calendar_days = (end_dt - start_dt).days + 1
    # Absent days = calendar days minus present and weekoff (not just record count)
    absent_days = max(calendar_days - present_days - weekoff_days, 0)
    attendance_pct = round(present_days / calendar_days * 100) if calendar_days else 0

    last_attendance = None
    for r in reversed(records):
        if r.get('present'):
            last_attendance = r.get('date')
            break

    calendar = []
    for r in records:
        status = 'weekoff' if r.get('weekOff') else ('present' if r.get('present') else 'absent')
        time_in = r.get('timeIn', '')
        if not time_in and r.get('markedAt'):
            try:
                dt = datetime.fromisoformat(r['markedAt'].replace('Z', '+00:00'))
                time_in = (dt + IST_OFFSET).strftime('%H:%M')
            except (ValueError, TypeError):
                pass
        calendar.append({'date': r['date'], 'status': status, 'timeIn': time_in})

    return {
        'promoter': {k: v for k, v in promoter.items() if k != '_id'},
        'dateFrom': date_from, 'dateTo': date_to,
        'presentDays': present_days, 'absentDays': absent_days, 'weekOffDays': weekoff_days,
        'attendancePct': attendance_pct,
        'lastAttendance': last_attendance,
        'calendar': calendar,
    }


async def _store_attendance_view(
    target_store_id: str, date_from: str, date_to: str, store_ids: list = None
) -> dict:
    """Store-level attendance view — daily grid for all promoters at a store."""
    if store_ids and target_store_id not in store_ids:
        raise HTTPException(status_code=403, detail='Store not in your scope')

    store = await db.stores.find_one({'storeId': target_store_id}, {'_id': 0})
    promoters = await db.promoters.find(
        {'storeId': target_store_id, 'status': ACTIVE_STATUS}, {'_id': 0}
    ).sort('name', 1).to_list(500)

    records = await db.promoter_attendance.find(
        {**build_date_filter(date_from, date_to), 'storeId': target_store_id},
        {'_id': 0}
    ).to_list(20000)

    # Build attendance map: {promoterId: {date_str: record}}
    att_map: dict = {}
    for r in records:
        d = r.get('date', '')
        date_str = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        r['date'] = date_str
        att_map.setdefault(r['promoterId'], {})[date_str] = r

    # Get unique dates in range
    dates_in_range = sorted(set(r['date'] for r in records))

    # Build per-promoter summary
    promoter_rows = []
    for p in promoters:
        p_records = att_map.get(p['id'], {})
        present = sum(1 for d in p_records.values() if d.get('present') and not d.get('weekOff'))
        total = len(dates_in_range) or 1
        daily = {}
        for d in dates_in_range:
            rec = p_records.get(d)
            if rec:
                daily[d] = 'weekoff' if rec.get('weekOff') else ('present' if rec.get('present') else 'absent')
            else:
                daily[d] = 'no_record'
        promoter_rows.append({
            'promoterId': p['id'], 'name': p.get('name', ''), 'brand': p.get('brand', ''),
            'category': p.get('category', ''), 'pct': round(present / total * 100) if total else 0,
            'daily': daily,
        })

    # Daily summary
    daily_summary = []
    for d in dates_in_range:
        present = sum(1 for p in promoters if att_map.get(p['id'], {}).get(d, {}).get('present') and not att_map.get(p['id'], {}).get(d, {}).get('weekOff'))
        daily_summary.append({'date': d, 'present': present, 'total': len(promoters),
                              'pct': round(present / len(promoters) * 100) if promoters else 0})

    return {
        'store': {'storeId': target_store_id, 'name': store.get('name', target_store_id) if store else target_store_id},
        'dateFrom': date_from, 'dateTo': date_to,
        'dates': dates_in_range,
        'promoters': promoter_rows,
        'dailySummary': daily_summary,
        'totalPromoters': len(promoters),
    }


async def _export_attendance_excel(
    date_from: str, date_to: str,
    store_ids: list = None, brand: str = None, store_id: str = None
) -> StreamingResponse:
    """Export attendance data to Excel."""
    att_query: dict = build_date_filter(date_from, date_to)
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    if store_id and store_id != 'all':
        att_query['storeId'] = store_id
    if brand and brand != 'all':
        att_query['brand'] = brand

    records = await db.promoter_attendance.find(att_query, {'_id': 0}).sort([('date', -1), ('promoterName', 1)]).to_list(20000)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Attendance Log'
    headers = ['Date', 'Promoter Name', 'Brand', 'Store', 'Category', 'Status', 'Time In', 'Marked By']
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')

    for r in records:
        status = 'Week Off' if r.get('weekOff') else ('Present' if r.get('present') else 'Absent')
        time_in = r.get('timeIn', '')
        if not time_in and r.get('markedAt'):
            try:
                dt = datetime.fromisoformat(r['markedAt'].replace('Z', '+00:00'))
                time_in = (dt + IST_OFFSET).strftime('%H:%M')
            except (ValueError, TypeError):
                pass
        ws.append([r.get('date', ''), r.get('promoterName', ''), r.get('brand', ''),
                   r.get('storeName', ''), r.get('category', ''), status, time_in, r.get('markedBy', '')])

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename=attendance_{date_from}_to_{date_to}.xlsx'}
    )


def _get_default_dates(date_from: str = None, date_to: str = None) -> tuple[str, str]:
    """Return default date range (today) if not provided."""
    ist = datetime.now(timezone.utc) + IST_OFFSET
    if not date_to:
        date_to = ist.strftime('%Y-%m-%d')
    if not date_from:
        date_from = date_to
    return date_from, date_to


@router.get('/admin/attendance-summary-history')
async def admin_attendance_summary_history(limit: int = 30, current_user: User = Depends(get_current_user)):
    """View stored daily attendance summaries (auto-generated at 9 AM IST)."""
    _require_admin(current_user)
    summaries = await db.attendance_summaries.find({}, {'_id': 0}).sort('date', -1).limit(limit).to_list(limit)
    return summaries




# --- Admin endpoints ---

@router.get('/admin/attendance-analytics')
async def admin_attendance_analytics(
    date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, promoter_id: str = None,
    current_user: User = Depends(get_current_user)
):
    _require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_analytics(df, dt, brand=brand, store_id=store_id, promoter_id=promoter_id)


@router.get('/admin/attendance-daily-log')
async def admin_attendance_daily_log(
    date_from: str = None, date_to: str = None, page: int = 1, page_size: int = 50,
    brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None,
    current_user: User = Depends(get_current_user)
):
    _require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_daily_log(df, dt, page, page_size, brand=brand, store_id=store_id, promoter_id=promoter_id, status=status)


@router.get('/admin/attendance-promoter/{promoter_id}')
async def admin_attendance_promoter(promoter_id: str, date_from: str = None, date_to: str = None,
                                     current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _promoter_drilldown(promoter_id, df, dt)


@router.get('/admin/attendance-store/{store_id}')
async def admin_attendance_store(store_id: str, date_from: str = None, date_to: str = None,
                                  current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _store_attendance_view(store_id, df, dt)


@router.get('/admin/attendance-export-excel')
async def admin_attendance_export(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None,
                                   current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _export_attendance_excel(df, dt, brand=brand, store_id=store_id)


# --- Power User endpoints ---

@router.get('/power/attendance-analytics')
async def power_attendance_analytics(
    date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, promoter_id: str = None,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    sids = [s['storeId'] for s in stores]
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_analytics(df, dt, sids, brand=brand, store_id=store_id, promoter_id=promoter_id)


@router.get('/power/attendance-daily-log')
async def power_attendance_daily_log(
    date_from: str = None, date_to: str = None, page: int = 1, page_size: int = 50,
    brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    sids = [s['storeId'] for s in stores]
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_daily_log(df, dt, page, page_size, sids, brand=brand, store_id=store_id, promoter_id=promoter_id, status=status)


@router.get('/power/attendance-promoter/{promoter_id}')
async def power_attendance_promoter(promoter_id: str, date_from: str = None, date_to: str = None,
                                     current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    df, dt = _get_default_dates(date_from, date_to)
    return await _promoter_drilldown(promoter_id, df, dt)


@router.get('/power/attendance-store/{store_id}')
async def power_attendance_store(store_id: str, date_from: str = None, date_to: str = None,
                                  current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    df, dt = _get_default_dates(date_from, date_to)
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    sids = [s['storeId'] for s in stores]
    return await _store_attendance_view(store_id, df, dt, sids)


@router.get('/power/attendance-export-excel')
async def power_attendance_export(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None,
                                   current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    sids = [s['storeId'] for s in stores]
    df, dt = _get_default_dates(date_from, date_to)
    return await _export_attendance_excel(df, dt, sids, brand=brand, store_id=store_id)


# --- Head endpoints ---

@router.get('/head/attendance-analytics')
async def head_attendance_analytics(
    date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None, promoter_id: str = None,
    current_user: User = Depends(get_current_user)
):
    _require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_analytics(df, dt, current_user.assignedStores or [], brand=brand, store_id=store_id, promoter_id=promoter_id)


@router.get('/head/attendance-daily-log')
async def head_attendance_daily_log(
    date_from: str = None, date_to: str = None, page: int = 1, page_size: int = 50,
    brand: str = None, store_id: str = None, promoter_id: str = None, status: str = None,
    current_user: User = Depends(get_current_user)
):
    _require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _attendance_daily_log(df, dt, page, page_size, current_user.assignedStores or [], brand=brand, store_id=store_id, promoter_id=promoter_id, status=status)


@router.get('/head/attendance-promoter/{promoter_id}')
async def head_attendance_promoter(promoter_id: str, date_from: str = None, date_to: str = None,
                                    current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _promoter_drilldown(promoter_id, df, dt)


@router.get('/head/attendance-store/{store_id}')
async def head_attendance_store(store_id: str, date_from: str = None, date_to: str = None,
                                 current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _store_attendance_view(store_id, df, dt, current_user.assignedStores or [])


@router.get('/head/attendance-export-excel')
async def head_attendance_export(date_from: str = None, date_to: str = None, brand: str = None, store_id: str = None,
                                  current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    df, dt = _get_default_dates(date_from, date_to)
    return await _export_attendance_excel(df, dt, current_user.assignedStores or [], brand=brand, store_id=store_id)


# --- Promoter search for filters ---

@router.get('/admin/promoter-search')
async def admin_promoter_search(q: str = '', current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await _search_promoters(q)


@router.get('/power/promoter-search')
async def power_promoter_search(q: str = '', current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Access denied')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    return await _search_promoters(q, [s['storeId'] for s in stores])


@router.get('/head/promoter-search')
async def head_promoter_search(q: str = '', current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    return await _search_promoters(q, current_user.assignedStores or [])


async def _search_promoters(q: str, store_ids: list = None) -> list:
    """Search promoters by name for filter dropdowns."""
    query: dict = {'status': ACTIVE_STATUS}
    if store_ids:
        query['storeId'] = {'$in': store_ids}
    if q:
        query['name'] = {'$regex': q, '$options': 'i'}
    return await db.promoters.find(query, {'_id': 0, 'id': 1, 'name': 1, 'brand': 1, 'storeName': 1}).sort('name', 1).limit(50).to_list(50)



# ==================== ADMIN - MASTER RESET ====================

@router.post('/admin/promoters/master-reset')
async def master_reset_promoters(current_user: User = Depends(get_current_user)):
    """Delete ALL promoters, their user accounts, attendance, verifications, and requests."""
    _require_admin(current_user)

    # Log all deletions
    all_promoters = await db.promoters.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    for p in all_promoters:
        await _log_promoter_event('master_reset', p, current_user.email)

    # Delete user accounts
    promoter_user_ids = [p['userId'] for p in all_promoters if p.get('userId')]
    if promoter_user_ids:
        await db.users.delete_many({'id': {'$in': promoter_user_ids}})

    # Delete all promoter-related collections
    del_promoters = await db.promoters.delete_many({})
    del_attendance = await db.promoter_attendance.delete_many({})
    del_verifications = await db.promoter_verifications.delete_many({})
    del_requests = await db.promoter_requests.delete_many({})
    del_confirmations = await db.attendance_confirmations.delete_many({})

    return {
        'success': True,
        'deleted': {
            'promoters': del_promoters.deleted_count,
            'userAccounts': len(promoter_user_ids),
            'attendance': del_attendance.deleted_count,
            'verifications': del_verifications.deleted_count,
            'requests': del_requests.deleted_count,
            'confirmations': del_confirmations.deleted_count,
        }
    }


# ==================== PROMOTER AUDIT LOG / REPORTS ====================

@router.get('/admin/promoter-audit-log')
async def admin_promoter_audit_log(date_from: str = None, date_to: str = None, action: str = None,
                                   current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await _get_audit_log(date_from, date_to, action)


@router.get('/power/promoter-audit-log')
async def power_promoter_audit_log(date_from: str = None, date_to: str = None, action: str = None,
                                   current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}).to_list(MAX_PAGE_SIZE)
    store_ids = [s['storeId'] for s in stores]
    return await _get_audit_log(date_from, date_to, action, store_ids)


@router.get('/head/promoter-audit-log')
async def head_promoter_audit_log(date_from: str = None, date_to: str = None, action: str = None,
                                  current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    return await _get_audit_log(date_from, date_to, action, current_user.assignedStores)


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

    return {
        'logs': logs,
        'stats': {'total': len(logs), 'added': added, 'deleted': deleted, 'masterReset': reset},
    }



@router.post('/admin/promoters/cleanup-data')
async def cleanup_promoter_data(current_user: User = Depends(get_current_user)):
    """Fix corrupted data: clear mobile fields that contain category text."""
    _require_admin(current_user)
    bad_values = ['Retail', 'Mobile', 'Finance', 'retail', 'mobile', 'finance']
    result = await db.promoters.update_many(
        {'mobile': {'$in': bad_values}},
        {'$set': {'mobile': ''}}
    )
    return {'success': True, 'cleaned': result.modified_count}


# ==================== PROMOTER INCHARGE ====================

@router.get('/incharge/promoters')
async def incharge_get_promoters(page: int = 1, page_size: int = 50, search: str = None,
                                 store_id: str = None, category: str = None, brand: str = None,
                                 current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    query = {}
    if store_id and store_id != 'all':
        query['storeId'] = store_id
    if category and category != 'all':
        query['category'] = category
    if brand and brand != 'all':
        query['brand'] = brand
    if search:
        query['$or'] = [{'name': {'$regex': search, '$options': 'i'}}, {'brand': {'$regex': search, '$options': 'i'}}, {'email': {'$regex': search, '$options': 'i'}}]
    page_size = min(page_size, 100)
    skip = (page - 1) * page_size
    total = await db.promoters.count_documents(query)
    promoters = await db.promoters.find(query, {'_id': 0}).sort('name', 1).skip(skip).limit(page_size).to_list(page_size)
    return {'promoters': promoters, 'total': total, 'page': page, 'pageSize': page_size}


@router.get('/incharge/pending-credentials')
async def incharge_pending_credentials(current_user: User = Depends(get_current_user)):
    """Get all promoters that need login credentials set."""
    _require_promoter_incharge(current_user)
    pending = await db.promoters.find(
        {'$or': [{'userId': None}, {'userId': {'$exists': False}}, {'pendingCredentials': True}, {'email': ''}, {'email': {'$exists': False}}]},
        {'_id': 0}
    ).sort('createdAt', -1).to_list(5000)
    return {'promoters': pending, 'total': len(pending)}


@router.post('/incharge/set-credentials/{promoter_id}')
async def incharge_set_credentials(promoter_id: str, email: str, password: str = '123',
                                   current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')
    if await db.users.find_one({'email': email}):
        raise HTTPException(status_code=400, detail=f'{email} already exists')
    if promoter.get('userId'):
        await db.users.update_one({'id': promoter['userId']}, {'$set': {'email': email, 'password': hash_password(password)}})
        await db.promoters.update_one({'id': promoter_id}, {'$set': {'email': email, 'pendingCredentials': False}})
    else:
        uid = str(uuid.uuid4())
        await db.users.insert_one({
            'id': uid, 'email': email, 'password': hash_password(password), 'role': 'promoter',
            'storeId': promoter.get('storeId', ''), 'storeName': promoter.get('storeName', ''),
            'promoterId': promoter_id, 'assignedStores': [], 'assignedRetailHeads': [],
            'createdAt': datetime.now(timezone.utc).isoformat(),
        })
        await db.promoters.update_one({'id': promoter_id}, {'$set': {'userId': uid, 'email': email, 'pendingCredentials': False}})
    return {'success': True, 'loginId': email}


@router.get('/incharge/promoter-requests')
async def incharge_promoter_requests(current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    return await db.promoter_requests.find({'status': 'pending'}, {'_id': 0}).sort('requestedAt', -1).to_list(500)


@router.post('/incharge/promoter-request-review')
async def incharge_review_request(request_id: str, action: str, current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    req = await db.promoter_requests.find_one({'id': request_id}, {'_id': 0})
    if not req:
        raise HTTPException(status_code=404, detail='Request not found')
    if action not in ('approve', 'reject'):
        raise HTTPException(status_code=400, detail='Invalid action')
    await db.promoter_requests.update_one({'id': request_id}, {'$set': {
        'status': 'approved' if action == 'approve' else 'rejected',
        'reviewedBy': current_user.email, 'reviewedAt': datetime.now(timezone.utc).isoformat(),
    }})
    if action == 'approve' and req.get('action') == 'remove' and req.get('promoterId'):
        promoter = await db.promoters.find_one({'id': req['promoterId']}, {'_id': 0})
        if promoter:
            await _log_promoter_event('deleted', promoter, current_user.email)
            if promoter.get('userId'):
                await db.users.delete_one({'id': promoter['userId']})
            await db.promoters.delete_one({'id': req['promoterId']})
    if action == 'approve' and req.get('action') == 'add':
        store = await db.stores.find_one({'storeId': req.get('storeId', '')}, {'_id': 0, 'name': 1})
        new_p = {
            'id': str(uuid.uuid4()), 'userId': None, 'name': req.get('name', ''), 'email': '',
            'mobile': req.get('mobile', ''), 'brand': req.get('brand', ''),
            'storeId': req.get('storeId', ''), 'storeName': store.get('name', '') if store else '',
            'category': req.get('category', 'Retail'), 'weeklyOffDay': 'Sunday',
            'joiningDate': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            'status': 'Active', 'pendingCredentials': True, 'createdVia': 'store_request',
            'createdAt': datetime.now(timezone.utc).isoformat(),
        }
        await db.promoters.insert_one(new_p)
        await _log_promoter_event('added', new_p, current_user.email)
    if action == 'approve' and req.get('action') == 'brand_change' and req.get('promoterId'):
        update_fields = {'brand': req.get('brand', '')}
        if req.get('category'):
            update_fields['category'] = req['category']
        await db.promoters.update_one({'id': req['promoterId']}, {'$set': update_fields})
    return {'success': True}


@router.get('/incharge/promoter-dashboard')
async def incharge_dashboard(brand: str = None, current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    return await _build_promoter_dashboard(brand=brand)


@router.get('/incharge/promoter-detail-list')
async def incharge_detail_list(list_type: str, brand: str = None, current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    return await _get_promoter_detail_list(list_type, brand=brand)


@router.get('/incharge/promoter-audit-log')
async def incharge_audit_log(date_from: str = None, date_to: str = None, action: str = None,
                             current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    return await _get_audit_log(date_from, date_to, action)


@router.get('/incharge/brands')
async def incharge_brands(current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    return await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)


@router.get('/incharge/stores')
async def incharge_stores(current_user: User = Depends(get_current_user)):
    _require_promoter_incharge(current_user)
    return await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).sort('name', 1).to_list(5000)

