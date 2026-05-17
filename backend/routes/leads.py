"""Lead Management & CRM Routes — full lifecycle CRUD with AI scoring."""
from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone, timedelta
from typing import Optional
from pydantic import BaseModel, field_validator
import uuid
import logging
import io

from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE
from services.lead_ai import score_lead, analyze_update
from services.notifications import send_push_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/leads", tags=["Lead Management"])

# Allowed roles
CRM_ROLES = ['crm', 'admin']
HEAD_ROLES = ['head', 'head_mobile', 'head_marketing', 'head_accounts']
MANAGER_ROLES = ['manager', 'manager_mobile', 'manager_accounts']
PROMOTER_ROLES = ['promoter']
ALL_LEAD_ROLES = CRM_ROLES + HEAD_ROLES + MANAGER_ROLES + PROMOTER_ROLES + ['power_user']


def require_lead_access(user: User) -> None:
    if user.role not in ALL_LEAD_ROLES:
        raise HTTPException(status_code=403, detail='No access to leads')


def require_crm(user: User) -> None:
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


class LeadForwardToPromoter(BaseModel):
    promoterId: str
    reason: str = ''


class LeadReturnToManager(BaseModel):
    notes: str = ''


# --- Helper Functions ---
async def _resolve_promoter_id(user: User) -> str:
    """Resolve the promoter collection ID for a promoter user.
    
    Leads store promoter['id'] from the promoters collection as assignedPromoterId,
    but current_user.id is from the users collection. This maps user.id -> promoter.id.
    """
    if user.role not in PROMOTER_ROLES:
        return user.id
    promoter_rec = await db.promoters.find_one({'userId': user.id}, {'_id': 0, 'id': 1})
    return promoter_rec['id'] if promoter_rec else user.id


async def _mgr_can_access(user: User, lead: dict) -> bool:
    """A manager can access a lead if it's assigned to them OR it's an orphan
    lead (no assignedManagerId) at their store."""
    if lead.get('assignedManagerId') == user.id:
        return True
    assigned_mgr = lead.get('assignedManagerId')
    if assigned_mgr not in (None, '', 'null'):
        return False
    fresh = await db.users.find_one({'id': user.id}, {'_id': 0, 'storeId': 1})
    mgr_store = (fresh or {}).get('storeId') or user.storeId
    return bool(mgr_store) and lead.get('assignedStoreId') == mgr_store


async def _auto_heal_stale_leads(user: User) -> int:
    """Auto-reassign stale or orphan leads at the manager's store to them.

    A lead is "stale" at `user`'s store when the currently assigned manager:
      • is missing / empty (orphan), OR
      • no longer exists in the users collection, OR
      • is no longer the manager with the same role at THIS store
        (e.g., got transferred, promoted to head, or simply inactive).

    Only same-role categories are reassigned — a retail manager never claims
    mobile or accounts leads.
    """
    if user.role not in MANAGER_ROLES:
        return 0

    fresh = await db.users.find_one({'id': user.id}, {'_id': 0, 'storeId': 1})
    store_id = (fresh or {}).get('storeId') or user.storeId
    if not store_id:
        return 0

    # Candidates: leads at this store NOT already assigned to me
    candidates = await db.leads.find(
        {'assignedStoreId': store_id, 'assignedManagerId': {'$ne': user.id}},
        {'_id': 0, 'id': 1, 'assignedManagerId': 1}
    ).to_list(5000)
    if not candidates:
        return 0

    # Lookup the old managers' current role + storeId in one query
    old_ids = list({c['assignedManagerId'] for c in candidates if c.get('assignedManagerId')})
    old_users: dict = {}
    if old_ids:
        async for u in db.users.find(
            {'id': {'$in': old_ids}}, {'_id': 0, 'id': 1, 'role': 1, 'storeId': 1}
        ):
            old_users[u['id']] = u

    to_reassign: list[str] = []
    for lead in candidates:
        old_mgr = lead.get('assignedManagerId')
        if not old_mgr:
            to_reassign.append(lead['id'])
            continue
        ou = old_users.get(old_mgr)
        if not ou:
            # Old manager user deleted → safe to claim
            to_reassign.append(lead['id'])
            continue
        # Old manager is no longer the SAME-role manager at THIS store → stale
        if ou.get('storeId') != store_id or ou.get('role') != user.role:
            to_reassign.append(lead['id'])

    if not to_reassign:
        return 0

    now = datetime.now(timezone.utc).isoformat()
    event = {
        'id': str(uuid.uuid4()),
        'type': 'auto_reassigned',
        'note': f'Auto-reassigned to {user.email} (store {store_id}, on login)',
        'userId': user.id,
        'userEmail': user.email,
        'createdAt': now,
    }
    await db.leads.update_many(
        {'id': {'$in': to_reassign}},
        {
            '$set': {
                'assignedManagerId': user.id,
                'assignedManagerEmail': user.email,
                'lastUpdateAt': now,
            },
            '$push': {'timeline': event},
        },
    )
    logger.info('auto-healed %d stale leads for manager %s at store %s',
                len(to_reassign), user.email, store_id)
    return len(to_reassign)


async def _enrich_lead(lead: dict) -> dict:
    """Add computed fields to a lead document for API response."""
    store = await db.stores.find_one({'storeId': lead.get('assignedStoreId')}, {'_id': 0, 'name': 1, 'retailHeadId': 1, 'retailHeadName': 1})
    lead['storeName'] = store.get('name', '') if store else ''
    lead['retailHeadName'] = store.get('retailHeadName', '') if store else ''

    try:
        created = datetime.fromisoformat(lead['createdAt'].replace('Z', '+00:00'))
        lead['daysSinceCreation'] = (datetime.now(timezone.utc) - created).days
    except Exception:
        lead['daysSinceCreation'] = 0

    lead['isEscalated'] = _check_escalation(lead)

    # Enrich promoter name if assigned
    if lead.get('assignedPromoterId'):
        prom = await db.promoters.find_one({'id': lead['assignedPromoterId']}, {'_id': 0, 'name': 1})
        lead['assignedPromoterName'] = prom['name'] if prom else lead.get('assignedPromoterName', '')

    return lead


def _check_escalation(lead: dict) -> bool:
    ai = lead.get('aiScore', {})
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
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not store:
        return {'managerId': None, 'managerEmail': None, 'retailHeadId': store_id}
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


def _add_timeline_event(lead: dict, event_type: str, note: str, user_email: str, extra: dict = None) -> None:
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


def _build_date_range_q(date_from: str = None, date_to: str = None) -> dict:
    """Build date filter on createdAt field for leads."""
    if not date_from and not date_to:
        return {}
    q = {}
    if date_from:
        q['$gte'] = date_from
    if date_to:
        q['$lte'] = date_to + 'T23:59:59'
    return {'createdAt': q} if q else {}


# --- LEAD CRUD ---

