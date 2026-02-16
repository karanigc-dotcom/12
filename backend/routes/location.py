"""Location tracking routes - hourly presence monitoring for store managers."""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone, timedelta
from typing import Optional
from pydantic import BaseModel
import logging

from core.security import User, get_current_user
from core.database import db
from core.config import GEOFENCE_RADIUS_METERS, MAX_PAGE_SIZE
from services.geo import calculate_distance_meters

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Location Tracking"])

# IST is UTC+5:30
IST_OFFSET = timedelta(hours=5, minutes=30)

# Hourly slots in IST: 10:30, 11:30, ..., 21:30
TRACKING_SLOTS_IST = [
    '10:30', '11:30', '12:30', '13:30', '14:30', '15:30',
    '16:30', '17:30', '18:30', '19:30', '20:30', '21:30',
]


def _utc_now_ist():
    """Return current time in IST as a datetime."""
    return datetime.now(timezone.utc) + IST_OFFSET


def _nearest_slot(ist_now: datetime) -> Optional[str]:
    """Return the nearest tracking slot if within ±10 min window, else None."""
    h, m = ist_now.hour, ist_now.minute
    for slot in TRACKING_SLOTS_IST:
        sh, sm = map(int, slot.split(':'))
        diff = abs((h * 60 + m) - (sh * 60 + sm))
        if diff <= 10:
            return slot
    return None


def _current_slot_exact(ist_now: datetime) -> str:
    """Return the slot label for the current time (rounded to nearest slot)."""
    h, m = ist_now.hour, ist_now.minute
    best = TRACKING_SLOTS_IST[0]
    best_diff = 9999
    for slot in TRACKING_SLOTS_IST:
        sh, sm = map(int, slot.split(':'))
        diff = abs((h * 60 + m) - (sh * 60 + sm))
        if diff < best_diff:
            best_diff = diff
            best = slot
    return best


class LocationPing(BaseModel):
    latitude: float
    longitude: float


# ==================== MANAGER ENDPOINTS ====================

@router.post('/manager/location-ping')
async def submit_location_ping(ping: LocationPing, current_user: User = Depends(get_current_user)):
    """Store manager submits their current location for attendance tracking."""
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')

    ist_now = _utc_now_ist()
    today_ist = ist_now.strftime('%Y-%m-%d')
    slot = _nearest_slot(ist_now)

    if not slot:
        return {'success': True, 'tracked': False, 'message': 'Not within a tracking window'}

    # Get store location
    store = await db.stores.find_one({'storeId': current_user.storeId}, {'_id': 0})
    if not store or not store.get('latitude') or not store.get('longitude'):
        return {'success': True, 'tracked': False, 'message': 'Store has no geo-coordinates'}

    distance = calculate_distance_meters(
        ping.latitude, ping.longitude,
        store['latitude'], store['longitude']
    )
    within_radius = distance <= GEOFENCE_RADIUS_METERS

    # Upsert: one document per manager per day, slots as a dict
    await db.location_pings.update_one(
        {'managerId': current_user.id, 'date': today_ist},
        {
            '$set': {
                f'slots.{slot}': {
                    'latitude': ping.latitude,
                    'longitude': ping.longitude,
                    'distance': round(distance),
                    'withinRadius': within_radius,
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                },
                'storeId': current_user.storeId,
                'storeName': current_user.storeName or '',
                'managerEmail': current_user.email,
                'updatedAt': datetime.now(timezone.utc).isoformat(),
            },
            '$setOnInsert': {
                'managerId': current_user.id,
                'date': today_ist,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            },
        },
        upsert=True,
    )

    logger.info(f"Location ping: {current_user.email} slot={slot} dist={round(distance)}m within={within_radius}")

    return {
        'success': True,
        'tracked': True,
        'slot': slot,
        'distance': round(distance),
        'withinRadius': within_radius,
        'radius': GEOFENCE_RADIUS_METERS,
    }


