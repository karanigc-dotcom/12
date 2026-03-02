"""Promoter Management routes — master, attendance, verification, analytics."""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from pydantic import BaseModel
import uuid
import logging

from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Promoter Management"])

IST_OFFSET = timedelta(hours=5, minutes=30)
CATEGORIES = ['Retail', 'Mobile', 'Finance']
WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']


# ==================== MODELS ====================

class PromoterCreate(BaseModel):
    name: str
    mobile: str
    brand: str
    storeId: str
    category: str  # Retail / Mobile / Finance
    weeklyOffDay: str  # Monday, Tuesday, etc.
    joiningDate: str  # YYYY-MM-DD
    status: str = 'Active'  # Active / Inactive


class AttendanceMark(BaseModel):
    promoterId: str
    present: bool
    timeIn: Optional[str] = None
    photo: Optional[str] = None
    reason: Optional[str] = None  # reason if absent
    weekOff: bool = False


class AttendanceBulk(BaseModel):
    records: List[AttendanceMark]


class PromoterVerification(BaseModel):
    promoterId: str
    attendanceDate: str
    grooming: int  # 1-5
    uniform: int
    productKnowledge: int
    salesPush: int
    remarks: Optional[str] = None


def _require_admin(u: User):
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


def _require_manager(u: User):
    if u.role not in ('manager', 'manager_mobile', 'manager_accounts'):
        raise HTTPException(status_code=403, detail='Manager access required')


def _require_head(u: User):
    if u.role not in ('head', 'head_mobile', 'head_marketing', 'head_accounts'):
        raise HTTPException(status_code=403, detail='Head access required')


# ==================== ADMIN - PROMOTER MASTER ====================