@router.post('/create')
async def create_lead(data: LeadCreate, current_user: User = Depends(get_current_user)):
    require_crm(current_user)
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
        'assignedPromoterId': None,
        'assignedPromoterName': None,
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

    _add_timeline_event(lead, 'created', f'Lead created by {current_user.email}', current_user.email)
    if assignment['managerId']:
        _add_timeline_event(lead, 'assigned', f'Auto-assigned to {assignment["managerEmail"]}', 'system')

    try:
        lead['aiScore'] = await score_lead(lead)
        _add_timeline_event(lead, 'ai_score', f'AI Score: {lead["aiScore"].get("temperature")} ({lead["aiScore"].get("closureProbability")}%)', 'AI')
    except Exception as e:
        logger.warning(f"AI scoring failed on create: {e}")

    await db.leads.insert_one(lead)
    lead.pop('_id', None)

    # Push notification to assigned manager
    if assignment['managerId']:
        try:
            await send_push_notification(
                user_id=assignment['managerId'],
                title='New Lead Assigned',
                body=f'{data.customerName} — {data.productInterested or "General inquiry"} ({data.priority})',
                url='/manager'
            )
        except Exception as e:
            logger.warning(f"Push notification to manager failed: {e}")

    # Telegram fan-out — store manager + store manager mobile + retail head
    # + retail head mobile. Silently skips users who haven't linked
    # Telegram. Wrapped in try/except so a Telegram outage never breaks
    # lead creation.
    try:
        from services.telegram_alerts import notify_lead_assigned
        result = await notify_lead_assigned(lead['id'], kind='new')
        if result.get('sent'):
            logger.info(
                "Telegram lead alert: lead=%s sent=%d/%d",
                lead['id'], result['sent'], result['targets'],
            )
    except Exception as e:
        logger.warning(f"Telegram lead notification failed: {e}")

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
    require_lead_access(current_user)

    query = {}

    # Role-based filtering
    if current_user.role in CRM_ROLES:
        pass
    elif current_user.role == 'power_user':
        from routes.power import get_visible_store_ids
        visible = await get_visible_store_ids(current_user)
        query['assignedStoreId'] = {'$in': visible} if visible else '__none__'
    elif current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        query['assignedStoreId'] = {'$in': assigned} if assigned else '__none__'
    elif current_user.role in MANAGER_ROLES:
        # Manager sees: leads assigned to them + orphan leads at their store
        fresh_mgr = await db.users.find_one({'id': current_user.id}, {'_id': 0, 'storeId': 1})
        mgr_store_id = (fresh_mgr or {}).get('storeId') or current_user.storeId
        mgr_ors: list = [{'assignedManagerId': current_user.id}]
        if mgr_store_id:
            mgr_ors.append({
                'assignedStoreId': mgr_store_id,
                '$or': [
                    {'assignedManagerId': {'$exists': False}},
                    {'assignedManagerId': {'$in': [None, '', 'null']}},
                ],
            })
        query['$or'] = mgr_ors
    elif current_user.role in PROMOTER_ROLES:
        query['assignedPromoterId'] = await _resolve_promoter_id(current_user)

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
    require_lead_access(current_user)

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    if current_user.role in MANAGER_ROLES and not await _mgr_can_access(current_user, lead):
        raise HTTPException(status_code=403, detail='Not your lead')
    if current_user.role in PROMOTER_ROLES and lead.get('assignedPromoterId') != await _resolve_promoter_id(current_user):
        raise HTTPException(status_code=403, detail='Not your lead')
    if current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        if lead.get('assignedStoreId') not in assigned:
            raise HTTPException(status_code=403, detail='Lead not in your stores')

    return await _enrich_lead(lead)


@router.post('/update/{lead_id}')
async def update_lead(lead_id: str, data: LeadUpdate, current_user: User = Depends(get_current_user)):
    require_lead_access(current_user)

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    # Access check: managers and promoters can only update their own leads (incl orphans at their store)
    if current_user.role in MANAGER_ROLES and not await _mgr_can_access(current_user, lead):
        raise HTTPException(status_code=403, detail='Not your lead')
    if current_user.role in PROMOTER_ROLES and lead.get('assignedPromoterId') != await _resolve_promoter_id(current_user):
        raise HTTPException(status_code=403, detail='Not your lead')

    if data.status in ('Closed Won', 'Closed Lost') and not data.notes:
        raise HTTPException(status_code=400, detail='Notes required to close a lead')

    ai_analysis = None
    if data.notes:
        try:
            ai_analysis = await analyze_update(lead, data.notes)
        except Exception as e:
            logger.warning(f"AI NLP failed: {e}")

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

    # Track who closed the lead (promoter vs manager)
    if data.status in ('Closed Won', 'Closed Lost'):
        update_doc['closedBy'] = current_user.email
        update_doc['closedByRole'] = current_user.role
        if current_user.role in PROMOTER_ROLES:
            update_doc['closedByPromoterId'] = current_user.id
        elif current_user.role in MANAGER_ROLES:
            update_doc['closedByManagerId'] = current_user.id

    if data.nextFollowUpDate:
        update_doc['nextFollowUpDate'] = data.nextFollowUpDate
    if ai_analysis:
        update_doc['lastUpdateQuality'] = ai_analysis.get('quality', 'average')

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



@router.post('/voice-note-upload/{lead_id}')
async def upload_voice_note(lead_id: str, request: Request, current_user: User = Depends(get_current_user)):
    """Upload audio blob, transcribe with Whisper, extract insights with GPT-4o."""
    import tempfile
    import os as _os
    from emergentintegrations.llm.openai import OpenAISpeechToText
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    from core.config import EMERGENT_LLM_KEY

    if current_user.role not in MANAGER_ROLES + PROMOTER_ROLES:
        raise HTTPException(status_code=403, detail='Only managers and promoters can add voice notes')

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0, 'id': 1, 'customerName': 1, 'status': 1, 'productInterested': 1})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')

    # Read raw audio from request body
    audio_bytes = await request.body()
    if not audio_bytes or len(audio_bytes) < 1000:
        raise HTTPException(status_code=400, detail='No audio data received')

    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail='Audio file too large (max 25MB)')

    # Step 1: Transcribe with Whisper
    transcript_text = ''
    try:
        stt = OpenAISpeechToText(api_key=EMERGENT_LLM_KEY)
        with tempfile.NamedTemporaryFile(suffix='.webm', delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        with open(tmp_path, 'rb') as audio_file:
            response = await stt.transcribe(
                file=audio_file,
                model='whisper-1',
                response_format='json',
                language='en',
                prompt=f'Call summary about customer {lead.get("customerName", "")} regarding {lead.get("productInterested", "product")}.',
            )
        transcript_text = response.text
        _os.unlink(tmp_path)
    except Exception as e:
        logger.error(f'Whisper transcription failed: {e}')
        raise HTTPException(status_code=500, detail=f'Transcription failed: {str(e)}')

    if not transcript_text.strip():
        raise HTTPException(status_code=400, detail='Could not transcribe audio — no speech detected')

    # Step 2: Extract insights with GPT-4o
    ai_insights = {}
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"voice-insight-{lead_id}",
            system_message="You are a retail CRM analyst for VALUE PLUS. Analyze call notes and return ONLY valid JSON."
        ).with_model("openai", "gpt-4o")
        insight_prompt = f"""Analyze this call summary note for a retail CRM lead.

Lead context:
- Customer: {lead.get('customerName', 'Unknown')}
- Product interested: {lead.get('productInterested', 'Unknown')}
- Current status: {lead.get('status', 'Unknown')}

Transcript of the call note:
"{transcript_text}"

Respond in JSON format only:
{{
  "summary": "2-3 sentence summary of the call",
  "sentiment": "positive" or "neutral" or "negative",
  "actionItems": ["list of action items mentioned"],
  "suggestedFollowUpDays": number of days until next follow-up (1-30),
  "suggestedStatus": "same" or a new status like "Contacted", "Interested", "Negotiation", "Closed Won", "Closed Lost",
  "keyInsight": "one key takeaway from the conversation"
}}"""

        ai_response = await chat.send_message(UserMessage(text=insight_prompt))
        import json as _json
        raw = ai_response.strip()
        if raw.startswith('```'):
            raw = raw.split('\n', 1)[1].rsplit('```', 1)[0]
        ai_insights = _json.loads(raw)
    except Exception as e:
        logger.warning(f'AI insight extraction failed: {e}')
        ai_insights = {'summary': transcript_text[:200], 'sentiment': 'neutral', 'keyInsight': 'AI analysis unavailable'}

    # Step 3: Save to lead timeline
    now_iso = datetime.now(timezone.utc).isoformat()
    timeline_event = {
        'id': str(uuid.uuid4()),
        'type': 'voice_note',
        'note': f'Voice note: {ai_insights.get("summary", transcript_text[:100])}',
        'transcript': transcript_text,
        'aiInsights': ai_insights,
        'userEmail': current_user.email,
        'userRole': current_user.role,
        'timestamp': now_iso,
        'audioDurationBytes': len(audio_bytes),
    }

    update_doc = {
        'lastUpdateAt': now_iso,
        'lastUpdateBy': current_user.email,
    }

    # Auto-update status if AI suggests
    suggested = ai_insights.get('suggestedStatus', 'same')
    if suggested and suggested != 'same' and suggested != lead.get('status'):
        update_doc['status'] = suggested
        timeline_event['note'] += f' | Status auto-updated to {suggested}'

    # Auto-set follow-up date if suggested
    follow_days = ai_insights.get('suggestedFollowUpDays')
    if follow_days and isinstance(follow_days, (int, float)) and 1 <= follow_days <= 30:
        follow_date = (datetime.now(timezone.utc) + timedelta(days=int(follow_days))).strftime('%Y-%m-%d')
        update_doc['nextFollowUpDate'] = follow_date

    await db.leads.update_one({'id': lead_id}, {
        '$set': update_doc,
        '$push': {'timeline': timeline_event},
    })

    return {
        'success': True,
        'transcript': transcript_text,
        'aiInsights': ai_insights,
        'statusUpdated': suggested if suggested != 'same' else None,
    }



