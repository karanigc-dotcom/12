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

from core.security import User, hash_password, get_current_user, require_admin, require_manager, require_head, require_head_or_incharge, require_promoter_incharge
from core.database import db
from core.config import MAX_PAGE_SIZE, GEOFENCE_RADIUS_METERS, IST_OFFSET
from services.geo import calculate_distance_meters
from routes.utils import build_date_filter

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Promoter Management"])

CATEGORIES = ['Retail', 'Mobile', 'Finance']
ACTIVE_STATUS = 'active'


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
    status: str = 'active'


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




# ==================== ADMIN - PROMOTER MASTER ====================

@router.get('/admin/promoters')
async def get_promoters(store_id: str = None, category: str = None, status: str = None,
                        page: int = 1, page_size: int = 50, search: str = None,
                        current_user: User = Depends(get_current_user)):
    require_admin(current_user)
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
    require_admin(current_user)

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
    require_admin(current_user)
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
    require_admin(current_user)
    promoter = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')
    if not promoter.get('userId'):
        raise HTTPException(status_code=400, detail='Promoter has no user account')
    await db.users.update_one({'id': promoter['userId']}, {'$set': {'password': hash_password(new_password)}})
    return {'success': True, 'message': f'Password reset for {promoter.get("name", "")}'}


@router.delete('/admin/promoters/{promoter_id}')
async def delete_promoter(promoter_id: str, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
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
    require_admin(current_user)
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
    require_admin(current_user)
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


@router.get('/admin/export-promoters')
async def export_promoters(
    store_id: str = None,
    category: str = None,
    status: str = None,
    search: str = None,
    current_user: User = Depends(get_current_user),
):
    """Export promoters as a 9-column Excel file (same format as bulk upload template).
    Accepts optional `store_id`, `category`, `status`, `search` query params — if provided,
    only matching promoters are exported (mirrors the filters on /admin/promoters).
    Password column is intentionally left blank (hashed in DB; not re-exportable)."""
    require_admin(current_user)

    query: dict = {}
    if store_id and store_id != 'all':
        query['storeId'] = store_id
    if category and category != 'all':
        query['category'] = category
    if status and status != 'all':
        query['status'] = status
    if search:
        query['$or'] = [
            {'name': {'$regex': search, '$options': 'i'}},
            {'brand': {'$regex': search, '$options': 'i'}},
            {'email': {'$regex': search, '$options': 'i'}},
        ]

    promoters = await db.promoters.find(
        query, {'_id': 0, 'password': 0, 'passwordHash': 0}
    ).sort('name', 1).to_list(10000)

    # Hydrate login IDs from users collection (promoter logs in as user)
    user_ids = [p.get('userId') for p in promoters if p.get('userId')]
    users = await db.users.find(
        {'id': {'$in': user_ids}}, {'_id': 0, 'id': 1, 'email': 1}
    ).to_list(10000)
    user_email_map = {u['id']: u.get('email', '') for u in users}

    wb = Workbook()
    ws = wb.active
    ws.title = 'Promoters'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = ['Name', 'Login ID', 'Password', 'Mobile', 'Brand', 'StoreId',
               'Category (Retail/Mobile/Finance)', 'Weekly Off Day', 'Joining Date']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont

    for p in promoters:
        login_id = user_email_map.get(p.get('userId', ''), p.get('email', ''))
        ws.append([
            p.get('name', ''),
            login_id,
            '',  # password never re-exported
            p.get('mobile', ''),
            p.get('brand', ''),
            p.get('storeId', ''),
            p.get('category', ''),
            p.get('weeklyOffDay', ''),
            p.get('joiningDate', ''),
        ])

    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 20

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=promoters_export.xlsx'},
    )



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
    require_admin(current_user)
    from pymongo import InsertOne
    contents = await file.read()
    ws = openpyxl.load_workbook(io.BytesIO(contents), data_only=True).active
    col_map = _parse_promoter_headers(ws)
    results = {'created': 0, 'skipped': 0, 'errors': [], 'total': 0}

    store_names = {s['storeId']: s.get('name', '') for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(5000)}
    existing_emails = {p['email'] for p in await db.promoters.find({'email': {'$ne': ''}}, {'_id': 0, 'email': 1}).to_list(MAX_PAGE_SIZE)}
    existing_users = {u['email'] for u in await db.users.find({'role': 'promoter'}, {'_id': 0, 'email': 1}).to_list(MAX_PAGE_SIZE)}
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
                'status': 'active', 'createdAt': datetime.now(timezone.utc).isoformat(),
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
    require_admin(current_user)
    from pymongo import UpdateOne
    contents = await file.read()
    ws = openpyxl.load_workbook(io.BytesIO(contents), data_only=True).active
    col_map = _parse_promoter_headers(ws)
    results = {'updated': 0, 'notFound': 0, 'credentialsCreated': 0, 'errors': [], 'total': 0}

    all_promoters = await db.promoters.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    email_map = {p['email']: p for p in all_promoters if p.get('email')}
    store_names = {s['storeId']: s.get('name', '') for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(5000)}
    existing_users = {u['email'] for u in await db.users.find({'role': 'promoter'}, {'_id': 0, 'email': 1}).to_list(MAX_PAGE_SIZE)}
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
    require_admin(current_user)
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
    all_promoters = await db.promoters.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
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
    require_admin(current_user)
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
                    'status': 'active', 'createdAt': datetime.now(timezone.utc).isoformat(),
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
    require_manager(current_user)

    # manager_accounts should not see promoters
    if current_user.role == 'manager_accounts':
        return {'promoters': [], 'date': '', 'pendingRequests': [], 'attendanceConfirmed': False, 'confirmedAt': None}

    # Use FRESH storeId from DB — JWT can lag right after a new store assignment
    fresh = await db.users.find_one({'id': current_user.id}, {'_id': 0, 'storeId': 1})
    store_id = (fresh or {}).get('storeId') or current_user.storeId
    if not store_id:
        return {'promoters': [], 'date': '', 'pendingRequests': [], 'attendanceConfirmed': False, 'confirmedAt': None}

    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    # Filter by category based on manager type
    p_query = {'storeId': store_id, 'status': ACTIVE_STATUS}
    if current_user.role == 'manager_mobile':
        p_query['category'] = 'Mobile'
    elif current_user.role == 'manager':
        p_query['category'] = {'$in': ['Retail', 'Finance']}

    promoters = await db.promoters.find(p_query, {'_id': 0}).sort('name', 1).to_list(5000)

    attendance = await db.promoter_attendance.find(
        {'storeId': store_id, 'date': today}, {'_id': 0}
    ).to_list(200)
    att_map = {a['promoterId']: a for a in attendance}

    result = []
    for p in promoters:
        att = att_map.get(p['id'])
        result.append({**p, 'attendance': att, 'present': att.get('present') if att else None})

    # Pending requests
    requests = await db.promoter_requests.find(
        {'storeId': store_id, 'status': 'pending'}, {'_id': 0}
    ).to_list(50)

    # Check if manager has confirmed today's attendance
    confirmation = await db.attendance_confirmations.find_one(
        {'storeId': store_id, 'date': today, 'confirmedBy': current_user.id}, {'_id': 0}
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
    require_manager(current_user)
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
    require_manager(current_user)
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
    require_manager(current_user)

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
    require_head(current_user)
    store_ids = current_user.assignedStores or []
    query = {'storeId': {'$in': store_ids}, 'status': ACTIVE_STATUS}
    if store_id and store_id != 'all':
        query['storeId'] = store_id
    if category and category != 'all':
        query['category'] = category
    return await db.promoters.find(query, {'_id': 0}).sort('name', 1).to_list(MAX_PAGE_SIZE)



@router.get('/head/promoter-requests')
async def get_head_promoter_requests(current_user: User = Depends(get_current_user)):
    """Pending promoter add/remove/brand-change requests for stores this
    head manages.

    Routing rule (revised after `head_mobile` users were sometimes set up
    without `assignedStores`, causing Mobile-category requests to vanish
    from every head dashboard):

      • `head_mobile` sees: requests where `reviewHeadType == 'head_mobile'`
        AND the store is in their `assignedStores`.

      • `head` (the generic retail head) sees: requests with
        `reviewHeadType in ['head', None]` for their assigned stores, PLUS
        any `reviewHeadType == 'head_mobile'` requests for their stores
        that no `head_mobile` user is actually configured to handle (so
        Mobile requests don't get orphaned).

      • `head_marketing` / `head_accounts` see only their own type.

    This guarantees no request stays invisible even when the head_*
    role distribution is incomplete in the users collection.
    """
    require_head(current_user)
    store_ids = current_user.assignedStores or []
    if not store_ids:
        return []

    base = {'storeId': {'$in': store_ids}, 'status': 'pending'}

    role = current_user.role
    if role == 'head_mobile':
        base['reviewHeadType'] = 'head_mobile'
    elif role == 'head':
        # Find which stores actually have a `head_mobile` user covering
        # them. For everything else, the generic head should see the
        # Mobile requests too (otherwise they're orphaned).
        head_mobile_covered: set[str] = set()
        cur = db.users.find(
            {'role': 'head_mobile', 'assignedStores': {'$in': store_ids}},
            {'_id': 0, 'assignedStores': 1},
        )
        async for u in cur:
            for s in (u.get('assignedStores') or []):
                head_mobile_covered.add(s)
        orphan_mobile_stores = [s for s in store_ids if s not in head_mobile_covered]
        # OR clause: regular head requests for ANY assigned store, OR
        # Mobile requests for stores that have no head_mobile assignee.
        or_clauses = [{'reviewHeadType': {'$in': ['head', None]}}]
        if orphan_mobile_stores:
            or_clauses.append({
                'reviewHeadType': 'head_mobile',
                'storeId': {'$in': orphan_mobile_stores},
            })
        base['$or'] = or_clauses
    else:
        # head_marketing / head_accounts → only own type, no fallback.
        base['reviewHeadType'] = role

    return await db.promoter_requests.find(base, {'_id': 0}).sort('requestedAt', -1).to_list(100)


@router.post('/head/promoter-request-review')
async def review_promoter_request(request_id: str, action: str, current_user: User = Depends(get_current_user)):
    """Head approves/rejects a promoter add/remove request."""
    require_head(current_user)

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
            'status': 'active',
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
    require_head(current_user)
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
    require_head(current_user)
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




# ==================== ADMIN - MASTER RESET ====================

@router.post('/admin/promoters/master-reset')
async def master_reset_promoters(current_user: User = Depends(get_current_user)):
    """Delete ALL promoters, their user accounts, attendance, verifications, and requests."""
    require_admin(current_user)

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



@router.post('/admin/promoters/cleanup-data')
async def cleanup_promoter_data(current_user: User = Depends(get_current_user)):
    """Fix corrupted data: clear mobile fields that contain category text."""
    require_admin(current_user)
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
    require_promoter_incharge(current_user)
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
    require_promoter_incharge(current_user)
    pending = await db.promoters.find(
        {'$or': [{'userId': None}, {'userId': {'$exists': False}}, {'pendingCredentials': True}, {'email': ''}, {'email': {'$exists': False}}]},
        {'_id': 0}
    ).sort('createdAt', -1).to_list(5000)
    return {'promoters': pending, 'total': len(pending)}


@router.post('/incharge/set-credentials/{promoter_id}')
async def incharge_set_credentials(promoter_id: str, email: str, password: str = '123',
                                   current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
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
    require_promoter_incharge(current_user)
    return await db.promoter_requests.find({'status': 'pending'}, {'_id': 0}).sort('requestedAt', -1).to_list(500)


@router.post('/incharge/promoter-request-review')
async def incharge_review_request(request_id: str, action: str, current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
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
            'status': 'active', 'pendingCredentials': True, 'createdVia': 'store_request',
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



@router.get('/incharge/brands')
async def incharge_brands(current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
    return await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)


@router.get('/incharge/stores')
async def incharge_stores(current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
    return await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).sort('name', 1).to_list(5000)