@router.get('/manager/tracking-status')
async def get_tracking_status(current_user: User = Depends(get_current_user)):
    """Get today's tracking status for the current manager."""
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')

    ist_now = _utc_now_ist()
    today_ist = ist_now.strftime('%Y-%m-%d')

    doc = await db.location_pings.find_one(
        {'managerId': current_user.id, 'date': today_ist},
        {'_id': 0}
    )

    return {
        'date': today_ist,
        'slots': TRACKING_SLOTS_IST,
        'pings': doc.get('slots', {}) if doc else {},
        'currentTimeIST': ist_now.strftime('%H:%M'),
    }


# ==================== ADMIN ENDPOINTS ====================

def _require_admin(u: User):
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


@router.get('/admin/location-report')
async def admin_location_report(
    date: str = None,
    current_user: User = Depends(get_current_user),
):
    """Get location report for all stores for a given date."""
    _require_admin(current_user)
    target = date or _utc_now_ist().strftime('%Y-%m-%d')
    return await _build_report(target)


@router.get('/power/location-report')
async def power_location_report(
    date: str = None,
    current_user: User = Depends(get_current_user),
):
    """Get location report filtered by power user's assigned retail heads."""
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')

    head_ids = current_user.assignedRetailHeads or []
    stores = await db.stores.find({'retailHeadId': {'$in': head_ids}}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    store_ids = [s['storeId'] for s in stores]

    target = date or _utc_now_ist().strftime('%Y-%m-%d')
    return await _build_report(target, store_ids)


async def _build_report(date: str, store_ids: list = None):
    """Build the attendance report grid."""
    # Get all managers (or filtered by store_ids)
    manager_query = {'role': 'manager'}
    if store_ids is not None:
        manager_query['storeId'] = {'$in': store_ids}
    managers = await db.users.find(manager_query, {'_id': 0, 'password': 0}).to_list(MAX_PAGE_SIZE)

    # Get all pings for this date
    ping_query = {'date': date}
    if store_ids is not None:
        ping_query['storeId'] = {'$in': store_ids}
    pings = await db.location_pings.find(ping_query, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    ping_map = {p['managerId']: p for p in pings}

    # Get store info
    all_store_ids = list(set(m.get('storeId', '') for m in managers if m.get('storeId')))
    stores = await db.stores.find({'storeId': {'$in': all_store_ids}}, {'_id': 0}).to_list(len(all_store_ids) or 1)
    store_map = {s['storeId']: s for s in stores}

    rows = []
    total_present = 0
    total_absent = 0
    total_no_data = 0

    for mgr in managers:
        ping = ping_map.get(mgr['id'], {})
        slots_data = ping.get('slots', {})
        store = store_map.get(mgr.get('storeId', ''), {})

        slot_results = {}
        for slot in TRACKING_SLOTS_IST:
            sd = slots_data.get(slot)
            if sd:
                status = 'present' if sd.get('withinRadius') else 'absent'
                slot_results[slot] = {
                    'status': status,
                    'distance': sd.get('distance', 0),
                    'timestamp': sd.get('timestamp', ''),
                }
                if status == 'present':
                    total_present += 1
                else:
                    total_absent += 1
            else:
                slot_results[slot] = {'status': 'no_data'}
                total_no_data += 1

        rows.append({
            'managerId': mgr['id'],
            'managerEmail': mgr['email'],
            'storeId': mgr.get('storeId', ''),
            'storeName': mgr.get('storeName', store.get('name', '')),
            'retailHeadId': store.get('retailHeadId', ''),
            'retailHeadName': store.get('retailHeadName', ''),
            'slots': slot_results,
        })

    return {
        'date': date,
        'trackingSlots': TRACKING_SLOTS_IST,
        'radius': GEOFENCE_RADIUS_METERS,
        'managers': rows,
        'stats': {
            'totalManagers': len(managers),
            'totalPresent': total_present,
            'totalAbsent': total_absent,
            'totalNoData': total_no_data,
        },
    }
