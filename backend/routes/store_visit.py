"""Store Visit routes - retail head store visit checklist and reports."""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from pydantic import BaseModel, Field
import uuid
import logging

from core.security import User, get_current_user
from core.database import db
from core.config import GEOFENCE_RADIUS_METERS, MAX_PAGE_SIZE
from services.geo import calculate_distance_meters

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Store Visits"])

IST_OFFSET = timedelta(hours=5, minutes=30)


# ==================== MODELS ====================

class ChecklistItemCreate(BaseModel):
    title: str
    description: Optional[str] = None
    order: int = 0
    headType: str = 'head'  # head | head_mobile | head_marketing | head_accounts


class VisitChecklistRating(BaseModel):
    checklistItemId: str
    rating: int  # 1-10
    comment: Optional[str] = None
    photo: Optional[str] = None  # base64


class StoreVisitCreate(BaseModel):
    storeId: str
    storefrontPhoto: str  # base64
    latitude: float
    longitude: float


class StoreVisitSubmit(BaseModel):
    visitId: str
    ratings: List[VisitChecklistRating]


# ==================== ADMIN - CHECKLIST MANAGEMENT ====================

def _require_admin(u: User):
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


@router.get('/admin/visit-checklist')
async def get_checklist_items(head_type: str = None, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    query = {}
    if head_type:
        query['headType'] = head_type
    items = await db.visit_checklist_items.find(query, {'_id': 0}).sort('order', 1).to_list(200)
    return items


@router.post('/admin/visit-checklist')
async def create_checklist_item(item: ChecklistItemCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    doc = {
        'id': str(uuid.uuid4()),
        'title': item.title,
        'description': item.description,
        'order': item.order,
        'headType': item.headType,
        'active': True,
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }
    await db.visit_checklist_items.insert_one(doc)
    doc.pop('_id', None)
    return doc


@router.put('/admin/visit-checklist/{item_id}')
async def update_checklist_item(item_id: str, item: ChecklistItemCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.visit_checklist_items.update_one(
        {'id': item_id},
        {'$set': {'title': item.title, 'description': item.description, 'order': item.order}}
    )
    updated = await db.visit_checklist_items.find_one({'id': item_id}, {'_id': 0})
    return updated


@router.delete('/admin/visit-checklist/{item_id}')
async def delete_checklist_item(item_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.visit_checklist_items.delete_one({'id': item_id})
    return {'success': True}


# ==================== RETAIL HEAD - STORE VISIT FLOW ====================

HEAD_ROLES = ['head', 'head_mobile', 'head_marketing', 'head_accounts']


def _require_head(u: User):
    if u.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')


@router.get('/head/visit-stores')
async def get_visit_stores(current_user: User = Depends(get_current_user)):
    """Get stores assigned to this retail head for visit selection."""
    _require_head(current_user)
    store_ids = current_user.assignedStores or []
    stores = await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    return stores


@router.get('/head/visit-checklist')
async def get_head_checklist(current_user: User = Depends(get_current_user)):
    """Get active checklist items for this head type's visit."""
    _require_head(current_user)
    items = await db.visit_checklist_items.find(
        {'active': True, 'headType': current_user.role},
        {'_id': 0}
    ).sort('order', 1).to_list(200)
    # Fallback to 'head' checklist if no items for this specific role
    if not items:
        items = await db.visit_checklist_items.find(
            {'active': True, 'headType': 'head'},
            {'_id': 0}
        ).sort('order', 1).to_list(200)
    return items


@router.post('/head/visit/start')
async def start_store_visit(data: StoreVisitCreate, current_user: User = Depends(get_current_user)):
    """Start a store visit: geo-check + storefront photo."""
    _require_head(current_user)

    if data.storeId not in (current_user.assignedStores or []):
        raise HTTPException(status_code=403, detail='Store not assigned to you')

    store = await db.stores.find_one({'storeId': data.storeId}, {'_id': 0})
    if not store:
        raise HTTPException(status_code=404, detail='Store not found')

    # Geo-fencing check
    if store.get('latitude') and store.get('longitude'):
        distance = calculate_distance_meters(
            data.latitude, data.longitude, store['latitude'], store['longitude']
        )
        if distance > GEOFENCE_RADIUS_METERS:
            raise HTTPException(
                status_code=400,
                detail=f'You must be within {GEOFENCE_RADIUS_METERS}m of the store. Current distance: {round(distance)}m'
            )

    ist_now = datetime.now(timezone.utc) + IST_OFFSET
    visit = {
        'id': str(uuid.uuid4()),
        'retailHeadId': current_user.id,
        'retailHeadEmail': current_user.email,
        'storeId': data.storeId,
        'storeName': store.get('name', ''),
        'storefrontPhoto': data.storefrontPhoto,
        'latitude': data.latitude,
        'longitude': data.longitude,
        'date': ist_now.strftime('%Y-%m-%d'),
        'status': 'in_progress',
        'ratings': [],
        'startedAt': datetime.now(timezone.utc).isoformat(),
        'completedAt': None,
    }
    await db.store_visits.insert_one(visit)
    visit.pop('_id', None)
    return visit


@router.post('/head/visit/submit')
async def submit_store_visit(data: StoreVisitSubmit, current_user: User = Depends(get_current_user)):
    """Submit checklist ratings for a visit."""
    _require_head(current_user)

    visit = await db.store_visits.find_one({'id': data.visitId, 'retailHeadId': current_user.id}, {'_id': 0})
    if not visit:
        raise HTTPException(status_code=404, detail='Visit not found')

    ratings = []
    for r in data.ratings:
        if r.rating < 1 or r.rating > 10:
            raise HTTPException(status_code=400, detail=f'Rating must be 1-10, got {r.rating}')
        ratings.append({
            'checklistItemId': r.checklistItemId,
            'rating': r.rating,
            'comment': r.comment,
            'photo': r.photo,
        })

    avg_rating = round(sum(r['rating'] for r in ratings) / len(ratings), 1) if ratings else 0

    await db.store_visits.update_one(
        {'id': data.visitId},
        {'$set': {
            'ratings': ratings,
            'averageRating': avg_rating,
            'status': 'completed',
            'completedAt': datetime.now(timezone.utc).isoformat(),
        }}
    )
    return {'success': True, 'averageRating': avg_rating}


@router.get('/head/visit-history')
async def get_head_visit_history(current_user: User = Depends(get_current_user)):
    """Get this retail head's visit history."""
    _require_head(current_user)
    visits = await db.store_visits.find(
        {'retailHeadId': current_user.id},
        {'_id': 0, 'storefrontPhoto': 0, 'ratings.photo': 0}
    ).sort('startedAt', -1).limit(50).to_list(50)
    return visits


# ==================== ADMIN & POWER USER - VISIT REPORTS ====================

@router.get('/admin/visit-reports')
async def admin_visit_reports(
    date_from: str = None, date_to: str = None,
    retail_head_id: str = None, store_id: str = None,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return await _build_visit_report(date_from, date_to, retail_head_id, store_id)


@router.get('/power/visit-reports')
async def power_visit_reports(
    date_from: str = None, date_to: str = None,
    retail_head_id: str = None, store_id: str = None,
    current_user: User = Depends(get_current_user),
):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    head_ids = current_user.assignedRetailHeads or []
    # Only allow filtering within assigned heads
    if retail_head_id and retail_head_id != 'all' and retail_head_id not in head_ids:
        raise HTTPException(status_code=403, detail='Not authorized for this retail head')
    return await _build_visit_report(date_from, date_to, retail_head_id, store_id, head_ids)


@router.get('/admin/visit-detail/{visit_id}')
async def admin_visit_detail(visit_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role not in ('admin', 'power_user'):
        raise HTTPException(status_code=403, detail='Access denied')
    visit = await db.store_visits.find_one({'id': visit_id}, {'_id': 0})
    if not visit:
        raise HTTPException(status_code=404, detail='Visit not found')
    # Enrich with checklist item titles
    items = await db.visit_checklist_items.find({}, {'_id': 0}).to_list(200)
    item_map = {i['id']: i for i in items}
    for r in visit.get('ratings', []):
        ci = item_map.get(r.get('checklistItemId'), {})
        r['checklistTitle'] = ci.get('title', 'Unknown')
        r['checklistDescription'] = ci.get('description', '')
    return visit


# Also expose visit-detail for power users
@router.get('/power/visit-detail/{visit_id}')
async def power_visit_detail(visit_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    visit = await db.store_visits.find_one({'id': visit_id}, {'_id': 0})
    if not visit:
        raise HTTPException(status_code=404, detail='Visit not found')
    items = await db.visit_checklist_items.find({}, {'_id': 0}).to_list(200)
    item_map = {i['id']: i for i in items}
    for r in visit.get('ratings', []):
        ci = item_map.get(r.get('checklistItemId'), {})
        r['checklistTitle'] = ci.get('title', 'Unknown')
    return visit


async def _build_visit_report(date_from, date_to, retail_head_id, store_id, allowed_head_ids=None):
    query = {'status': 'completed'}

    if date_from or date_to:
        dq = {}
        if date_from:
            dq['$gte'] = date_from
        if date_to:
            dq['$lte'] = date_to
        query['date'] = dq
    else:
        # Default: last 30 days
        ist_now = datetime.now(timezone.utc) + IST_OFFSET
        query['date'] = {'$gte': (ist_now - timedelta(days=30)).strftime('%Y-%m-%d')}

    if retail_head_id and retail_head_id != 'all':
        query['retailHeadId'] = retail_head_id
    elif allowed_head_ids:
        query['retailHeadId'] = {'$in': allowed_head_ids}

    if store_id and store_id != 'all':
        query['storeId'] = store_id

    visits = await db.store_visits.find(
        query, {'_id': 0, 'storefrontPhoto': 0, 'ratings.photo': 0}
    ).sort('startedAt', -1).limit(500).to_list(500)

    # Monthly frequency: visits per retail head per store
    frequency = {}
    for v in visits:
        key = f"{v['retailHeadId']}_{v['storeId']}"
        month = v.get('date', '')[:7]
        if key not in frequency:
            frequency[key] = {'retailHeadEmail': v.get('retailHeadEmail', ''), 'storeName': v.get('storeName', ''), 'months': {}}
        frequency[key]['months'][month] = frequency[key]['months'].get(month, 0) + 1

    return {
        'visits': visits,
        'totalVisits': len(visits),
        'frequency': list(frequency.values()),
    }