@router.get('/admin/promoters')
async def get_promoters(store_id: str = None, category: str = None, status: str = None,
                        current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    query = {}
    if store_id:
        query['storeId'] = store_id
    if category:
        query['category'] = category
    if status:
        query['status'] = status
    promoters = await db.promoters.find(query, {'_id': 0}).sort('name', 1).to_list(MAX_PAGE_SIZE)
    return promoters


@router.post('/admin/promoters')
async def create_promoter(data: PromoterCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    store = await db.stores.find_one({'storeId': data.storeId}, {'_id': 0, 'name': 1})
    doc = {
        'id': str(uuid.uuid4()),
        'name': data.name,
        'mobile': data.mobile,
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
    return doc


@router.put('/admin/promoters/{promoter_id}')
async def update_promoter(promoter_id: str, data: PromoterCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    store = await db.stores.find_one({'storeId': data.storeId}, {'_id': 0, 'name': 1})
    await db.promoters.update_one({'id': promoter_id}, {'$set': {
        'name': data.name, 'mobile': data.mobile, 'brand': data.brand,
        'storeId': data.storeId, 'storeName': store.get('name', '') if store else '',
        'category': data.category, 'weeklyOffDay': data.weeklyOffDay,
        'joiningDate': data.joiningDate, 'status': data.status,
    }})
    updated = await db.promoters.find_one({'id': promoter_id}, {'_id': 0})
    return updated


@router.delete('/admin/promoters/{promoter_id}')
async def delete_promoter(promoter_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.promoters.delete_one({'id': promoter_id})
    return {'success': True}


# ==================== MANAGER - DAILY ATTENDANCE ====================

@router.get('/manager/promoters-today')
async def get_store_promoters_today(current_user: User = Depends(get_current_user)):
    """Get all active promoters for the manager's store with today's attendance status."""
    _require_manager(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    promoters = await db.promoters.find(
        {'storeId': current_user.storeId, 'status': 'Active'}, {'_id': 0}
    ).sort('name', 1).to_list(200)

    # Get today's attendance
    attendance = await db.promoter_attendance.find(
        {'storeId': current_user.storeId, 'date': today}, {'_id': 0}
    ).to_list(200)
    att_map = {a['promoterId']: a for a in attendance}

    result = []
    for p in promoters:
        att = att_map.get(p['id'])
        result.append({
            **p,
            'attendance': att,
            'marked': att is not None,
        })

    return {'date': today, 'promoters': result, 'total': len(promoters),
            'marked': len([r for r in result if r['marked']])}


@router.post('/manager/promoter-attendance')
async def submit_promoter_attendance(data: AttendanceBulk, current_user: User = Depends(get_current_user)):
    """Submit attendance for all promoters at once."""
    _require_manager(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    saved = 0
    for rec in data.records:
        promoter = await db.promoters.find_one({'id': rec.promoterId}, {'_id': 0})
        if not promoter or promoter.get('storeId') != current_user.storeId:
            continue

        await db.promoter_attendance.update_one(
            {'promoterId': rec.promoterId, 'date': today},
            {'$set': {
                'promoterId': rec.promoterId,
                'promoterName': promoter.get('name', ''),
                'brand': promoter.get('brand', ''),
                'category': promoter.get('category', ''),
                'storeId': current_user.storeId,
                'storeName': current_user.storeName or '',
                'date': today,
                'present': rec.present,
                'weekOff': rec.weekOff,
                'timeIn': rec.timeIn,
                'photo': rec.photo,
                'reason': rec.reason,
                'markedBy': current_user.email,
                'markedAt': datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True,
        )
        saved += 1

    return {'success': True, 'saved': saved}


# ==================== HEAD - VERIFICATION ====================

@router.get('/head/promoters-for-verification')
async def get_promoters_for_verification(store_id: str, current_user: User = Depends(get_current_user)):
    """Get promoters at a store for RM verification, filtered by head type."""
    _require_head(current_user)
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')

    # Filter categories by head role
    if current_user.role == 'head_mobile':
        categories = ['Mobile']
    else:
        categories = ['Retail', 'Finance']

    promoters = await db.promoters.find(
        {'storeId': store_id, 'status': 'Active', 'category': {'$in': categories}}, {'_id': 0}
    ).sort('name', 1).to_list(200)

    # Get today's attendance
    attendance = await db.promoter_attendance.find(
        {'storeId': store_id, 'date': today}, {'_id': 0}
    ).to_list(200)
    att_map = {a['promoterId']: a for a in attendance}

    # Get existing verifications
    verifications = await db.promoter_verifications.find(
        {'storeId': store_id, 'date': today, 'verifiedBy': current_user.id}, {'_id': 0}
    ).to_list(200)
    ver_map = {v['promoterId']: v for v in verifications}

    result = []
    for p in promoters:
        result.append({
            **p,
            'attendance': att_map.get(p['id']),
            'verification': ver_map.get(p['id']),
            'verified': p['id'] in ver_map,
        })

    return {'date': today, 'promoters': result, 'storeId': store_id}


@router.post('/head/verify-promoter')
async def verify_promoter(data: PromoterVerification, current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    for field in [data.grooming, data.uniform, data.productKnowledge, data.salesPush]:
        if field < 1 or field > 5:
            raise HTTPException(status_code=400, detail='Ratings must be 1-5')

    promoter = await db.promoters.find_one({'id': data.promoterId}, {'_id': 0})
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    avg = round((data.grooming + data.uniform + data.productKnowledge + data.salesPush) / 4, 1)

    await db.promoter_verifications.update_one(
        {'promoterId': data.promoterId, 'date': data.attendanceDate, 'verifiedBy': current_user.id},
        {'$set': {
            'promoterId': data.promoterId,
            'promoterName': promoter.get('name', ''),
            'brand': promoter.get('brand', ''),
            'category': promoter.get('category', ''),
            'storeId': promoter.get('storeId', ''),
            'storeName': promoter.get('storeName', ''),
            'date': data.attendanceDate,
            'grooming': data.grooming,
            'uniform': data.uniform,
            'productKnowledge': data.productKnowledge,
            'salesPush': data.salesPush,
            'averageRating': avg,
            'remarks': data.remarks,
            'verifiedBy': current_user.id,
            'verifiedByEmail': current_user.email,
            'verifiedAt': datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    return {'success': True, 'averageRating': avg}


# ==================== DASHBOARD ANALYTICS ====================

@router.get('/admin/promoter-dashboard')
async def admin_promoter_dashboard(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await _build_promoter_dashboard()


@router.get('/head/promoter-dashboard')
async def head_promoter_dashboard(current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    store_ids = current_user.assignedStores or []
    return await _build_promoter_dashboard(store_ids)


async def _build_promoter_dashboard(store_ids: list = None):
    ist = datetime.now(timezone.utc) + IST_OFFSET
    today = ist.strftime('%Y-%m-%d')
    thirty_days_ago = (ist - timedelta(days=30)).strftime('%Y-%m-%d')

    # Get promoters
    p_query = {'status': 'Active'}
    if store_ids:
        p_query['storeId'] = {'$in': store_ids}
    promoters = await db.promoters.find(p_query, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    promoter_ids = [p['id'] for p in promoters]
    total = len(promoters)

    # Today's attendance
    att_query = {'date': today}
    if store_ids:
        att_query['storeId'] = {'$in': store_ids}
    today_att = await db.promoter_attendance.find(att_query, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    present_today = len([a for a in today_att if a.get('present') and not a.get('weekOff')])
    absent_today = len([a for a in today_att if not a.get('present') and not a.get('weekOff')])
    week_off_today = len([a for a in today_att if a.get('weekOff')])

    # Brand-wise attendance today
    brand_att = {}
    for p in promoters:
        brand = p.get('brand', 'Unknown')
        if brand not in brand_att:
            brand_att[brand] = {'total': 0, 'present': 0}
        brand_att[brand]['total'] += 1
    for a in today_att:
        brand = a.get('brand', 'Unknown')
        if brand in brand_att and a.get('present') and not a.get('weekOff'):
            brand_att[brand]['present'] += 1
    brand_stats = [{'brand': b, 'total': v['total'], 'present': v['present'],
                    'percentage': round(v['present'] / v['total'] * 100) if v['total'] else 0}
                   for b, v in brand_att.items()]

    # Store-wise promoter gaps (stores with absent promoters today)
    store_gaps = {}
    for a in today_att:
        if not a.get('present') and not a.get('weekOff'):
            sid = a.get('storeId', '')
            if sid not in store_gaps:
                store_gaps[sid] = {'storeId': sid, 'storeName': a.get('storeName', ''), 'absentCount': 0, 'absent': []}
            store_gaps[sid]['absentCount'] += 1
            store_gaps[sid]['absent'].append(a.get('promoterName', ''))

    # Promoters absent 3+ times in 30 days
    att_30 = {'date': {'$gte': thirty_days_ago, '$lte': today}, 'present': False, 'weekOff': {'$ne': True}}
    if store_ids:
        att_30['storeId'] = {'$in': store_ids}
    absent_records = await db.promoter_attendance.find(att_30, {'_id': 0, 'promoterId': 1, 'promoterName': 1, 'brand': 1, 'storeName': 1}).to_list(5000)
    absent_count = {}
    for a in absent_records:
        pid = a.get('promoterId', '')
        if pid not in absent_count:
            absent_count[pid] = {'promoterName': a.get('promoterName', ''), 'brand': a.get('brand', ''), 'storeName': a.get('storeName', ''), 'count': 0}
        absent_count[pid]['count'] += 1
    frequent_absent = [{'promoterId': pid, **v} for pid, v in absent_count.items() if v['count'] >= 3]
    frequent_absent.sort(key=lambda x: x['count'], reverse=True)

    # RM verification pending (present today but not verified)
    verified_today_q = {'date': today}
    if store_ids:
        verified_today_q['storeId'] = {'$in': store_ids}
    verified_today = await db.promoter_verifications.find(verified_today_q, {'_id': 0, 'promoterId': 1}).to_list(MAX_PAGE_SIZE)
    verified_ids = {v['promoterId'] for v in verified_today}
    present_ids = {a['promoterId'] for a in today_att if a.get('present')}
    pending_verification = len(present_ids - verified_ids)

    return {
        'date': today,
        'totalPromoters': total,
        'presentToday': present_today,
        'absentToday': absent_today,
        'weekOffToday': week_off_today,
        'presentPercent': round(present_today / total * 100) if total else 0,
        'absentPercent': round(absent_today / total * 100) if total else 0,
        'brandStats': brand_stats,
        'storeGaps': list(store_gaps.values()),
        'frequentAbsent': frequent_absent,
        'pendingVerification': pending_verification,
    }
