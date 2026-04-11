"""Lead Management & CRM Routes — full lifecycle CRUD with AI scoring."""
from fastapi import APIRouter, HTTPException, Depends, Query
from datetime import datetime, timezone, timedelta
from typing import Optional
from pydantic import BaseModel, Field, field_validator
import uuid
import logging

from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE
from services.lead_ai import score_lead, analyze_update

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/leads", tags=["Lead Management"])

# Allowed roles
CRM_ROLES = ['crm', 'admin']
HEAD_ROLES = ['head', 'head_mobile', 'head_marketing', 'head_accounts']
MANAGER_ROLES = ['manager', 'manager_mobile', 'manager_accounts']
ALL_LEAD_ROLES = CRM_ROLES + HEAD_ROLES + MANAGER_ROLES


def require_lead_access(user: User):
    if user.role not in ALL_LEAD_ROLES:
        raise HTTPException(status_code=403, detail='No access to leads')


def require_crm(user: User):
    if user.role not in CRM_ROLES:
        raise HTTPException(status_code=403, detail='CRM access required')


# --- Pydantic Models ---
class LeadCreate(BaseModel):
    customerName: str
    mobileNumber: str
    alternateNumber: Optional[str] = ''
    productInterested: str = ''
    leadSource: str = 'Walk-in'
    city: str = ''
    area: str = ''
    assignedStoreId: str
    notes: str = ''
    priority: str = 'Warm'
    expectedClosureDate: Optional[str] = None

    @field_validator('mobileNumber')
    @classmethod
    def mobile_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError('Mobile number is required')
        return v.strip()


class LeadUpdate(BaseModel):
    status: str
    notes: Optional[str] = ''
    nextFollowUpDate: Optional[str] = None


class LeadRemark(BaseModel):
    remark: str


class LeadReassign(BaseModel):
    newStoreId: str
    reason: str = ''


# --- Helper Functions ---
async def _enrich_lead(lead: dict) -> dict:
    """Add computed fields to a lead document for API response."""
    store = await db.stores.find_one({'storeId': lead.get('assignedStoreId')}, {'_id': 0, 'name': 1, 'retailHeadId': 1, 'retailHeadName': 1})
    lead['storeName'] = store.get('name', '') if store else ''
    lead['retailHeadName'] = store.get('retailHeadName', '') if store else ''

    # Compute days since creation
    try:
        created = datetime.fromisoformat(lead['createdAt'].replace('Z', '+00:00'))
        lead['daysSinceCreation'] = (datetime.now(timezone.utc) - created).days
    except Exception:
        lead['daysSinceCreation'] = 0

    # Check escalation conditions
    lead['isEscalated'] = _check_escalation(lead)
    return lead


def _check_escalation(lead: dict) -> bool:
    """Check if lead should be escalated."""
    ai = lead.get('aiScore', {})
    # Escalate if: high probability but not closed, or no update in 24hrs, or poor quality updates
    if ai.get('closureProbability', 0) >= 70 and lead.get('status') not in ('Closed Won', 'Closed Lost'):
        return True
    if lead.get('lastUpdateAt'):
        try:
            last = datetime.fromisoformat(lead['lastUpdateAt'].replace('Z', '+00:00'))
            if (datetime.now(timezone.utc) - last).total_seconds() > 86400:
                return True
        except Exception:
            pass
    if ai.get('updateQuality') == 'poor':
        return True
    return False


async def _auto_assign_manager(store_id: str) -> dict:
    """Find the store's assigned manager."""
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not store:
        return {'managerId': None, 'managerEmail': None, 'retailHeadId': store_id}

    # Find the primary manager for this store
    manager = await db.users.find_one(
        {'storeId': store_id, 'role': {'$in': ['manager', 'manager_mobile', 'manager_accounts']}},
        {'_id': 0, 'id': 1, 'email': 1, 'role': 1}
    )
    return {
        'managerId': manager['id'] if manager else None,
        'managerEmail': manager['email'] if manager else None,
        'retailHeadId': store.get('retailHeadId', ''),
        'retailHeadName': store.get('retailHeadName', ''),
    }