@router.get('/voice-notes-dashboard')
async def voice_notes_dashboard(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    store_id: Optional[str] = None,
    retail_head_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Voice Notes Dashboard — sentiment trends, top action items, recent notes."""
    allowed = CRM_ROLES + HEAD_ROLES + MANAGER_ROLES + ['power_user']
    if current_user.role not in allowed:
        raise HTTPException(status_code=403, detail='No access to voice notes dashboard')

    # Build store scope
    scoped_stores = None
    if current_user.role in MANAGER_ROLES:
        scoped_stores = [current_user.storeId] if current_user.storeId else []
    elif current_user.role in HEAD_ROLES:
        scoped_stores = current_user.assignedStores or []
    elif current_user.role == 'power_user':
        from routes.power import get_visible_store_ids
        scoped_stores = await get_visible_store_ids(current_user)

    # Build base query for leads that have voice notes
    match_q: dict = {'timeline': {'$elemMatch': {'type': 'voice_note'}}}
    if scoped_stores is not None:
        match_q['assignedStoreId'] = {'$in': scoped_stores}
    if store_id and store_id != 'all':
        match_q['assignedStoreId'] = store_id
    if retail_head_id and retail_head_id != 'all':
        head_stores_cursor = await db.stores.find({'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}).to_list(500)
        rh_sids = [s['storeId'] for s in head_stores_cursor]
        if scoped_stores is not None:
            rh_sids = [s for s in rh_sids if s in scoped_stores]
        match_q['assignedStoreId'] = {'$in': rh_sids}

    # Unwind timeline and filter only voice_note entries
    pipeline = [
        {'$match': match_q},
        {'$project': {'_id': 0, 'id': 1, 'customerName': 1, 'assignedStoreId': 1, 'storeName': 1, 'status': 1, 'timeline': 1}},
        {'$unwind': '$timeline'},
        {'$match': {'timeline.type': 'voice_note'}},
    ]

    # Date filter on voice note timestamp
    if date_from or date_to:
        ts_filter = {}
        if date_from:
            ts_filter['$gte'] = date_from + 'T00:00:00'
        if date_to:
            ts_filter['$lte'] = date_to + 'T23:59:59'
        if ts_filter:
            pipeline.append({'$match': {'timeline.timestamp': ts_filter}})

    pipeline.append({'$sort': {'timeline.timestamp': -1}})

    all_notes = await db.leads.aggregate(pipeline).to_list(500)

    # Build response
    sentiment_counts = {'positive': 0, 'neutral': 0, 'negative': 0}
    daily_sentiment: dict = {}
    all_actions: list = []
    recent_notes: list = []

    for doc in all_notes:
        tl = doc.get('timeline', {})
        insights = tl.get('aiInsights', {})
        sentiment = insights.get('sentiment', 'neutral')
        sentiment_counts[sentiment] = sentiment_counts.get(sentiment, 0) + 1

        # Daily bucketing
        ts = tl.get('timestamp', '')[:10]
        if ts:
            if ts not in daily_sentiment:
                daily_sentiment[ts] = {'date': ts, 'positive': 0, 'neutral': 0, 'negative': 0}
            daily_sentiment[ts][sentiment] = daily_sentiment[ts].get(sentiment, 0) + 1

        # Collect action items
        for action in (insights.get('actionItems') or []):
            if action and action.strip():
                all_actions.append(action.strip())

        # Recent notes list
        recent_notes.append({
            'leadId': doc.get('id'),
            'customerName': doc.get('customerName', ''),
            'storeName': doc.get('storeName', ''),
            'storeId': doc.get('assignedStoreId', ''),
            'transcript': tl.get('transcript', ''),
            'summary': insights.get('summary', ''),
            'sentiment': sentiment,
            'keyInsight': insights.get('keyInsight', ''),
            'actionItems': insights.get('actionItems', []),
            'userEmail': tl.get('userEmail', ''),
            'timestamp': tl.get('timestamp', ''),
        })

    # Top action items (frequency count)
    action_freq: dict = {}
    for a in all_actions:
        key = a.lower()
        action_freq[key] = action_freq.get(key, 0) + 1
    top_actions = sorted(
        [{'action': a, 'count': c} for a, c in action_freq.items()],
        key=lambda x: x['count'], reverse=True,
    )[:15]

    # Sort daily sentiment by date
    trend_data = sorted(daily_sentiment.values(), key=lambda x: x['date'])

    return {
        'totalNotes': len(all_notes),
        'sentimentCounts': sentiment_counts,
        'sentimentTrend': trend_data,
        'topActions': top_actions,
        'recentNotes': recent_notes[:50],
    }



@router.post('/reassign/{lead_id}')
async def reassign_lead(lead_id: str, data: LeadReassign, current_user: User = Depends(get_current_user)):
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
            'assignedPromoterId': None,
            'assignedPromoterName': None,
            'retailHeadId': assignment['retailHeadId'],
            'lastUpdateAt': datetime.now(timezone.utc).isoformat(),
        },
        '$push': {'timeline': event},
    })

    # Telegram fan-out to the NEW store's team (managers + heads).
    try:
        from services.telegram_alerts import notify_lead_assigned
        await notify_lead_assigned(lead_id, kind='reassigned')
    except Exception as e:
        logger.warning(f"Telegram reassign notification failed: {e}")

    return {'success': True, 'newManager': assignment['managerEmail']}


# --- PROMOTER FORWARDING ---

@router.post('/forward-to-promoter/{lead_id}')
async def forward_to_promoter(lead_id: str, data: LeadForwardToPromoter, current_user: User = Depends(get_current_user)):
    """Store Manager forwards a lead to an active promoter at their store."""
    if current_user.role not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail='Only store managers can forward leads')

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')
    if not await _mgr_can_access(current_user, lead):
        raise HTTPException(status_code=403, detail='Not your lead')

    # Verify promoter exists and is active at this store
    promoter = await db.promoters.find_one(
        {'id': data.promoterId, 'storeId': lead.get('assignedStoreId'), 'status': {'$regex': '^active$', '$options': 'i'}},
        {'_id': 0, 'id': 1, 'name': 1, 'email': 1, 'userId': 1}
    )
    if not promoter:
        raise HTTPException(status_code=400, detail='Promoter not found or not active at this store')

    event = {
        'id': str(uuid.uuid4()),
        'type': 'forwarded_to_promoter',
        'note': f'Forwarded to promoter {promoter["name"]} by {current_user.email}. {data.reason}'.strip(),
        'userEmail': current_user.email,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'promoterId': promoter['id'],
        'promoterName': promoter['name'],
    }

    await db.leads.update_one({'id': lead_id}, {
        '$set': {
            'assignedPromoterId': promoter['id'],
            'assignedPromoterName': promoter['name'],
            'lastUpdateAt': datetime.now(timezone.utc).isoformat(),
        },
        '$push': {'timeline': event},
    })

    # Push notification to promoter
    promoter_user_id = promoter.get('userId')
    if promoter_user_id:
        try:
            await send_push_notification(
                user_id=promoter_user_id,
                title='New Lead Assigned to You',
                body=f'{lead.get("customerName")} — {lead.get("productInterested") or "General inquiry"} ({lead.get("priority", "")})',
                url='/promoter'
            )
        except Exception as e:
            logger.warning(f"Push notification to promoter failed: {e}")

    return {'success': True, 'promoterName': promoter['name']}


@router.post('/return-to-manager/{lead_id}')
async def return_to_manager(lead_id: str, data: LeadReturnToManager, current_user: User = Depends(get_current_user)):
    """Promoter returns a lead back to the store manager."""
    if current_user.role not in PROMOTER_ROLES:
        raise HTTPException(status_code=403, detail='Only promoters can return leads')

    lead = await db.leads.find_one({'id': lead_id}, {'_id': 0})
    if not lead:
        raise HTTPException(status_code=404, detail='Lead not found')
    if lead.get('assignedPromoterId') != await _resolve_promoter_id(current_user):
        raise HTTPException(status_code=403, detail='Not your lead')

    event = {
        'id': str(uuid.uuid4()),
        'type': 'returned_to_manager',
        'note': f'Returned to manager by {current_user.email}. {data.notes}'.strip(),
        'userEmail': current_user.email,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }

    await db.leads.update_one({'id': lead_id}, {
        '$set': {
            'assignedPromoterId': None,
            'assignedPromoterName': None,
            'lastUpdateAt': datetime.now(timezone.utc).isoformat(),
        },
        '$push': {'timeline': event},
    })
    return {'success': True}


@router.get('/store-promoters/{store_id}')
async def get_store_promoters(store_id: str, current_user: User = Depends(get_current_user)):
    """Get active promoters for a store (used by SM to pick a promoter)."""
    if current_user.role not in MANAGER_ROLES + CRM_ROLES:
        raise HTTPException(status_code=403, detail='Access denied')

    promoters = await db.promoters.find(
        {'storeId': store_id, 'status': {'$regex': '^active$', '$options': 'i'}},
        {'_id': 0, 'id': 1, 'name': 1, 'email': 1, 'brand': 1, 'category': 1}
    ).to_list(200)
    return {'promoters': promoters}


@router.post('/escalate/{lead_id}')
async def escalate_lead(lead_id: str, data: LeadRemark, current_user: User = Depends(get_current_user)):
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
async def crm_dashboard(
    retail_head_id: str = None,
    date_from: str = None,
    date_to: str = None,
    current_user: User = Depends(get_current_user),
):
    """CRM dashboard summary cards with optional retail-head and date filters."""
    require_crm(current_user)
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    base_match = {}
    if retail_head_id and retail_head_id != 'all':
        head_stores = await db.stores.find({'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}).to_list(500)
        base_match['assignedStoreId'] = {'$in': [s['storeId'] for s in head_stores]}
    date_q = _build_date_range_q(date_from, date_to)
    if date_q:
        base_match.update(date_q)

    pipeline = [
        {'$match': base_match} if base_match else {'$match': {}},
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
            'contacted': [{'$match': {'status': {'$ne': 'New'}}}, {'$count': 'count'}],
            'closedWon': [{'$match': {'status': 'Closed Won'}}, {'$count': 'count'}],
        }}
    ]
    result = await db.leads.aggregate(pipeline).to_list(1)
    facets = result[0] if result else {}

    def _count(key):
        arr = facets.get(key, [])
        return arr[0]['count'] if arr else 0

    status_map = {s['_id']: s['count'] for s in facets.get('byStatus', [])}
    priority_map = {p['_id']: p['count'] for p in facets.get('byPriority', [])}

    total = _count('totalLeads')
    contacted = _count('contacted')
    won = _count('closedWon')

    return {
        'totalLeads': total,
        'contacted': contacted,
        'contactedRate': round(contacted / total * 100, 1) if total else 0,
        'closedWon': won,
        'conversionRate': round(won / total * 100, 1) if total else 0,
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
    if current_user.role not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail='Manager access required')

    # Auto-heal stale / orphan leads at the manager's store → assign them here.
    # Idempotent: no-op when everything is already up to date.
    auto_healed = await _auto_heal_stale_leads(current_user)

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    # Fetch fresh storeId from DB (JWT storeId can be stale after reassignments)
    fresh = await db.users.find_one({'id': current_user.id}, {'_id': 0, 'storeId': 1})
    store_id = (fresh or {}).get('storeId') or current_user.storeId

    # Match leads assigned to this manager OR orphan leads at their store
    # ("orphan" = no assignedManagerId set). This keeps manager counts in sync
    # with the retail head view, which counts every lead at the store.
    ORPHAN_MGR = {'$in': [None, '', 'null']}
    mine_or_orphan = [{'assignedManagerId': current_user.id}]
    if store_id:
        mine_or_orphan.append({
            'assignedStoreId': store_id,
            '$or': [
                {'assignedManagerId': {'$exists': False}},
                {'assignedManagerId': ORPHAN_MGR},
            ],
        })

    base_match = {'$or': mine_or_orphan}
    base_q = {**base_match, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}

    hot = await db.leads.count_documents({**base_q, 'priority': 'Hot'})
    today_followups = await db.leads.count_documents({**base_q, 'nextFollowUpDate': today})
    escalations = await db.leads.count_documents({**base_q, 'aiScore.updateQuality': 'poor'})
    total = await db.leads.count_documents(base_match)
    contacted = await db.leads.count_documents({**base_match, 'status': {'$ne': 'New'}})

    # Today Actions: New hot leads + any non-closed leads with follow-up today
    action_leads = await db.leads.find(
        {'$and': [base_match, {'$or': [
            {'nextFollowUpDate': today, 'status': {'$nin': ['Closed Won', 'Closed Lost']}},
            {'priority': 'Hot', 'status': 'New'},
        ]}]},
        {'_id': 0, 'timeline': 0}
    ).sort('aiScore.priorityScore', -1).limit(20).to_list(20)

    # Contacted: Leads moved past "New" but not yet closed
    contacted_leads = await db.leads.find(
        {'$and': [base_match, {'status': {'$nin': ['New', 'Closed Won', 'Closed Lost']}}]},
        {'_id': 0, 'timeline': 0}
    ).sort('lastUpdateAt', -1).limit(50).to_list(50)

    # Count leads at the store that are still assigned to OTHER managers (stale) —
    # useful for admins to spot data-quality issues, exposed as a diagnostic field.
    stale_count = 0
    if store_id:
        stale_count = await db.leads.count_documents({
            'assignedStoreId': store_id,
            'assignedManagerId': {'$nin': [None, '', 'null', current_user.id]},
        })

    return {
        'hotLeads': hot,
        'todayFollowups': today_followups,
        'escalations': escalations,
        'totalLeads': total,
        'contactedLeads': contacted,
        'staleAssignedCount': stale_count,  # diagnostic
        'autoHealedCount': auto_healed,  # how many leads were auto-reassigned this load
        'actionList': action_leads,
        'contactedList': contacted_leads,
    }


@router.get('/dashboard/head')
async def head_lead_dashboard(
    store_id: str = None,
    promoter_id: str = None,
    date_from: str = None,
    date_to: str = None,
    current_user: User = Depends(get_current_user),
):
    """Retail head lead dashboard with store/promoter/date filters."""
    if current_user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')

    assigned = current_user.assignedStores or []
    if not assigned:
        return {'stores': [], 'summary': {}}

    base_q = {'assignedStoreId': {'$in': assigned}}
    if store_id and store_id != 'all':
        base_q['assignedStoreId'] = store_id
    if promoter_id and promoter_id != 'all':
        base_q['assignedPromoterId'] = promoter_id
    date_q = _build_date_range_q(date_from, date_to)
    if date_q:
        base_q.update(date_q)

    open_q = {**base_q, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    pipeline = [
        {'$match': base_q},
        {'$group': {
            '_id': '$assignedStoreId',
            'total': {'$sum': 1},
            'closedWon': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'closedLost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
            'hot': {'$sum': {'$cond': [{'$and': [{'$eq': ['$priority', 'Hot']}, {'$not': {'$in': ['$status', ['Closed Won', 'Closed Lost']]}}]}, 1, 0]}},
            'escalated': {'$sum': {'$cond': [{'$eq': ['$aiScore.updateQuality', 'poor']}, 1, 0]}},
            'contacted': {'$sum': {'$cond': [{'$ne': ['$status', 'New']}, 1, 0]}},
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
        ctd = sa.get('contacted', 0)
        store_data.append({
            'storeId': sid,
            'storeName': store_names.get(sid, sid),
            'totalLeads': total,
            'contacted': ctd,
            'contactedRate': round(ctd / total * 100, 1) if total else 0,
            'closedWon': won,
            'closedLost': sa['closedLost'],
            'conversionRate': round(won / total * 100, 1) if total else 0,
            'hotPending': sa['hot'],
            'escalations': sa['escalated'],
        })

    hot_total = await db.leads.count_documents({**open_q, 'priority': 'Hot'})
    overdue = await db.leads.count_documents({**open_q, 'nextFollowUpDate': {'$lt': today}})
    total_all = await db.leads.count_documents(base_q)
    contacted_all = await db.leads.count_documents({**base_q, 'status': {'$ne': 'New'}})
    won_all = await db.leads.count_documents({**base_q, 'status': 'Closed Won'})

    # Promoter-wise breakdown for this head's stores
    promoter_pipeline = [
        {'$match': {**base_q, 'assignedPromoterId': {'$ne': None}}},
        {'$group': {
            '_id': '$assignedPromoterId',
            'promoterName': {'$first': '$assignedPromoterName'},
            'total': {'$sum': 1},
            'closedWon': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'closedLost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
        }}
    ]
    promoter_agg = await db.leads.aggregate(promoter_pipeline).to_list(200)
    promoter_data = []
    for pa in promoter_agg:
        pt = pa['total']
        pw = pa['closedWon']
        promoter_data.append({
            'promoterId': pa['_id'],
            'promoterName': pa['promoterName'] or 'Unknown',
            'totalLeads': pt,
            'closedWon': pw,
            'closedLost': pa['closedLost'],
            'conversionRate': round(pw / pt * 100, 1) if pt else 0,
        })

    return {
        'stores': store_data,
        'promoterBreakdown': sorted(promoter_data, key=lambda x: x['closedWon'], reverse=True),
        'summary': {
            'hotLeads': hot_total,
            'overdueFollowups': overdue,
            'totalStores': len(assigned),
            'totalLeads': total_all,
            'contacted': contacted_all,
            'contactedRate': round(contacted_all / total_all * 100, 1) if total_all else 0,
            'closedWon': won_all,
            'conversionRate': round(won_all / total_all * 100, 1) if total_all else 0,
        },
    }


@router.get('/dashboard/power')
async def power_lead_dashboard(
    retail_head_id: str = None,
    store_id: str = None,
    promoter_id: str = None,
    date_from: str = None,
    date_to: str = None,
    current_user: User = Depends(get_current_user),
):
    """Power user lead dashboard — aggregated across assigned retail heads' stores."""
    if current_user.role != 'power_user':
        raise HTTPException(status_code=403, detail='Power user access required')

    from routes.power import get_visible_store_ids
    visible = await get_visible_store_ids(current_user)
    if not visible:
        return {'stores': [], 'promoterBreakdown': [], 'summary': {}, 'headBreakdown': []}

    base_q = {'assignedStoreId': {'$in': visible}}

    # Narrow by retail head
    if retail_head_id and retail_head_id != 'all':
        head_stores = await db.stores.find({'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}).to_list(500)
        head_sids = [s['storeId'] for s in head_stores if s['storeId'] in visible]
        base_q['assignedStoreId'] = {'$in': head_sids} if head_sids else '__none__'
    if store_id and store_id != 'all':
        base_q['assignedStoreId'] = store_id
    if promoter_id and promoter_id != 'all':
        base_q['assignedPromoterId'] = promoter_id
    date_q = _build_date_range_q(date_from, date_to)
    if date_q:
        base_q.update(date_q)

    open_q = {**base_q, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    # Store-level aggregation
    pipeline = [
        {'$match': base_q},
        {'$group': {
            '_id': '$assignedStoreId',
            'total': {'$sum': 1},
            'closedWon': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'closedLost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
            'hot': {'$sum': {'$cond': [{'$and': [{'$eq': ['$priority', 'Hot']}, {'$not': {'$in': ['$status', ['Closed Won', 'Closed Lost']]}}]}, 1, 0]}},
            'escalated': {'$sum': {'$cond': [{'$eq': ['$aiScore.updateQuality', 'poor']}, 1, 0]}},
            'contacted': {'$sum': {'$cond': [{'$ne': ['$status', 'New']}, 1, 0]}},
        }}
    ]
    store_agg = await db.leads.aggregate(pipeline).to_list(500)

    all_stores = await db.stores.find({'storeId': {'$in': visible}}, {'_id': 0, 'storeId': 1, 'name': 1, 'retailHeadId': 1}).to_list(500)
    store_map = {s['storeId']: s for s in all_stores}

    # Retail head names
    head_ids = list(set(s.get('retailHeadId') for s in all_stores if s.get('retailHeadId')))
    heads = await db.users.find({'id': {'$in': head_ids}}, {'_id': 0, 'id': 1, 'email': 1}).to_list(len(head_ids) or 1)
    head_email_map = {h['id']: h.get('email', '') for h in heads}

    store_data = []
    for sa in store_agg:
        sid = sa['_id']
        si = store_map.get(sid, {})
        total = sa['total']
        won = sa['closedWon']
        ctd = sa.get('contacted', 0)
        store_data.append({
            'storeId': sid,
            'storeName': si.get('name', sid),
            'retailHeadId': si.get('retailHeadId', ''),
            'retailHeadEmail': head_email_map.get(si.get('retailHeadId', ''), ''),
            'totalLeads': total,
            'contacted': ctd,
            'contactedRate': round(ctd / total * 100, 1) if total else 0,
            'closedWon': won,
            'closedLost': sa['closedLost'],
            'conversionRate': round(won / total * 100, 1) if total else 0,
            'hotPending': sa['hot'],
            'escalations': sa['escalated'],
        })

    # Head-level aggregation
    head_agg = {}
    for sd in store_data:
        hid = sd['retailHeadId']
        if hid not in head_agg:
            head_agg[hid] = {'retailHeadId': hid, 'retailHeadEmail': sd['retailHeadEmail'], 'totalLeads': 0, 'contacted': 0, 'closedWon': 0, 'closedLost': 0, 'hotPending': 0, 'storeCount': 0}
        head_agg[hid]['totalLeads'] += sd['totalLeads']
        head_agg[hid]['contacted'] += sd['contacted']
        head_agg[hid]['closedWon'] += sd['closedWon']
        head_agg[hid]['closedLost'] += sd['closedLost']
        head_agg[hid]['hotPending'] += sd['hotPending']
        head_agg[hid]['storeCount'] += 1
    for ha in head_agg.values():
        ha['contactedRate'] = round(ha['contacted'] / ha['totalLeads'] * 100, 1) if ha['totalLeads'] else 0
        ha['conversionRate'] = round(ha['closedWon'] / ha['totalLeads'] * 100, 1) if ha['totalLeads'] else 0

    hot_total = await db.leads.count_documents({**open_q, 'priority': 'Hot'})
    overdue = await db.leads.count_documents({**open_q, 'nextFollowUpDate': {'$lt': today}})
    total_all = await db.leads.count_documents(base_q)
    contacted_all = await db.leads.count_documents({**base_q, 'status': {'$ne': 'New'}})
    won_all = await db.leads.count_documents({**base_q, 'status': 'Closed Won'})

    # Promoter-wise breakdown
    promoter_pipeline = [
        {'$match': {**base_q, 'assignedPromoterId': {'$ne': None}}},
        {'$group': {
            '_id': '$assignedPromoterId',
            'promoterName': {'$first': '$assignedPromoterName'},
            'total': {'$sum': 1},
            'closedWon': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'closedLost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
        }}
    ]
    promoter_agg = await db.leads.aggregate(promoter_pipeline).to_list(200)
    promoter_data = []
    for pa in promoter_agg:
        pt = pa['total']
        pw = pa['closedWon']
        promoter_data.append({
            'promoterId': pa['_id'],
            'promoterName': pa['promoterName'] or 'Unknown',
            'totalLeads': pt,
            'closedWon': pw,
            'closedLost': pa['closedLost'],
            'conversionRate': round(pw / pt * 100, 1) if pt else 0,
        })

    return {
        'stores': store_data,
        'headBreakdown': sorted(head_agg.values(), key=lambda x: x['totalLeads'], reverse=True),
        'promoterBreakdown': sorted(promoter_data, key=lambda x: x['closedWon'], reverse=True),
        'summary': {
            'hotLeads': hot_total,
            'overdueFollowups': overdue,
            'totalStores': len(visible),
            'totalLeads': total_all,
            'contacted': contacted_all,
            'contactedRate': round(contacted_all / total_all * 100, 1) if total_all else 0,
            'closedWon': won_all,
            'conversionRate': round(won_all / total_all * 100, 1) if total_all else 0,
        },
    }



@router.get('/dashboard/promoter')
async def promoter_lead_dashboard(current_user: User = Depends(get_current_user)):
    """Promoter's own lead dashboard."""
    if current_user.role not in PROMOTER_ROLES:
        raise HTTPException(status_code=403, detail='Promoter access required')

    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    promoter_id = await _resolve_promoter_id(current_user)
    base_q = {'assignedPromoterId': promoter_id}
    open_q = {**base_q, 'status': {'$nin': ['Closed Won', 'Closed Lost']}}

    total = await db.leads.count_documents(base_q)
    active = await db.leads.count_documents(open_q)
    won = await db.leads.count_documents({**base_q, 'status': 'Closed Won'})
    contacted = await db.leads.count_documents({**base_q, 'status': {'$ne': 'New'}})
    today_followups = await db.leads.count_documents({**open_q, 'nextFollowUpDate': today})

    # Today actions: New leads + leads with follow-up today
    action_leads = await db.leads.find(
        {**base_q, '$or': [
            {'nextFollowUpDate': today, 'status': {'$nin': ['Closed Won', 'Closed Lost']}},
            {'status': 'New'},
        ]},
        {'_id': 0, 'timeline': 0}
    ).sort('lastUpdateAt', -1).limit(20).to_list(20)

    # Contacted: Leads moved past "New" but not yet closed
    contacted_leads = await db.leads.find(
        {**base_q, 'status': {'$nin': ['New', 'Closed Won', 'Closed Lost']}},
        {'_id': 0, 'timeline': 0}
    ).sort('lastUpdateAt', -1).limit(50).to_list(50)

    return {
        'totalLeads': total,
        'activeLeads': active,
        'closedWon': won,
        'contactedLeads': contacted,
        'todayFollowups': today_followups,
        'actionList': action_leads,
        'contactedList': contacted_leads,
    }


# --- REPORTING ---

@router.get('/report/summary')
async def lead_report_summary(
    retail_head_id: str = None,
    store_id: str = None,
    promoter_id: str = None,
    date_from: str = None,
    date_to: str = None,
    current_user: User = Depends(get_current_user),
):
    """Lead reporting summary with filters."""
    if current_user.role not in CRM_ROLES + HEAD_ROLES + ['power_user']:
        raise HTTPException(status_code=403, detail='No report access')

    base_q = {}
    if current_user.role == 'power_user':
        from routes.power import get_visible_store_ids
        visible = await get_visible_store_ids(current_user)
        base_q['assignedStoreId'] = {'$in': visible}
    elif current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        base_q['assignedStoreId'] = {'$in': assigned}

    # Apply filters — narrow within the already-scoped base
    if retail_head_id and retail_head_id != 'all':
        head_stores = await db.stores.find({'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}).to_list(500)
        scoped_sids = [s['storeId'] for s in head_stores]
        # Intersect with existing scope
        if '$in' in (base_q.get('assignedStoreId') or {}):
            scoped_sids = [sid for sid in scoped_sids if sid in base_q['assignedStoreId']['$in']]
        base_q['assignedStoreId'] = {'$in': scoped_sids}
    if store_id and store_id != 'all':
        base_q['assignedStoreId'] = store_id
    if promoter_id and promoter_id != 'all':
        base_q['assignedPromoterId'] = promoter_id
    date_q = _build_date_range_q(date_from, date_to)
    if date_q:
        base_q.update(date_q)

    total = await db.leads.count_documents(base_q)
    won = await db.leads.count_documents({**base_q, 'status': 'Closed Won'})
    lost = await db.leads.count_documents({**base_q, 'status': 'Closed Lost'})
    contacted = await db.leads.count_documents({**base_q, 'status': {'$ne': 'New'}})
    active = total - won - lost

    # Store-wise conversion
    store_pipeline = [
        {'$match': base_q},
        {'$group': {
            '_id': '$assignedStoreId',
            'total': {'$sum': 1},
            'won': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'contacted': {'$sum': {'$cond': [{'$ne': ['$status', 'New']}, 1, 0]}},
        }}
    ]
    store_conv = await db.leads.aggregate(store_pipeline).to_list(500)

    stores = await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    sn = {s['storeId']: s.get('name', s['storeId']) for s in stores}

    store_report = []
    for sc in store_conv:
        sid = sc['_id']
        st = sc['total']
        sw = sc['won']
        sctd = sc.get('contacted', 0)
        store_report.append({
            'storeId': sid,
            'storeName': sn.get(sid, sid),
            'totalLeads': st,
            'contacted': sctd,
            'contactedRate': round(sctd / st * 100, 1) if st else 0,
            'closedWon': sw,
            'conversionRate': round(sw / st * 100, 1) if st else 0,
        })

    # Promoter-wise closures
    promoter_pipeline = [
        {'$match': {**base_q, 'assignedPromoterId': {'$ne': None}}},
        {'$group': {
            '_id': '$assignedPromoterId',
            'promoterName': {'$first': '$assignedPromoterName'},
            'storeId': {'$first': '$assignedStoreId'},
            'total': {'$sum': 1},
            'won': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
            'lost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
            'contacted': {'$sum': {'$cond': [{'$ne': ['$status', 'New']}, 1, 0]}},
        }}
    ]
    promoter_conv = await db.leads.aggregate(promoter_pipeline).to_list(500)

    promoter_report = []
    for pc in promoter_conv:
        pt = pc['total']
        pw = pc['won']
        pctd = pc.get('contacted', 0)
        promoter_report.append({
            'promoterId': pc['_id'],
            'promoterName': pc['promoterName'] or 'Unknown',
            'storeName': sn.get(pc['storeId'], pc['storeId']),
            'totalLeads': pt,
            'contacted': pctd,
            'contactedRate': round(pctd / pt * 100, 1) if pt else 0,
            'closedWon': pw,
            'closedLost': pc['lost'],
            'conversionRate': round(pw / pt * 100, 1) if pt else 0,
        })

    return {
        'totalLeads': total,
        'contacted': contacted,
        'contactedRate': round(contacted / total * 100, 1) if total else 0,
        'closedWon': won,
        'closedLost': lost,
        'active': active,
        'conversionRate': round(won / total * 100, 1) if total else 0,
        'storeReport': sorted(store_report, key=lambda x: x['conversionRate'], reverse=True),
        'promoterReport': sorted(promoter_report, key=lambda x: x['closedWon'], reverse=True),
    }



async def _build_role_query(current_user: User) -> dict:
    """Build the role-based query filter for leads."""
    query: dict = {}
    if current_user.role in CRM_ROLES:
        pass
    elif current_user.role == 'power_user':
        from routes.power import get_visible_store_ids
        visible = await get_visible_store_ids(current_user)
        query['assignedStoreId'] = {'$in': visible} if visible else '__none__'
    elif current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        query['assignedStoreId'] = {'$in': assigned} if assigned else '__none__'
    elif current_user.role in MANAGER_ROLES:
        # Manager sees: leads assigned to them + orphan leads at their store
        fresh_mgr = await db.users.find_one({'id': current_user.id}, {'_id': 0, 'storeId': 1})
        mgr_store_id = (fresh_mgr or {}).get('storeId') or current_user.storeId
        mgr_ors: list = [{'assignedManagerId': current_user.id}]
        if mgr_store_id:
            mgr_ors.append({
                'assignedStoreId': mgr_store_id,
                '$or': [
                    {'assignedManagerId': {'$exists': False}},
                    {'assignedManagerId': {'$in': [None, '', 'null']}},
                ],
            })
        query['$or'] = mgr_ors
    elif current_user.role in PROMOTER_ROLES:
        query['assignedPromoterId'] = await _resolve_promoter_id(current_user)
    return query


@router.get('/export-excel')
async def export_leads_excel(
    status: str = None, priority: str = None, store_id: str = None,
    current_user: User = Depends(get_current_user),
):
    """Export all leads to Excel (role-scoped)."""
    require_lead_access(current_user)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    query = await _build_role_query(current_user)
    if status and status != 'all':
        query['status'] = status
    if priority and priority != 'all':
        query['priority'] = priority
    if store_id and store_id != 'all':
        query['assignedStoreId'] = store_id

    leads = await db.leads.find(query, {'_id': 0, 'timeline': 0}).sort('lastUpdateAt', -1).to_list(5000)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Leads'

    headers = ['Customer Name', 'Mobile', 'Product Interested', 'Status', 'Priority',
               'Store', 'Assigned Manager', 'Assigned Promoter', 'Source',
               'Next Follow-Up', 'AI Score', 'Contacted', 'Notes', 'Created', 'Last Update']
    header_fill = PatternFill(start_color='1E3A5F', end_color='1E3A5F', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True, size=11)
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font

    status_colors = {
        'Closed Won': ('ECFDF5', '10B981'), 'Closed Lost': ('FEF2F2', 'EF4444'),
        'New': ('EFF6FF', '3B82F6'), 'Contacted': ('F5F3FF', '8B5CF6'),
    }
    priority_colors = {'Hot': ('FEF2F2', 'EF4444'), 'Warm': ('FFFBEB', 'F59E0B'), 'Cold': ('EFF6FF', '3B82F6')}

    for idx, lead in enumerate(leads, 2):
        ws.cell(row=idx, column=1, value=lead.get('customerName', ''))
        ws.cell(row=idx, column=2, value=lead.get('mobileNumber', ''))
        ws.cell(row=idx, column=3, value=lead.get('productInterested', ''))
        ws.cell(row=idx, column=4, value=lead.get('status', ''))
        ws.cell(row=idx, column=5, value=lead.get('priority', ''))
        ws.cell(row=idx, column=6, value=lead.get('assignedStoreName', lead.get('assignedStoreId', '')))
        ws.cell(row=idx, column=7, value=lead.get('assignedManagerName', ''))
        ws.cell(row=idx, column=8, value=lead.get('assignedPromoterName', ''))
        ws.cell(row=idx, column=9, value=lead.get('source', ''))
        ws.cell(row=idx, column=10, value=lead.get('nextFollowUpDate', ''))
        ai = lead.get('aiScore', {})
        ws.cell(row=idx, column=11, value=ai.get('priorityScore', ''))
        ws.cell(row=idx, column=12, value='Yes' if lead.get('status') != 'New' else 'No')
        ws.cell(row=idx, column=13, value=lead.get('notes', ''))
        ws.cell(row=idx, column=14, value=lead.get('createdAt', ''))
        ws.cell(row=idx, column=15, value=lead.get('lastUpdateAt', ''))

        st = lead.get('status', '')
        if st in status_colors:
            bg, fg = status_colors[st]
            ws.cell(row=idx, column=4).fill = PatternFill(start_color=bg, end_color=bg, fill_type='solid')
            ws.cell(row=idx, column=4).font = Font(color=fg, bold=True)
        pr = lead.get('priority', '')
        if pr in priority_colors:
            bg, fg = priority_colors[pr]
            ws.cell(row=idx, column=5).fill = PatternFill(start_color=bg, end_color=bg, fill_type='solid')
            ws.cell(row=idx, column=5).font = Font(color=fg, bold=True)

    widths = [20, 14, 22, 14, 10, 20, 20, 20, 12, 14, 10, 10, 30, 20, 20]
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f'Leads_Export_{datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")}.xlsx'
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename={fname}'})


@router.get('/export-report-excel')
async def export_lead_report_excel(
    retail_head_id: str = None, store_id: str = None, promoter_id: str = None,
    date_from: str = None, date_to: str = None,
    current_user: User = Depends(get_current_user),
):
    """Export lead report (summary + store + promoter tables) as Excel."""
    if current_user.role not in CRM_ROLES + HEAD_ROLES + ['power_user']:
        raise HTTPException(status_code=403, detail='Report access required')
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    base_q = await _build_role_query(current_user)
    if retail_head_id and retail_head_id != 'all':
        head_stores = await db.stores.find({'retailHeadId': retail_head_id}, {'_id': 0, 'storeId': 1}).to_list(200)
        base_q['assignedStoreId'] = {'$in': [s['storeId'] for s in head_stores]}
    if store_id and store_id != 'all':
        base_q['assignedStoreId'] = store_id
    if promoter_id and promoter_id != 'all':
        base_q['assignedPromoterId'] = promoter_id
    if date_from:
        base_q.setdefault('createdAt', {})['$gte'] = date_from
    if date_to:
        base_q.setdefault('createdAt', {})['$lte'] = date_to + 'T23:59:59'

    total = await db.leads.count_documents(base_q)
    won = await db.leads.count_documents({**base_q, 'status': 'Closed Won'})
    lost = await db.leads.count_documents({**base_q, 'status': 'Closed Lost'})
    contacted = await db.leads.count_documents({**base_q, 'status': {'$ne': 'New'}})

    # Store aggregation
    store_agg = await db.leads.aggregate([
        {'$match': base_q},
        {'$group': {'_id': '$assignedStoreId', 'total': {'$sum': 1},
                    'won': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
                    'contacted': {'$sum': {'$cond': [{'$ne': ['$status', 'New']}, 1, 0]}}}}
    ]).to_list(500)
    stores = await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    sn = {s['storeId']: s.get('name', s['storeId']) for s in stores}

    # Promoter aggregation
    promo_agg = await db.leads.aggregate([
        {'$match': {**base_q, 'assignedPromoterId': {'$ne': None}}},
        {'$group': {'_id': '$assignedPromoterId', 'name': {'$first': '$assignedPromoterName'},
                    'storeId': {'$first': '$assignedStoreId'}, 'total': {'$sum': 1},
                    'won': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Won']}, 1, 0]}},
                    'lost': {'$sum': {'$cond': [{'$eq': ['$status', 'Closed Lost']}, 1, 0]}},
                    'contacted': {'$sum': {'$cond': [{'$ne': ['$status', 'New']}, 1, 0]}}}}
    ]).to_list(500)

    wb = Workbook()
    hdr_fill = PatternFill(start_color='1E3A5F', end_color='1E3A5F', fill_type='solid')
    hdr_font = Font(color='FFFFFF', bold=True)

    # --- Summary Sheet ---
    ws1 = wb.active
    ws1.title = 'Summary'
    for c, h in enumerate(['Metric', 'Value'], 1):
        cell = ws1.cell(row=1, column=c, value=h)
        cell.fill = hdr_fill
        cell.font = hdr_font
    rows = [('Total Leads', total), ('Contacted', contacted),
            ('Contacted %', f'{round(contacted / total * 100, 1) if total else 0}%'),
            ('Closed Won', won), ('Closed Lost', lost), ('Active', total - won - lost),
            ('Won %', f'{round(won / total * 100, 1) if total else 0}%')]
    for i, (m, v) in enumerate(rows, 2):
        ws1.cell(row=i, column=1, value=m)
        ws1.cell(row=i, column=2, value=v)
    ws1.column_dimensions['A'].width = 20
    ws1.column_dimensions['B'].width = 15

    # --- Store Sheet ---
    ws2 = wb.create_sheet('By Store')
    store_hdrs = ['Store', 'Total', 'Contacted', 'Contacted %', 'Won', 'Won %']
    for c, h in enumerate(store_hdrs, 1):
        cell = ws2.cell(row=1, column=c, value=h)
        cell.fill = hdr_fill
        cell.font = hdr_font
    for i, sa in enumerate(sorted(store_agg, key=lambda x: x['won'], reverse=True), 2):
        sid = sa['_id']
        t, w, ct = sa['total'], sa['won'], sa.get('contacted', 0)
        ws2.cell(row=i, column=1, value=sn.get(sid, sid))
        ws2.cell(row=i, column=2, value=t)
        ws2.cell(row=i, column=3, value=ct)
        ws2.cell(row=i, column=4, value=f'{round(ct / t * 100, 1) if t else 0}%')
        ws2.cell(row=i, column=5, value=w)
        ws2.cell(row=i, column=6, value=f'{round(w / t * 100, 1) if t else 0}%')
    for c, w in zip('ABCDEF', [25, 10, 12, 12, 10, 10]):
        ws2.column_dimensions[c].width = w

    # --- Promoter Sheet ---
    ws3 = wb.create_sheet('By Promoter')
    promo_hdrs = ['Promoter', 'Store', 'Total', 'Contacted', 'Contacted %', 'Won', 'Lost', 'Won %']
    for c, h in enumerate(promo_hdrs, 1):
        cell = ws3.cell(row=1, column=c, value=h)
        cell.fill = hdr_fill
        cell.font = hdr_font
    for i, pa in enumerate(sorted(promo_agg, key=lambda x: x['won'], reverse=True), 2):
        t, w, ct = pa['total'], pa['won'], pa.get('contacted', 0)
        ws3.cell(row=i, column=1, value=pa.get('name') or 'Unknown')
        ws3.cell(row=i, column=2, value=sn.get(pa.get('storeId', ''), pa.get('storeId', '')))
        ws3.cell(row=i, column=3, value=t)
        ws3.cell(row=i, column=4, value=ct)
        ws3.cell(row=i, column=5, value=f'{round(ct / t * 100, 1) if t else 0}%')
        ws3.cell(row=i, column=6, value=w)
        ws3.cell(row=i, column=7, value=pa.get('lost', 0))
        ws3.cell(row=i, column=8, value=f'{round(w / t * 100, 1) if t else 0}%')
    for c, w in zip('ABCDEFGH', [20, 20, 10, 12, 12, 10, 10, 10]):
        ws3.column_dimensions[c].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f'Lead_Report_{datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")}.xlsx'
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename={fname}'})


@router.get('/filter-options')
async def lead_filter_options(current_user: User = Depends(get_current_user)):
    """Return dropdown options for lead report filters."""
    if current_user.role not in CRM_ROLES + HEAD_ROLES + ['power_user']:
        raise HTTPException(status_code=403, detail='No access')

    result = {}

    # Retail heads (for CRM / power_user)
    if current_user.role in CRM_ROLES:
        heads = await db.users.find(
            {'role': {'$in': ['head', 'head_mobile', 'head_marketing', 'head_accounts']}},
            {'_id': 0, 'id': 1, 'email': 1, 'role': 1}
        ).to_list(200)
        result['retailHeads'] = heads
    elif current_user.role == 'power_user':
        # Only show heads assigned to this power user
        head_ids = current_user.assignedRetailHeads or []
        heads = await db.users.find(
            {'id': {'$in': head_ids}},
            {'_id': 0, 'id': 1, 'email': 1, 'role': 1}
        ).to_list(200)
        result['retailHeads'] = heads

    # Stores
    if current_user.role in CRM_ROLES:
        stores = await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    elif current_user.role == 'power_user':
        from routes.power import get_visible_store_ids
        visible = await get_visible_store_ids(current_user)
        stores = await db.stores.find({'storeId': {'$in': visible}}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    elif current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        stores = await db.stores.find({'storeId': {'$in': assigned}}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(500)
    else:
        stores = []
    result['stores'] = stores

    # Promoters with leads assigned
    promo_q = {}
    if current_user.role in HEAD_ROLES:
        assigned = current_user.assignedStores or []
        promo_q['storeId'] = {'$in': assigned}
    elif current_user.role == 'power_user':
        from routes.power import get_visible_store_ids as _pv
        pv = await _pv(current_user)
        promo_q['storeId'] = {'$in': pv}
    promoters = await db.promoters.find(
        {**promo_q, 'status': {'$regex': '^active$', '$options': 'i'}},
        {'_id': 0, 'id': 1, 'name': 1, 'brand': 1, 'storeId': 1}
    ).to_list(500)
    result['promoters'] = promoters

    return result
