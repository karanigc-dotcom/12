"""Bot rule engine routes — keyword rules, NL rules, simulator, template
variable catalogue. Gated to admin + vp_insta roles.

All routes are namespaced under `/api/bot` so they cannot collide with the
existing /api/admin, /api/head, /api/incharge, /api/power dashboards."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core.database import db
from core.security import User, get_current_user, require_bot_access
from services.bot_rule_engine import (
    TEMPLATE_VARIABLES,
    generate_reply,
    parse_nl_to_rule,
)

router = APIRouter(prefix='/bot', tags=['bot'])


# ─── Pydantic schemas ─────────────────────────────────────────────────────

class RuleInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    keywords: List[str]
    responseTemplate: str = Field(..., min_length=1)
    priority: int = 0
    active: bool = True


class NLRuleInput(BaseModel):
    description: str = Field(..., min_length=3, max_length=2000)


class SimulateInput(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversationId: Optional[str] = None
    customerName: Optional[str] = ''


# ─── Template-variable catalogue ─────────────────────────────────────────

@router.get('/template-variables')
async def list_template_variables(current_user: User = Depends(get_current_user)):
    """Return the catalogue of `{var}` placeholders available in rule
    responses — drives the Rule Builder's autocomplete."""
    require_bot_access(current_user)
    return {'variables': TEMPLATE_VARIABLES}


# ─── Keyword rules CRUD ──────────────────────────────────────────────────

def _serialize_rule(doc: dict) -> dict:
    """MongoDB → JSON-safe camelCase response shape."""
    return {
        'id': doc.get('id'),
        'name': doc.get('name'),
        'keywords': doc.get('keywords') or [],
        'responseTemplate': doc.get('responseTemplate', ''),
        'priority': int(doc.get('priority', 0)),
        'active': bool(doc.get('active', True)),
        'createdAt': doc.get('createdAt'),
        'updatedAt': doc.get('updatedAt'),
        'createdByEmail': doc.get('createdByEmail'),
    }


@router.get('/rules')
async def list_rules(current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    docs = await db.ig_rules.find({}, {'_id': 0}).sort('priority', -1).to_list(500)
    return [_serialize_rule(d) for d in docs]


@router.post('/rules')
async def create_rule(payload: RuleInput, current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        'id': str(uuid.uuid4()),
        'name': payload.name.strip(),
        'keywords': [k.lower().strip() for k in payload.keywords if k.strip()],
        'responseTemplate': payload.responseTemplate,
        'priority': payload.priority,
        'active': payload.active,
        'createdAt': now,
        'updatedAt': now,
        'createdByEmail': current_user.email,
    }
    await db.ig_rules.insert_one(doc)
    doc.pop('_id', None)
    return _serialize_rule(doc)


@router.put('/rules/{rule_id}')
async def update_rule(rule_id: str, payload: RuleInput, current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    update = {
        'name': payload.name.strip(),
        'keywords': [k.lower().strip() for k in payload.keywords if k.strip()],
        'responseTemplate': payload.responseTemplate,
        'priority': payload.priority,
        'active': payload.active,
        'updatedAt': datetime.now(timezone.utc).isoformat(),
    }
    result = await db.ig_rules.update_one({'id': rule_id}, {'$set': update})
    if result.matched_count == 0:
        raise HTTPException(404, 'Rule not found')
    doc = await db.ig_rules.find_one({'id': rule_id}, {'_id': 0})
    return _serialize_rule(doc)


@router.delete('/rules/{rule_id}')
async def delete_rule(rule_id: str, current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    result = await db.ig_rules.delete_one({'id': rule_id})
    if result.deleted_count == 0:
        raise HTTPException(404, 'Rule not found')
    return {'deleted': True, 'id': rule_id}


# ─── Natural-language rule builder ───────────────────────────────────────

def _serialize_nl_rule(doc: dict) -> dict:
    return {
        'id': doc.get('id'),
        'description': doc.get('description', ''),
        'parsedName': doc.get('parsedName', 'Custom Rule'),
        'parsedKeywords': doc.get('parsedKeywords') or [],
        'parsedResponse': doc.get('parsedResponse', ''),
        'active': bool(doc.get('active', True)),
        'createdAt': doc.get('createdAt'),
        'createdByEmail': doc.get('createdByEmail'),
    }


@router.get('/nl-rules')
async def list_nl_rules(current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    docs = await db.ig_nl_rules.find({}, {'_id': 0}).sort('createdAt', -1).to_list(200)
    return [_serialize_nl_rule(d) for d in docs]


@router.post('/nl-rules')
async def create_nl_rule(payload: NLRuleInput, current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    parsed = await parse_nl_to_rule(payload.description)
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        'id': str(uuid.uuid4()),
        'description': payload.description,
        'parsedName': parsed.get('name', 'Custom Rule'),
        'parsedKeywords': parsed.get('keywords') or [],
        'parsedResponse': parsed.get('responseTemplate', ''),
        'active': True,
        'createdAt': now,
        'createdByEmail': current_user.email,
    }
    await db.ig_nl_rules.insert_one(doc)
    doc.pop('_id', None)
    return _serialize_nl_rule(doc)


@router.delete('/nl-rules/{rule_id}')
async def delete_nl_rule(rule_id: str, current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    result = await db.ig_nl_rules.delete_one({'id': rule_id})
    if result.deleted_count == 0:
        raise HTTPException(404, 'NL rule not found')
    return {'deleted': True, 'id': rule_id}


# ─── Simulator ────────────────────────────────────────────────────────────

@router.post('/simulate')
async def simulate_message(
    payload: SimulateInput,
    current_user: User = Depends(get_current_user),
):
    """Run the full reply pipeline against a hypothetical inbound message.
    Persists a `simulation` conversation thread so the user can have a
    multi-turn AI conversation in the simulator UI."""
    require_bot_access(current_user)
    start = time.time()
    now = datetime.now(timezone.utc).isoformat()

    # Get / create conversation thread
    conv_id = payload.conversationId
    history: list[dict] = []
    if conv_id:
        conv = await db.ig_conversations.find_one(
            {'id': conv_id, 'kind': 'simulation'}, {'_id': 0},
        )
        if conv:
            history = (conv.get('messages') or [])[-6:]
    if not conv_id:
        conv_id = str(uuid.uuid4())
        await db.ig_conversations.insert_one({
            'id': conv_id,
            'kind': 'simulation',
            'createdByEmail': current_user.email,
            'messages': [],
            'createdAt': now,
            'updatedAt': now,
        })

    reply = await generate_reply(
        payload.message, conversation_history=history,
        customer_name=payload.customerName or '',
    )
    elapsed_ms = int((time.time() - start) * 1000)

    await db.ig_conversations.update_one(
        {'id': conv_id},
        {
            '$push': {'messages': {'$each': [
                {'role': 'user', 'text': payload.message, 'ts': now},
                {'role': 'bot', 'text': reply['response'], 'source': reply['source'], 'ts': now},
            ]}},
            '$set': {'updatedAt': now},
        },
    )

    return {
        'message': payload.message,
        'response': reply['response'],
        'messages': reply.get('messages'),  # populated only for concierge handoff (3-bubble)
        'source': reply['source'],
        'ruleName': reply['ruleName'],
        'ruleId': reply['ruleId'],
        'conversationId': conv_id,
        'responseTimeMs': elapsed_ms,
    }
