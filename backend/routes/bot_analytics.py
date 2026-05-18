"""Bot Conversations + Analytics + Dashboard read-only endpoints.

All gated to {admin, vp_insta} via `require_bot_access`. Conversations and
analytics power the new UI pages added in Phase 4 — they aggregate over
`ig_conversations`, `ig_messages`, and `ig_activity` collections that
were established in Phases 1–3.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from core.database import db
from core.security import User, get_current_user, require_bot_access

router = APIRouter(prefix='/bot', tags=['bot-analytics'])

# Same heuristics the bot itself uses to detect a "closing handoff" — a
# reply containing both a verified Google Maps URL and a WhatsApp link.
_MAPS_URL_RE = re.compile(
    r'(maps\.app\.goo\.gl|goo\.gl/maps|maps\.google\.com|google\.com/maps)',
    re.IGNORECASE,
)
_WHATSAPP_URL_RE = re.compile(r'wa\.me/\d', re.IGNORECASE)


def _is_closing_text(text: str) -> bool:
    if not text:
        return False
    return bool(_MAPS_URL_RE.search(text) and _WHATSAPP_URL_RE.search(text))


def _extract_maps_url(text: str) -> str:
    """Pull the verbatim Maps URL out of a closing reply so we can attribute
    each handoff to a specific store via `store.mapsLink`."""
    if not text:
        return ''
    m = re.search(r'(https?://[^\s)\]\>"\']+)', text)
    while m:
        url = m.group(1).rstrip('.,;:!?)')
        if _MAPS_URL_RE.search(url):
            return url
        m = re.search(r'(https?://[^\s)\]\>"\']+)', text, m.end())
    return ''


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

    # ─── Conversion-to-store-contact proxy ────────────────────────────────
    # Definition: a conversation "converted" once the bot delivered the
    # closing handoff (Maps + WhatsApp + Call) AND the customer did NOT
    # reply again afterwards (presumed they tapped one of the contact
    # paths instead). "Engaged" = customer kept chatting after the
    # handoff (still in funnel). Per-store rollup matches the closing
    # reply's Maps URL against `store.mapsLink`.
    stores_list = await db.stores.find(
        {'mapsLink': {'$nin': [None, '']}},
        {'_id': 0, 'storeId': 1, 'name': 1, 'mapsLink': 1},
    ).to_list(1000)
    maps_to_store = {(s.get('mapsLink') or '').strip(): s for s in stores_list if s.get('mapsLink')}

    convs = await db.ig_conversations.find(
        {'kind': 'live', 'updatedAt': {'$gte': cutoff}},
        {'_id': 0, 'messages': 1, 'senderId': 1},
    ).to_list(2000)

    handoffs = converted = engaged = 0
    per_store: dict = {}  # storeId -> {storeName, handoffs, converted, engaged}
    unknown_store_handoffs = 0
    for c in convs:
        msgs = c.get('messages') or []
        # Find the FIRST closing reply in this conversation
        closing_idx = None
        closing_text = ''
        for i, m in enumerate(msgs):
            if (m.get('role') == 'bot') and _is_closing_text(m.get('text') or ''):
                closing_idx = i
                closing_text = m['text']
                break
        if closing_idx is None:
            continue
        handoffs += 1
        # Did the customer follow up after the closing reply?
        had_followup = any(
            (m.get('role') == 'user') and (m.get('text') or '').strip()
            for m in msgs[closing_idx + 1:]
        )
        if had_followup:
            engaged += 1
        else:
            converted += 1
        # Attribute to a store via the Maps URL
        maps_url = _extract_maps_url(closing_text)
        store = maps_to_store.get(maps_url)
        if not store:
            unknown_store_handoffs += 1
            continue
        sid = store.get('storeId') or 'unknown'
        bucket = per_store.setdefault(sid, {
            'storeId': sid,
            'storeName': store.get('name', ''),
            'handoffs': 0,
            'converted': 0,
            'engaged': 0,
        })
        bucket['handoffs'] += 1
        if had_followup:
            bucket['engaged'] += 1
        else:
            bucket['converted'] += 1

    by_store = []
    for s in per_store.values():
        h = s['handoffs']
        s['conversionRate'] = round((s['converted'] / h) * 100, 1) if h else 0.0
        by_store.append(s)
    by_store.sort(key=lambda x: (-x['handoffs'], x['storeName']))

    conversion = {
        'handoffs': handoffs,
        'converted': converted,
        'engaged': engaged,
        'conversionRate': round((converted / handoffs) * 100, 1) if handoffs else 0.0,
        'byStore': by_store,
        'unknownStoreHandoffs': unknown_store_handoffs,
    }

    # ─── SLA: customer-message → bot-reply gap ────────────────────────────
    # Proxy metric: for each entry in `ig_thread_replies.replies` we have
    # the bot reply timestamp (`ts`) but not the customer message
    # timestamp. So we compute the GAP between consecutive bot replies
    # within the same thread as a coarse "how fast did the bot respond
    # after the customer's reply" measure. For the FIRST reply in a
    # thread, we use the IG inbox's `lastTs` if newer than `ts` — best
    # effort. This is "response time vs the live conversation pace",
    # which is what the operator actually cares about.
    #
    # Buckets:
    #   • on_target   < 5 min
    #   • acceptable  5-30 min
    #   • breach      > 30 min (red flag — the customer waited too long)
    sla_target_min = 30
    sla_acceptable_min = 5
    on_target = acceptable = breached = total_replies = 0
    breach_examples: list[dict] = []
    threads_with_breach: set[str] = set()
    cutoff_dt = datetime.fromisoformat(cutoff.replace('Z', '+00:00')) if cutoff.endswith('Z') else datetime.fromisoformat(cutoff)
    if cutoff_dt.tzinfo is None:
        cutoff_dt = cutoff_dt.replace(tzinfo=timezone.utc)
    async for tdoc in db.ig_thread_replies.find({}, {'_id': 0, 'threadId': 1, 'username': 1, 'replies': 1}):
        replies = sorted(tdoc.get('replies') or [], key=lambda r: r.get('ts') or '')
        prev_ts = None
        for r in replies:
            ts_iso = r.get('ts') or ''
            try:
                reply_dt = datetime.fromisoformat(ts_iso)
                if reply_dt.tzinfo is None:
                    # Stored as IST naive; assume IST then convert
                    from zoneinfo import ZoneInfo
                    reply_dt = reply_dt.replace(tzinfo=ZoneInfo('Asia/Kolkata'))
            except ValueError:
                continue
            if reply_dt.astimezone(timezone.utc) < cutoff_dt:
                prev_ts = reply_dt
                continue
            if prev_ts is None:
                # First reply in this thread we've scored — count it as
                # on_target since we have no prior reply to gauge gap.
                on_target += 1
                total_replies += 1
                prev_ts = reply_dt
                continue
            gap_min = (reply_dt - prev_ts).total_seconds() / 60
            total_replies += 1
            if gap_min < sla_acceptable_min:
                on_target += 1
            elif gap_min <= sla_target_min:
                acceptable += 1
            else:
                breached += 1
                threads_with_breach.add(tdoc.get('threadId') or '')
                if len(breach_examples) < 10:
                    breach_examples.append({
                        'username': tdoc.get('username'),
                        'threadId': tdoc.get('threadId'),
                        'gapMinutes': round(gap_min, 1),
                        'customerMessage': (r.get('incoming') or '')[:120],
                        'botReply': (r.get('reply') or '')[:120],
                        'at': ts_iso,
                    })
            prev_ts = reply_dt
    sla_compliance = round(((on_target + acceptable) / total_replies) * 100, 1) if total_replies else 100.0
    sla = {
        'targetMinutes': sla_target_min,
        'acceptableMinutes': sla_acceptable_min,
        'totalReplies': total_replies,
        'onTarget': on_target,
        'acceptable': acceptable,
        'breached': breached,
        'breachedThreads': len(threads_with_breach),
        'compliancePct': sla_compliance,
        'breachExamples': breach_examples,
    }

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
        'conversion': conversion,
        'sla': sla,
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
