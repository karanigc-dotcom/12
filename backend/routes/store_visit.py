"""Store Visit routes - retail head store visit checklist, checkout, and reports."""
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
HEAD_ROLES = ['head', 'head_mobile', 'head_marketing', 'head_accounts']


# ==================== MODELS ====================

class ChecklistItemCreate(BaseModel):
    title: str
    description: Optional[str] = None
    order: int = 0
    headType: str = 'head'
    photoRequired: bool = False


class VisitChecklistRating(BaseModel):
    checklistItemId: str
    rating: int
    comment: Optional[str] = None
    photo: Optional[str] = None


class StoreVisitCreate(BaseModel):
    storeId: str
    storefrontPhoto: str
    latitude: float
    longitude: float


class StoreVisitSubmit(BaseModel):
    visitId: str
    ratings: List[VisitChecklistRating]


class StoreVisitCheckout(BaseModel):
    visitId: str
    latitude: float
    longitude: float
    forceRemote: bool = False


# ==================== ADMIN - CHECKLIST MANAGEMENT ====================

def _require_admin(u: User):
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


def _require_head(u: User):
    if u.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')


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
        'photoRequired': item.photoRequired,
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
        {'$set': {'title': item.title, 'description': item.description, 'order': item.order, 'headType': item.headType, 'photoRequired': item.photoRequired}}
    )
    updated = await db.visit_checklist_items.find_one({'id': item_id}, {'_id': 0})
    return updated


