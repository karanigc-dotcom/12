"""Bot Conversations + Analytics + Dashboard read-only endpoints.

All gated to {admin, vp_insta} via `require_bot_access`. Conversations and
analytics power the new UI pages added in Phase 4 — they aggregate over
`ig_conversations`, `ig_messages`, and `ig_activity` collections that
were established in Phases 1–3.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from core.database import db
from core.security import User, get_current_user, require_bot_access

router = APIRouter(prefix='/bot', tags=['bot-analytics'])


# ─── Conversations ────────────────────────────────────────────────────────

@router.get('/conversations')
async def list_conversations(
    kind: str = Query('all', pattern='^(all|live|simulation)$'),
    search: str = '',
    limit: int = 50,
    current_user: User = Depends(get_current_user),
):
    """List recent conversations, filterable by kind (live IG vs simulator)
    and by free-text search on senderId / createdByEmail / message text.
    Returns thread metadata + the last message snippet; the full message
    history is fetched separately via /conversations/{id}."""
    require_bot_access(current_user)
    q: dict = {}
    if kind != 'all':
        q['kind'] = kind
    if search:
        q['$or'] = [
            {'senderId': {'$regex': search, '$options': 'i'}},
            {'createdByEmail': {'$regex': search, '$options': 'i'}},
            {'messages.text': {'$regex': search, '$options': 'i'}},
        ]
    docs = await db.ig_conversations.find(q, {'_id': 0}).sort('updatedAt', -1).limit(min(limit, 200)).to_list(200)
    # Compact preview for the list view
    out = []
    for d in docs:
        msgs = d.get('messages') or []
        last = msgs[-1] if msgs else {}
        out.append({
            'id': d.get('id'),
            'kind': d.get('kind'),
            'senderId': d.get('senderId'),
            'createdByEmail': d.get('createdByEmail'),
            'createdAt': d.get('createdAt'),
            'updatedAt': d.get('updatedAt'),
            'messageCount': len(msgs),
            'lastRole': last.get('role'),
            'lastSource': last.get('source'),
            'lastText': (last.get('text') or '')[:140],
            'lastTs': last.get('ts'),
        })
    return out


@router.get('/conversations/{conv_id}')
async def get_conversation(conv_id: str, current_user: User = Depends(get_current_user)):
    require_bot_access(current_user)
    doc = await db.ig_conversations.find_one({'id': conv_id}, {'_id': 0})
    if not doc:
        raise HTTPException(404, 'Conversation not found')
    return doc


@router.post('/conversations/{conv_id}/send-now')
async def send_now(conv_id: str, current_user: User = Depends(get_current_user)):
    """Admin override — send the bot's AI reply for this conversation right
    away, bypassing the priority delay / hourly cap / active hours guards.

    Works regardless of whether the live bot is running:
      • If running, reuses its Playwright sender (fast).
      • If stopped, spins up an ephemeral Playwright session just for this
        send and tears it down after (~5-15s cold start).
    Only valid on live IG threads (not the in-app simulator)."""
    require_bot_access(current_user)
    from services.instagram_bot import manual_send_to_thread

    conv = await db.ig_conversations.find_one({'id': conv_id}, {'_id': 0})
    if not conv:
        raise HTTPException(404, 'Conversation not found')
    if conv.get('kind') != 'live':
        raise HTTPException(400, 'Manual send is only available for live Instagram conversations')

    thread_id = conv.get('threadId')
    username = conv.get('senderId') or 'unknown'
    if not thread_id:
        raise HTTPException(400, "This conversation doesn't have a threadId — can't send")

    messages = conv.get('messages') or []
    last_incoming = ''
    for m in reversed(messages):
        if m.get('role') == 'user' and m.get('text'):
            last_incoming = m['text']
            break
    if not last_incoming:
        raise HTTPException(400, 'No customer message found in this conversation to reply to')

    result = await manual_send_to_thread(thread_id, username, last_incoming, messages[-6:])
    if not result.get('sent') and result.get('error'):
        raise HTTPException(409, result['error'])
    return result


# ─── Analytics ────────────────────────────────────────────────────────────

def _cutoff_iso(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


@router.get('/analytics')
async def analytics(
    days: int = Query(7, ge=1, le=90),
    current_user: User = Depends(get_current_user),
):
    """Roll-up of live bot activity over the last N days. Numbers are
    computed dynamically from ig_messages / ig_activity — no daily
    pre-aggregation, fine up to ~10k messages."""
    require_bot_access(current_user)
    cutoff = _cutoff_iso(days)

    # Total reply counts by source
    by_source = await db.ig_messages.aggregate([
        {'$match': {'createdAt': {'$gte': cutoff}}},
        {'$group': {'_id': '$source', 'count': {'$sum': 1}}},
    ]).to_list(10)
    source_totals = {b['_id'] or 'unknown': b['count'] for b in by_source}

    # Top rules
    top_rules = await db.ig_messages.aggregate([
        {'$match': {'createdAt': {'$gte': cutoff}, 'source': 'rule', 'ruleName': {'$ne': None}}},
        {'$group': {'_id': '$ruleName', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}},
        {'$limit': 10},
    ]).to_list(10)

    # Errors from the activity feed
    error_count = await db.ig_activity.count_documents({'ts': {'$gte': cutoff}, 'kind': 'error'})

    # Distinct senders contacted
    senders = await db.ig_messages.distinct('senderId', {'createdAt': {'$gte': cutoff}})

    # Daily breakdown (replied + errors per day, IST date)
    daily = await db.ig_messages.aggregate([
        {'$match': {'createdAt': {'$gte': cutoff}}},
        {'$addFields': {
            'day': {'$substr': ['$createdAt', 0, 10]},
        }},
        {'$group': {'_id': '$day', 'replied': {'$sum': 1}}},
        {'$sort': {'_id': 1}},
    ]).to_list(120)

    # Average response time (ms)
    avg_resp = await db.ig_messages.aggregate([
        {'$match': {'createdAt': {'$gte': cutoff}, 'responseTimeMs': {'$gt': 0}}},
        {'$group': {'_id': None, 'avg': {'$avg': '$responseTimeMs'}}},
    ]).to_list(1)

    return {
        'windowDays': days,
        'totalReplied': sum(source_totals.values()),
        'sourceBreakdown': {
            'rule': source_totals.get('rule', 0),
            'ai': source_totals.get('ai', 0),
        },
        'topRules': [{'ruleName': r['_id'], 'count': r['count']} for r in top_rules],
        'errorCount': error_count,
        'uniqueSenders': len(senders),
        'avgResponseMs': int(avg_resp[0]['avg']) if avg_resp else 0,
        'daily': [{'date': d['_id'], 'replied': d['replied']} for d in daily],
    }


# ─── Dashboard (single-call KPI bundle for the landing card) ─────────────

@router.get('/dashboard')
async def dashboard(current_user: User = Depends(get_current_user)):
    """One-shot KPI endpoint for the Bot Dashboard landing page —
    minimises round trips for vp_insta users who only have this view."""
    require_bot_access(current_user)
    today_iso = _cutoff_iso(1)

    # Session + bot runtime state (best-effort; admin-only data is hidden)
    session_exists = await db.ig_config.count_documents({'_id': 'session'}) > 0
    state = await db.ig_config.find_one({'_id': 'bot_state'}, {'_id': 0}) or {}

    # Today's reply counts
    today_replied = await db.ig_messages.count_documents({'createdAt': {'$gte': today_iso}})
    today_rule = await db.ig_messages.count_documents({'createdAt': {'$gte': today_iso}, 'source': 'rule'})

    # Active rules count
    active_rules = await db.ig_rules.count_documents({'active': True})
    total_rules = await db.ig_rules.count_documents({})

    # Last 5 successful replies (live)
    recent = await db.ig_messages.find({}, {'_id': 0}).sort('createdAt', -1).limit(5).to_list(5)

    return {
        'sessionExists': session_exists,
        'botStatus': state.get('status', 'stopped'),
        'todayReplied': today_replied,
        'todayRule': today_rule,
        'todayAi': today_replied - today_rule,
        'activeRules': active_rules,
        'totalRules': total_rules,
        'recentReplies': [
            {
                'senderId': r.get('senderId'),
                'inbound': (r.get('inboundText') or '')[:120],
                'reply': (r.get('replyText') or '')[:120],
                'source': r.get('source'),
                'ruleName': r.get('ruleName'),
                'createdAt': r.get('createdAt'),
            }
            for r in recent
        ],
    }