def _add_timeline_event(lead: dict, event_type: str, note: str, user_email: str, extra: dict = None):
    """Add an event to the lead timeline."""
    event = {
        'id': str(uuid.uuid4()),
        'type': event_type,
        'note': note,
        'userEmail': user_email,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    if extra:
        event.update(extra)
    if 'timeline' not in lead:
        lead['timeline'] = []
    lead['timeline'].append(event)


# --- LEAD CRUD ---

@router.post('/create')
async def create_lead(data: LeadCreate, current_user: User = Depends(get_current_user)):
    """Create a new lead (CRM/Admin only)."""
    require_crm(current_user)

    # Auto-assign manager
    assignment = await _auto_assign_manager(data.assignedStoreId)

    lead = {
        'id': str(uuid.uuid4()),
        'customerName': data.customerName,
        'mobileNumber': data.mobileNumber,
        'alternateNumber': data.alternateNumber,
        'productInterested': data.productInterested,
        'leadSource': data.leadSource,
        'city': data.city,
        'area': data.area,
        'assignedStoreId': data.assignedStoreId,
        'assignedManagerId': assignment['managerId'],
        'assignedManagerEmail': assignment['managerEmail'],
        'retailHeadId': assignment['retailHeadId'],
        'retailHeadName': assignment.get('retailHeadName', ''),
        'notes': data.notes,
        'priority': data.priority,
        'expectedClosureDate': data.expectedClosureDate,
        'status': 'New',
        'createdBy': current_user.email,
        'createdAt': datetime.now(timezone.utc).isoformat(),
        'lastUpdateAt': datetime.now(timezone.utc).isoformat(),
        'timeline': [],
        'aiScore': {},
        'escalationHistory': [],
    }

    # Add creation event to timeline
    _add_timeline_event(lead, 'created', f'Lead created by {current_user.email}', current_user.email)
    if assignment['managerId']:
        _add_timeline_event(lead, 'assigned', f'Auto-assigned to {assignment["managerEmail"]}', 'system')

    # AI Score on creation
    try:
        lead['aiScore'] = await score_lead(lead)
        _add_timeline_event(lead, 'ai_score', f'AI Score: {lead["aiScore"].get("temperature")} ({lead["aiScore"].get("closureProbability")}%)', 'AI')
    except Exception as e:
        logger.warning(f"AI scoring failed on create: {e}")

    await db.leads.insert_one(lead)
    lead.pop('_id', None)
    return {'success': True, 'lead': await _enrich_lead(lead)}


@router.get('/list')
async def list_leads(
    status: str = None,
    priority: str = None,
    store_id: str = None,
    search: str = None,
    escalated: bool = None,
    follow_up_date: str = None,
    page: int = 1,
    page_size: int = 50,
    current_user: User = Depends(get_current_user),
):
    """List leads with role-based filtering."""
    require_lead_access(current_user)

    query = {}

    # Role-based filtering
    if current_user.role in CRM_ROLES:
        pass  # CRM/Admin see all
    elif current_user.role in HEAD_ROLES:
        # Head sees only leads for their assigned stores
        assigned = current_user.assignedStores or []
        query['assignedStoreId'] = {'$in': assigned} if assigned else '__none__'
    elif current_user.role in MANAGER_ROLES:
        # Manager sees only their assigned leads
        query['assignedManagerId'] = current_user.id

    # Filters
    if status and status != 'all':
        query['status'] = status
    if priority and priority != 'all':
        query['priority'] = priority
    if store_id and store_id != 'all':
        query['assignedStoreId'] = store_id
    if escalated:
        query['$or'] = [
            {'aiScore.closureProbability': {'$gte': 70}, 'status': {'$nin': ['Closed Won', 'Closed Lost']}},
            {'aiScore.updateQuality': 'poor'},
        ]
    if follow_up_date:
        query['nextFollowUpDate'] = follow_up_date
    if search:
        query['$or'] = [
            {'customerName': {'$regex': search, '$options': 'i'}},
            {'mobileNumber': {'$regex': search}},
            {'productInterested': {'$regex': search, '$options': 'i'}},
        ]

    page_size = min(page_size, MAX_PAGE_SIZE)
    skip = (page - 1) * page_size

    leads = await db.leads.find(query, {'_id': 0}).sort('lastUpdateAt', -1).skip(skip).limit(page_size).to_list(page_size)
    total = await db.leads.count_documents(query, maxTimeMS=5000)

    # Enrich with computed fields
    enriched = []
    stores_cache = {}
    for lead in leads:
        sid = lead.get('assignedStoreId', '')
        if sid not in stores_cache:
            s = await db.stores.find_one({'storeId': sid}, {'_id': 0, 'name': 1, 'retailHeadName': 1})
            stores_cache[sid] = s or {}
        st = stores_cache[sid]
        lead['storeName'] = st.get('name', '')
        lead['retailHeadName'] = st.get('retailHeadName', '')
        lead['isEscalated'] = _check_escalation(lead)
        enriched.append(lead)

    return {'leads': enriched, 'total': total, 'page': page, 'pageSize': page_size}


@router.get('/detail/{lead_id}')
async def get_lead_detail(lead_id: str, current_user: User = Depends(get_current_user)):
    """Get full lead details with timeline."""
    require_lead_access(current_user)

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    # Access check
    if current_user.role in MANAGER_ROLES and lead.get('assignedManagerId') != current_user.id:
        raise HTTPException(status_code=403, detail='Not your lead')
    if current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        if lead.get('assignedStoreId') not in assigned:
            raise HTTPException(status_code=403, detail='Lead not in your stores')

    return await _enrich_lead(lead)


@router.post('/update/{lead_id}')
async def update_lead(lead_id: str, data: LeadUpdate, current_user: User = Depends(get_current_user)):
    """Update lead status (Store Manager, CRM, Admin)."""
    require_lead_access(current_user)

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    # Access check for managers
    if current_user.role in MANAGER_ROLES and lead.get('assignedManagerId') != current_user.id:
        raise HTTPException(status_code=403, detail='Not your lead')

    # Validation: cannot close without notes
    if data.status in ('Closed Won', 'Closed Lost') and not data.notes:
        raise HTTPException(status_code=400, detail='Notes required to close a lead')

    # AI NLP analysis on the update
    ai_analysis = None
    if data.notes:
        try:
            ai_analysis = await analyze_update(lead, data.notes)
        except Exception as e:
            logger.warning(f"AI NLP failed: {e}")

    # Build timeline event
    note = f'Status: {data.status}'
    if data.notes:
        note += f' | {data.notes}'
    if ai_analysis and ai_analysis.get('flagged'):
        note += ' [AI: Low Quality Update]'

    update_doc = {
        'status': data.status,
        'lastUpdateAt': datetime.now(timezone.utc).isoformat(),
        'lastUpdateBy': current_user.email,
    }
    if data.nextFollowUpDate:
        update_doc['nextFollowUpDate'] = data.nextFollowUpDate
    if ai_analysis:
        update_doc['lastUpdateQuality'] = ai_analysis.get('quality', 'average')

    # Add timeline
    timeline_event = {
        'id': str(uuid.uuid4()),
        'type': 'status_update',
        'note': note,
        'userEmail': current_user.email,
        'status': data.status,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    if ai_analysis:
        timeline_event['aiAnalysis'] = ai_analysis

    await db.leads.update_one({'id': lead_id}, {
        '$set': update_doc,
        '$push': {'timeline': timeline_event},
    })

    # Re-score lead after update
    updated_lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    try:
        new_score = await score_lead(updated_lead)
        score_event = {
            'id': str(uuid.uuid4()),
            'type': 'ai_score',
            'note': f'AI Re-scored: {new_score.get("temperature")} ({new_score.get("closureProbability")}%) — {new_score.get("suggestion")}',
            'userEmail': 'AI',
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }
        await db.leads.update_one({'id': lead_id}, {
            '$set': {'aiScore': new_score},
            '$push': {'timeline': score_event},
        })
    except Exception as e:
        logger.warning(f"AI re-scoring failed: {e}")

    return {'success': True, 'message': f'Lead updated to {data.status}'}


@router.post('/remark/{lead_id}')
async def add_remark(lead_id: str, data: LeadRemark, current_user: User = Depends(get_current_user)):
    """Add internal remark (CRM, Admin, Head)."""
    if current_user.role not in CRM_ROLES + HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Cannot add remarks')

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0, 'id': 1})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    event = {
        'id': str(uuid.uuid4()),
        'type': 'remark',
        'note': data.remark,
        'userEmail': current_user.email,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    await db.leads.update_one({'id': lead_id}, {
        '$push': {'timeline': event},
        '$set': {'lastUpdateAt': datetime.now(timezone.utc).isoformat()},
    })
    return {'success': True}


@router.post('/reassign/{lead_id}')
async def reassign_lead(lead_id: str, data: LeadReassign, current_user: User = Depends(get_current_user)):
    """Reassign lead to a different store (CRM/Admin only)."""
    require_crm(current_user)

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    assignment = await _auto_assign_manager(data.newStoreId)

    event = {
        'id': str(uuid.uuid4()),
        'type': 'reassigned',
        'note': f'Reassigned from {lead.get("assignedStoreId")} to {data.newStoreId}. Reason: {data.reason}',
        'userEmail': current_user.email,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }

    await db.leads.update_one({'id': lead_id}, {
        '$set': {
            'assignedStoreId': data.newStoreId,
            'assignedManagerId': assignment['managerId'],
            'assignedManagerEmail': assignment['managerEmail'],
            'retailHeadId': assignment['retailHeadId'],
            'lastUpdateAt': datetime.now(timezone.utc).isoformat(),
        },
        '$push': {'timeline': event},
    })
    return {'success': True, 'newManager': assignment['managerEmail']}


@router.post('/escalate/{lead_id}')
async def escalate_lead(lead_id: str, data: LeadRemark, current_user: User = Depends(get_current_user)):
    """Manually escalate a lead."""
    if current_user.role not in CRM_ROLES + HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Cannot escalate')

    event = {
        'id': str(uuid.uuid4()),
        'type': 'escalation',
        'note': f'Escalated by {current_user.email}: {data.remark}',
        'userEmail': current_user.email,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    await db.leads.update_one({'id': lead_id}, {
        '$push': {'timeline': event, 'escalationHistory': event},
        '$set': {'lastUpdateAt': datetime.now(timezone.utc).isoformat()},
    })
    return {'success': True}


# --- DASHBOARD ENDPOINTS ---

@router.get('/dashboard/crm')
async def crm_dashboard(current_user: User = Depends(get_current_user)):
    """CRM dashboard summary cards."""
    require_crm(current_user)
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    pipeline = [
        {'$facet': {
            'byStatus': [{'$group': {'_id': '$status', 'count': {'$sum': 1}}}],
            'byPriority': [{'$group': {'_id': '$priority', 'count': {'$sum': 1}}}],
            'hotPending': [{'$match': {'priority': 'Hot', 'status': {'$nin': ['Closed Won', 'Closed Lost']}}}, {'$count': 'count'}],
            'highProbNotClosed': [{'$match': {'aiScore.closureProbability': {'$gte': 70}, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}}, {'$count': 'count'}],
            'overdueFollowups': [{'$match': {'nextFollowUpDate': {'$lt': today}, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}}, {'$count': 'count'}],
            'todayFollowups': [{'$match': {'nextFollowUpDate': today}}, {'$count': 'count'}],
            'todayClosures': [{'$match': {'status': 'Closed Won', 'lastUpdateAt': {'$regex': f'^{today}'}}}, {'$count': 'count'}],
            'escalated': [{'$match': {'aiScore.updateQuality': 'poor'}}, {'$count': 'count'}],
            'totalLeads': [{'$count': 'count'}],
        }}
    ]
    result = await db.leads.aggregate(pipeline).to_list(1)
    facets = result[0] if result else {}

    def _count(key):
        arr = facets.get(key, [])
        return arr[0]['count'] if arr else 0

    status_map = {s['_id']: s['count'] for s in facets.get('byStatus', [])}
    priority_map = {p['_id']: p['count'] for p in facets.get('byPriority', [])}

    return {
        'totalLeads': _count('totalLeads'),
        'hotPending': _count('hotPending'),
        'highProbNotClosed': _count('highProbNotClosed'),
        'overdueFollowups': _count('overdueFollowups'),
        'todayFollowups': _count('todayFollowups'),
        'todayClosures': _count('todayClosures'),
        'escalations': _count('escalated'),
        'byStatus': status_map,
        'byPriority': priority_map,
    }


@router.get('/dashboard/manager')
async def manager_lead_dashboard(current_user: User = Depends(get_current_user)):
    """Store manager lead dashboard."""
    if current_user.role not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail='Manager access required')

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    base_q = {'assignedManagerId': current_user.id, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}

    hot = await db.leads.count_documents({**base_q, 'priority': 'Hot'})
    today_followups = await db.leads.count_documents({**base_q, 'nextFollowUpDate': today})
    escalations = await db.leads.count_documents({**base_q, 'aiScore.updateQuality': 'poor'})
    total = await db.leads.count_documents({'assignedManagerId': current_user.id})

    # Today's action list: follow-ups + hot leads, sorted by AI priority
    action_leads = await db.leads.find(
        {'assignedManagerId': current_user.id, '$or': [
            {'nextFollowUpDate': today},
            {'priority': 'Hot', 'status': {'$nin': ['Closed Won', 'Closed Lost']}},
        ]},
        {'_id': 0, 'timeline': 0}
    ).sort('aiScore.priorityScore', -1).limit(20).to_list(20)

    return {
        'hotLeads': hot,
        'todayFollowups': today_followups,
        'escalations': escalations,
        'totalLeads': total,
        'actionList': action_leads,
    }


@router.get('/dashboard/head')
async def head_lead_dashboard(current_user: User = Depends(get_current_user)):
    """Retail head lead dashboard — store performance view."""
    if current_user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')

    assigned = current_user.assignedStores or []
    if not assigned:
        return {'stores': [], 'summary': {}}

    base_q = {'assignedStoreId': {'$in': assigned}}
    open_q = {**base_q, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    # Store performance aggregation
    pipeline = [
        {'$match': base_q},
        {'$group': {
            '_id': '$assignedStoreId',
            'total': {'$sum': 1},
            'closedWon': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'closedLost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
            'hot': {'$sum': {'$cond': [{'$and': [{'$eq': ['$priority', 'Hot']}, {'$not': {'$in': ['$status', ['Closed Won', 'Closed Lost']]}}]}, 1, 0]}},
            'escalated': {'$sum': {'$cond': [{'$eq': ['$aiScore.updateQuality', 'poor']}, 1, 0]}},
        }}
    ]
    store_agg = await db.leads.aggregate(pipeline).to_list(500)

    stores = await db.stores.find({'storeId': {'$in': assigned}}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    store_names = {s['storeId']: s.get('name', s['storeId']) for s in stores}

    store_data = []
    for sa in store_agg:
        sid = sa['_id']
        total = sa['total']
        won = sa['closedWon']
        store_data.append({
            'storeId': sid,
            'storeName': store_names.get(sid, sid),
            'totalLeads': total,
            'closedWon': won,
            'closedLost': sa['closedLost'],
            'conversionRate': round(won / total * 100, 1) if total else 0,
            'hotPending': sa['hot'],
            'escalations': sa['escalated'],
        })

    # Summary
    hot_total = await db.leads.count_documents({**open_q, 'priority': 'Hot'})
    overdue = await db.leads.count_documents({**open_q, 'nextFollowUpDate': {'$lt': today}})

    return {
        'stores': store_data,
        'summary': {
            'hotLeads': hot_total,
            'overdueFollowups': overdue,
            'totalStores': len(assigned),
        },
    }


# --- REPORTING ---

@router.get('/report/summary')
async def lead_report_summary(current_user: User = Depends(get_current_user)):
    """AI-powered lead reporting summary."""
    if current_user.role not in CRM_ROLES + HEAD_ROLES:
        raise HTTPException(status_code=403, detail='No report access')

    base_q = {}
    if current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        base_q['assignedStoreId'] = {'$in': assigned}

    total = await db.leads.count_documents(base_q)
    won = await db.leads.count_documents({**base_q, 'status': 'Closed Won'})
    lost = await db.leads.count_documents({**base_q, 'status': 'Closed Lost'})
    active = total - won - lost

    # Store-wise conversion
    pipeline = [
        {'$match': base_q},
        {'$group': {
            '_id': '$assignedStoreId',
            'total': {'$sum': 1},
            'won': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
        }}
    ]
    store_conv = await db.leads.aggregate(pipeline).to_list(500)

    stores = await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    sn = {s['storeId']: s.get('name', s['storeId']) for s in stores}

    store_report = []
    for sc in store_conv:
        sid = sc['_id']
        store_report.append({
            'storeId': sid,
            'storeName': sn.get(sid, sid),
            'totalLeads': sc['total'],
            'closedWon': sc['won'],
            'conversionRate': round(sc['won'] / sc['total'] * 100, 1) if sc['total'] else 0,
        })

    return {
        'totalLeads': total,
        'closedWon': won,
        'closedLost': lost,
        'active': active,
        'conversionRate': round(won / total * 100, 1) if total else 0,
        'storeReport': sorted(store_report, key=lambda x: x['conversionRate'], reverse=True),
    }