@router.delete('/admin/visit-checklist/{item_id}')
async def delete_checklist_item(item_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.visit_checklist_items.delete_one({'id': item_id})
    return {'success': True}


# ==================== RETAIL HEAD - STORE VISIT FLOW ====================

@router.get('/head/visit-stores')
async def get_visit_stores(current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    store_ids = current_user.assignedStores or []
    stores = await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    return stores


@router.get('/head/visit-checklist')
async def get_head_checklist(current_user: User = Depends(get_current_user)):
    _require_head(current_user)
    items = await db.visit_checklist_items.find(
        {'active': True, 'headType': current_user.role}, {'_id': 0}
    ).sort('order', 1).to_list(200)
    if not items:
        items = await db.visit_checklist_items.find(
            {'active': True, 'headType': 'head'}, {'_id': 0}
        ).sort('order', 1).to_list(200)
    return items


@router.post('/head/visit/start')
async def start_store_visit(data: StoreVisitCreate, current_user: User = Depends(get_current_user)):
    _require_head(current_user)

    if data.storeId not in (current_user.assignedStores or []):
        raise HTTPException(status_code=403, detail='Store not assigned to you')

    store = await db.stores.find_one({'storeId': data.storeId}, {'_id': 0})
    if not store:
        raise HTTPException(status_code=404, detail='Store not found')

    if store.get('latitude') and store.get('longitude'):
        distance = calculate_distance_meters(data.latitude, data.longitude, store['latitude'], store['longitude'])
        if distance > GEOFENCE_RADIUS_METERS:
            raise HTTPException(status_code=400, detail=f'You must be within {GEOFENCE_RADIUS_METERS}m of the store. Distance: {round(distance)}m')

    ist_now = datetime.now(timezone.utc) + IST_OFFSET
    visit = {
        'id': str(uuid.uuid4()),
        'retailHeadId': current_user.id,
        'retailHeadEmail': current_user.email,
        'retailHeadRole': current_user.role,
        'storeId': data.storeId,
        'storeName': store.get('name', ''),
        'storefrontPhoto': data.storefrontPhoto,
        'checkinLatitude': data.latitude,
        'checkinLongitude': data.longitude,
        'date': ist_now.strftime('%Y-%m-%d'),
        'status': 'in_progress',
        'ratings': [],
        'startedAt': datetime.now(timezone.utc).isoformat(),
        'checklistCompletedAt': None,
        'checkoutAt': None,
        'checkoutLatitude': None,
        'checkoutLongitude': None,
        'timeSpentMinutes': None,
        'completedAt': None,
    }
    await db.store_visits.insert_one(visit)
    visit.pop('_id', None)
    return visit


@router.post('/head/visit/submit')
async def submit_store_visit(data: StoreVisitSubmit, current_user: User = Depends(get_current_user)):
    """Submit checklist ratings — visit moves to 'checklist_done', awaiting checkout."""
    _require_head(current_user)

    visit = await db.store_visits.find_one({'id': data.visitId, 'retailHeadId': current_user.id}, {'_id': 0})
    if not visit:
        raise HTTPException(status_code=404, detail='Visit not found')

    ratings = []
    for r in data.ratings:
        if r.rating < 1 or r.rating > 10:
            raise HTTPException(status_code=400, detail=f'Rating must be 1-10, got {r.rating}')
        ratings.append({'checklistItemId': r.checklistItemId, 'rating': r.rating, 'comment': r.comment, 'photo': r.photo})

    avg_rating = round(sum(r['rating'] for r in ratings) / len(ratings), 1) if ratings else 0

    await db.store_visits.update_one(
        {'id': data.visitId},
        {'$set': {
            'ratings': ratings,
            'averageRating': avg_rating,
            'status': 'checklist_done',
            'checklistCompletedAt': datetime.now(timezone.utc).isoformat(),
        }}
    )
    return {'success': True, 'averageRating': avg_rating, 'message': 'Checklist submitted. Please checkout when leaving the store.'}


@router.post('/head/visit/checkout')
async def checkout_store_visit(data: StoreVisitCheckout, current_user: User = Depends(get_current_user)):
    """Checkout from store — geo-verified, captures time spent."""
    _require_head(current_user)

    visit = await db.store_visits.find_one({'id': data.visitId, 'retailHeadId': current_user.id}, {'_id': 0})
    if not visit:
        raise HTTPException(status_code=404, detail='Visit not found')
    if visit.get('status') not in ('checklist_done', 'in_progress'):
        raise HTTPException(status_code=400, detail='Visit already checked out')

    # Geo-fencing check at checkout
    remote_checkout = False
    checkout_distance = None
    store = await db.stores.find_one({'storeId': visit['storeId']}, {'_id': 0})
    if store and store.get('latitude') and store.get('longitude'):
        distance = calculate_distance_meters(data.latitude, data.longitude, store['latitude'], store['longitude'])
        checkout_distance = round(distance)
        if distance > GEOFENCE_RADIUS_METERS:
            if not data.forceRemote:
                raise HTTPException(status_code=400, detail=f'You are {round(distance)}m from store. Use "Remote Checkout" if you already left.')
            remote_checkout = True

    now = datetime.now(timezone.utc)
    started = datetime.fromisoformat(visit['startedAt'].replace('Z', '+00:00')) if visit.get('startedAt') else now
    time_spent = round((now - started).total_seconds() / 60, 1)

    await db.store_visits.update_one(
        {'id': data.visitId},
        {'$set': {
            'status': 'completed',
            'checkoutAt': now.isoformat(),
            'checkoutLatitude': data.latitude,
            'checkoutLongitude': data.longitude,
            'checkoutDistance': checkout_distance,
            'remoteCheckout': remote_checkout,
            'timeSpentMinutes': time_spent,
            'completedAt': now.isoformat(),
        }}
    )
    msg = f'Remote checkout complete. Time: {time_spent} min. Distance: {checkout_distance}m' if remote_checkout else f'Checkout complete. Time: {time_spent} min.'
    return {'success': True, 'timeSpentMinutes': time_spent, 'remoteCheckout': remote_checkout, 'message': msg}


@router.get('/head/active-visit')
async def get_active_visit(current_user: User = Depends(get_current_user)):
    """Check if head has an active (in_progress or checklist_done) visit."""
    _require_head(current_user)
    visit = await db.store_visits.find_one(
        {'retailHeadId': current_user.id, 'status': {'$in': ['in_progress', 'checklist_done']}},
        {'_id': 0, 'storefrontPhoto': 0, 'ratings.photo': 0}
    )
    return {'activeVisit': visit}


@router.get('/head/visit-history')
async def get_head_visit_history(current_user: User = Depends(get_current_user)):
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
    head_type: str = None,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return await _build_visit_report(date_from, date_to, retail_head_id, store_id, head_type=head_type)


@router.get('/power/visit-reports')
async def power_visit_reports(
    date_from: str = None, date_to: str = None,
    retail_head_id: str = None, store_id: str = None,
    head_type: str = None,
    current_user: User = Depends(get_current_user),
):
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')
    head_ids = current_user.assignedRetailHeads or []
    if retail_head_id and retail_head_id != 'all' and retail_head_id not in head_ids:
        raise HTTPException(status_code=403, detail='Not authorized')
    return await _build_visit_report(date_from, date_to, retail_head_id, store_id, head_ids, head_type=head_type)


@router.get('/admin/visit-detail/{visit_id}')
async def admin_visit_detail(visit_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role not in ('admin', 'power_user'):
        raise HTTPException(status_code=403, detail='Access denied')
    visit = await db.store_visits.find_one({'id': visit_id}, {'_id': 0})
    if not visit:
        raise HTTPException(status_code=404, detail='Visit not found')
    items = await db.visit_checklist_items.find({}, {'_id': 0}).to_list(200)
    item_map = {i['id']: i for i in items}
    for r in visit.get('ratings', []):
        ci = item_map.get(r.get('checklistItemId'), {})
        r['checklistTitle'] = ci.get('title', 'Unknown')
        r['checklistDescription'] = ci.get('description', '')
    return visit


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


async def _build_visit_report(date_from, date_to, retail_head_id, store_id, allowed_head_ids=None, head_type=None):
    query = {'status': 'completed'}

    ist_now = datetime.now(timezone.utc) + IST_OFFSET
    if date_from or date_to:
        dq = {}
        if date_from:
            dq['$gte'] = date_from
        if date_to:
            dq['$lte'] = date_to
        query['date'] = dq
    else:
        query['date'] = {'$gte': (ist_now - timedelta(days=30)).strftime('%Y-%m-%d')}

    if retail_head_id and retail_head_id != 'all':
        query['retailHeadId'] = retail_head_id
    elif allowed_head_ids:
        query['retailHeadId'] = {'$in': allowed_head_ids}

    if store_id and store_id != 'all':
        query['storeId'] = store_id

    if head_type and head_type != 'all':
        query['retailHeadRole'] = head_type

    visits = await db.store_visits.find(
        query, {'_id': 0, 'storefrontPhoto': 0, 'ratings.photo': 0}
    ).sort('startedAt', -1).limit(500).to_list(500)

    # Get stores relevant to the filters for "not visited" analysis
    store_query = {}
    if retail_head_id and retail_head_id != 'all':
        # Specific head selected — show only their assigned stores
        head_user = await db.users.find_one({'id': retail_head_id}, {'_id': 0, 'assignedStores': 1})
        assigned = head_user.get('assignedStores', []) if head_user else []
        store_query['storeId'] = {'$in': assigned}
    elif head_type and head_type != 'all':
        # Head type selected — show stores that have this head type assigned
        from models.task import HEAD_ROLE_TO_STORE_FIELD
        field = HEAD_ROLE_TO_STORE_FIELD.get(head_type, 'retailHeadId')
        store_query[field] = {'$exists': True, '$ne': None}
    elif allowed_head_ids:
        all_head_fields = ['retailHeadId', 'retailHeadMobileId', 'marketingHeadId', 'accountsHeadId']
        store_query['$or'] = [{f: {'$in': allowed_head_ids}} for f in all_head_fields]

    all_stores = await db.stores.find(store_query, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(MAX_PAGE_SIZE)
    all_store_ids = {s['storeId'] for s in all_stores}
    store_name_map = {s['storeId']: s['name'] for s in all_stores}

    visited_store_ids = {v['storeId'] for v in visits}
    not_visited = [{'storeId': sid, 'storeName': store_name_map.get(sid, '')} for sid in all_store_ids - visited_store_ids]

    # Per-store analytics
    store_analytics = {}
    for v in visits:
        sid = v['storeId']
        if sid not in store_analytics:
            store_analytics[sid] = {
                'storeId': sid, 'storeName': v.get('storeName', ''),
                'totalVisits': 0, 'totalTimeMinutes': 0, 'avgRating': 0, 'ratings': [],
                'lastVisited': None, 'visitors': set(),
            }
        sa = store_analytics[sid]
        sa['totalVisits'] += 1
        sa['totalTimeMinutes'] += v.get('timeSpentMinutes') or 0
        if v.get('averageRating'):
            sa['ratings'].append(v['averageRating'])
        sa['visitors'].add(v.get('retailHeadEmail', ''))
        vdate = v.get('date', '')
        if not sa['lastVisited'] or vdate > sa['lastVisited']:
            sa['lastVisited'] = vdate

    for sa in store_analytics.values():
        sa['avgRating'] = round(sum(sa['ratings']) / len(sa['ratings']), 1) if sa['ratings'] else 0
        sa['avgTimeMinutes'] = round(sa['totalTimeMinutes'] / sa['totalVisits'], 1) if sa['totalVisits'] else 0
        sa['visitors'] = list(sa['visitors'])
        del sa['ratings']

    # Monthly frequency
    frequency = {}
    for v in visits:
        key = f"{v['retailHeadId']}_{v['storeId']}"
        month = v.get('date', '')[:7]
        if key not in frequency:
            frequency[key] = {'retailHeadEmail': v.get('retailHeadEmail', ''),
                              'retailHeadRole': v.get('retailHeadRole', ''),
                              'storeName': v.get('storeName', ''), 'storeId': v.get('storeId', ''), 'months': {}}
        frequency[key]['months'][month] = frequency[key]['months'].get(month, 0) + 1

    # Summary stats
    total_time = sum(v.get('timeSpentMinutes') or 0 for v in visits)
    avg_time = round(total_time / len(visits), 1) if visits else 0
    avg_rating = round(sum(v.get('averageRating') or 0 for v in visits) / len(visits), 1) if visits else 0

    return {
        'visits': visits,
        'totalVisits': len(visits),
        'stats': {
            'totalVisits': len(visits),
            'uniqueStoresVisited': len(visited_store_ids),
            'totalStores': len(all_store_ids),
            'notVisitedCount': len(not_visited),
            'avgTimeSpentMinutes': avg_time,
            'avgRating': avg_rating,
            'totalTimeMinutes': round(total_time, 1),
        },
        'storeAnalytics': list(store_analytics.values()),
        'notVisited': not_visited,
        'frequency': list(frequency.values()),
    }
