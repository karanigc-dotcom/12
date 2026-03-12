"""Newsflash / Alert Center — broadcast alerts with acknowledgement tracking."""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from pydantic import BaseModel
import uuid
import io
import logging
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE
from services.notifications import send_push_notification

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Newsflash"])

IST_OFFSET = timedelta(hours=5, minutes=30)
ALL_ROLES = ['admin', 'head', 'head_mobile', 'head_marketing', 'head_accounts',
             'manager', 'manager_mobile', 'manager_accounts', 'promoter', 'power_user']


class NewsflashCreate(BaseModel):
    title: str
    message: str
    severity: str = 'info'  # info / important / urgent
    targetRoles: List[str] = []
    targetStores: List[str] = []
    requiresAcknowledgement: bool = False
    expiryDate: str = ''  # YYYY-MM-DD
    active: bool = True


class AcknowledgeRequest(BaseModel):
    newsflashId: str


def _require_admin(u):
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


# ==================== ADMIN CRUD ====================

@router.get('/admin/newsflash')
async def admin_get_newsflash(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    items = await db.newsflash_messages.find({}, {'_id': 0}).sort('createdAt', -1).to_list(200)
    return items


@router.post('/admin/newsflash')
async def create_newsflash(data: NewsflashCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    doc = {
        'id': str(uuid.uuid4()),
        'title': data.title,
        'message': data.message,
        'severity': data.severity,
        'targetRoles': data.targetRoles,
        'targetStores': data.targetStores,
        'requiresAcknowledgement': data.requiresAcknowledgement,
        'expiryDate': data.expiryDate,
        'active': data.active,
        'createdBy': current_user.id,
        'createdByEmail': current_user.email,
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }
    await db.newsflash_messages.insert_one(doc)
    doc.pop('_id', None)

    # Send push notification for urgent alerts
    if data.severity == 'urgent' and data.active:
        user_query = {'role': {'$in': data.targetRoles}}
        if data.targetStores:
            user_query['storeId'] = {'$in': data.targetStores}
        users = await db.users.find(user_query, {'_id': 0, 'id': 1}).to_list(MAX_PAGE_SIZE)
        for u in users:
            try:
                await send_push_notification(u['id'], f'VALUE PLUS ALERT: {data.title}', data.message[:100], '/')
            except Exception:
                pass
        logger.info(f"Urgent newsflash push sent to {len(users)} users")

    return doc


@router.put('/admin/newsflash/{nf_id}')
async def update_newsflash(nf_id: str, data: NewsflashCreate, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.newsflash_messages.update_one({'id': nf_id}, {'$set': {
        'title': data.title, 'message': data.message, 'severity': data.severity,
        'targetRoles': data.targetRoles, 'targetStores': data.targetStores,
        'requiresAcknowledgement': data.requiresAcknowledgement,
        'expiryDate': data.expiryDate, 'active': data.active,
    }})
    return await db.newsflash_messages.find_one({'id': nf_id}, {'_id': 0})


@router.delete('/admin/newsflash/{nf_id}')
async def delete_newsflash(nf_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    await db.newsflash_messages.delete_one({'id': nf_id})
    await db.newsflash_acknowledgements.delete_many({'newsflashId': nf_id})
    return {'success': True}


# ==================== ADMIN STATUS DASHBOARD ====================

@router.get('/admin/newsflash/{nf_id}/status')
async def newsflash_status(nf_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    nf = await db.newsflash_messages.find_one({'id': nf_id}, {'_id': 0})
    if not nf:
        raise HTTPException(status_code=404, detail='Not found')

    # Count targeted users
    user_query = {'role': {'$in': nf.get('targetRoles', [])}}
    if nf.get('targetStores'):
        user_query['storeId'] = {'$in': nf['targetStores']}
    targeted_users = await db.users.find(user_query, {'_id': 0, 'id': 1, 'email': 1, 'role': 1, 'storeId': 1, 'storeName': 1}).to_list(MAX_PAGE_SIZE)

    # Get acknowledgements
    acks = await db.newsflash_acknowledgements.find({'newsflashId': nf_id}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    ack_user_ids = {a['userId'] for a in acks}

    user_status = []
    for u in targeted_users:
        acked = u['id'] in ack_user_ids
        user_status.append({
            'userId': u['id'], 'email': u['email'], 'role': u['role'],
            'storeId': u.get('storeId', ''), 'storeName': u.get('storeName', ''),
            'acknowledged': acked,
        })

    return {
        'newsflash': nf,
        'totalTargeted': len(targeted_users),
        'totalAcknowledged': len(ack_user_ids),
        'totalUnread': len(targeted_users) - len(ack_user_ids),
        'users': user_status,
    }


@router.get('/admin/newsflash/{nf_id}/export-unread')
async def export_unread(nf_id: str, current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    status = await newsflash_status(nf_id, current_user)
    unread = [u for u in status['users'] if not u['acknowledged']]

    wb = Workbook()
    ws = wb.active
    ws.title = 'Unread Users'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['Email', 'Role', 'Store ID', 'Store Name'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    for u in unread:
        ws.append([u['email'], u['role'], u['storeId'], u['storeName']])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 25
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename=unread_users_{nf_id[:8]}.xlsx'})


# ==================== USER-FACING ====================

@router.get('/newsflash')
async def get_my_newsflash(current_user: User = Depends(get_current_user)):
    """Get active alerts for the current user."""
    today = (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m-%d')

    query = {
        'active': True,
        'targetRoles': current_user.role,
        '$or': [{'expiryDate': ''}, {'expiryDate': None}, {'expiryDate': {'$gte': today}}],
    }
    alerts = await db.newsflash_messages.find(query, {'_id': 0}).sort('createdAt', -1).to_list(50)

    # Filter by targetStores if specified
    filtered = []
    for a in alerts:
        ts = a.get('targetStores', [])
        if ts and current_user.storeId and current_user.storeId not in ts:
            continue
        filtered.append(a)

    # Get user's acknowledgements
    ack_ids = set()
    if filtered:
        nf_ids = [a['id'] for a in filtered]
        acks = await db.newsflash_acknowledgements.find(
            {'newsflashId': {'$in': nf_ids}, 'userId': current_user.id}, {'_id': 0, 'newsflashId': 1}
        ).to_list(50)
        ack_ids = {a['newsflashId'] for a in acks}

    result = []
    for a in filtered:
        result.append({**a, 'acknowledged': a['id'] in ack_ids})

    return result


@router.post('/newsflash/acknowledge')
async def acknowledge_newsflash(req: AcknowledgeRequest, current_user: User = Depends(get_current_user)):
    """Mark an alert as read."""
    nf = await db.newsflash_messages.find_one({'id': req.newsflashId}, {'_id': 0})
    if not nf:
        raise HTTPException(status_code=404, detail='Alert not found')

    # Check if already acknowledged
    existing = await db.newsflash_acknowledgements.find_one(
        {'newsflashId': req.newsflashId, 'userId': current_user.id})
    if existing:
        return {'success': True, 'message': 'Already acknowledged'}

    await db.newsflash_acknowledgements.insert_one({
        'id': str(uuid.uuid4()),
        'newsflashId': req.newsflashId,
        'userId': current_user.id,
        'userEmail': current_user.email,
        'storeId': current_user.storeId or '',
        'acknowledgedAt': datetime.now(timezone.utc).isoformat(),
    })
    return {'success': True, 'message': 'Acknowledged'}
