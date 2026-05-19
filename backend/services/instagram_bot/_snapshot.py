"""Inbox diagnostic + bulk-reply tools.

Powers:
  • `GET /api/bot/automation/inbox-snapshot`  — live diagnostic snapshot
  • `POST /api/bot/automation/reply-all-awaiting` — bulk reply trigger
  • `POST /api/bot/automation/backfill` — one-time historical mirror to UI collections
"""
from __future__ import annotations

import asyncio
import logging
import random
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from core.database import db

from . import _state
from ._helpers import (
    _INFLIGHT_STALE_SECONDS,
    _find_unreplied_customer_message_sync,
    _reply_is_closing,
    IST,
)
from ._messages import _log_activity
from ._reader import InboxReader

logger = logging.getLogger('instagram_bot')


async def get_inbox_snapshot() -> dict:
    """Return a live diagnostic snapshot of the IG inbox — every thread,
    classified into 'needs_reply' / 'already_replied' / 'no_customer_msg'.
    Powers the "Awaiting Reply" tab in Bot · Conversations so admins can
    see exactly what the bot sees, regardless of whether catch-up has run.

    PERFORMANCE: ig_thread_replies was being read 3 times per thread
    (find_unreplied_customer_message + is_thread_closed + lastBotReply/
    inFlight). With 100 threads that's 300+ sequential DB round trips,
    which exceeded the 90s frontend timeout on production network
    latency. Now we BULK-FETCH all matching `ig_thread_replies` docs in
    a single query keyed by threadId and look them up from the
    in-memory dict.
    """
    from ._session import load_session  # lazy: avoid bootstrap cost when unused

    session = await load_session()
    if not session:
        return {'error': 'No Instagram session — import cookies first.', 'threads': []}
    # Borrow live bot's reader if available, else build an ephemeral one
    use_existing = bool(_state._bot and _state._bot.running and _state._bot.reader)
    if use_existing:
        reader = _state._bot.reader
    else:
        reader = InboxReader()
        ok = await reader.load()
        if not ok:
            return {'error': 'Could not load IG session cookies', 'threads': []}
    try:
        primary = await reader.get_inbox_paginated(total=100)
    except Exception as e:
        logger.error('inbox-snapshot primary fetch failed: %s', e)
        return {'error': f'Primary inbox fetch failed: {str(e)[:160]}', 'threads': []}
    try:
        pending = await reader.get_pending_inbox(limit=50) or []
    except Exception as e:
        logger.error('inbox-snapshot pending fetch failed: %s', e)
        pending = []
    # `get_inbox_paginated` may return a sentinel string on auth/rate errors
    if primary == 'session_expired':
        return {'error': 'IG session expired — re-import cookies.', 'threads': []}
    if primary == 'rate_limited':
        return {'error': 'IG rate-limited — try again in 10 minutes.', 'threads': []}
    if primary is None:
        return {'error': 'IG inbox unreachable — check network/session.', 'threads': []}

    all_threads = list(primary or [])
    existing = {t.get('thread_id') for t in all_threads}
    for p in pending:
        if p.get('thread_id') and p['thread_id'] not in existing:
            p['_source'] = 'pending'
            all_threads.append(p)
    # Sort newest-first
    try:
        all_threads.sort(key=lambda t: int(t.get('last_activity_at') or 0), reverse=True)
    except Exception:
        pass

    # ── Bulk-fetch ig_thread_replies for ALL thread IDs in one query ──
    thread_ids = [t.get('thread_id') for t in all_threads if t.get('thread_id')]
    tr_docs_by_tid: dict[str, dict] = {}
    if thread_ids:
        try:
            cur = db.ig_thread_replies.find(
                {'threadId': {'$in': thread_ids}},
                {'_id': 0, 'threadId': 1, 'replies': 1, 'inFlight': 1, 'inFlightOwner': 1, 'inFlightSince': 1},
            )
            async for doc in cur:
                tr_docs_by_tid[doc.get('threadId') or ''] = doc
        except Exception as e:
            logger.error('inbox-snapshot bulk thread_replies fetch failed: %s', e)
            # Continue with empty dict — every thread will be treated as
            # never-replied (status='needs_reply'), which is the safe default.

    out = []
    needs_reply_count = already_replied_count = no_msg_count = 0
    now_utc = datetime.now(timezone.utc)
    for t in all_threads:
        tid = t.get('thread_id') or ''
        users = t.get('users') or []
        username = users[0].get('username') if users else 'unknown'
        last_act_us = int(t.get('last_activity_at') or 0)
        last_act_iso = ''
        if last_act_us > 0:
            try:
                last_act_iso = datetime.fromtimestamp(last_act_us / 1_000_000, tz=IST).isoformat()
            except Exception:
                pass

        # Resolve thread reply doc from the bulk-fetched dict
        tr_doc = tr_docs_by_tid.get(tid) or {}
        all_replies = tr_doc.get('replies') or []
        last_reply = all_replies[-1] if all_replies else None

        # ── Inline find_unreplied_customer_message (avoids per-thread DB hit) ──
        customer_msg = _find_unreplied_customer_message_sync(t, reader.user_id, last_reply)

        # ── Inline is_thread_closed (avoids per-thread DB hit) ──
        thread_closed = any(_reply_is_closing(r.get('reply') or '') for r in all_replies)

        if not customer_msg:
            status = 'already_replied'
            already_replied_count += 1
            last_text = ''
            customer_at = ''
        else:
            status = 'closed_handoff_sent' if thread_closed else 'needs_reply'
            if not thread_closed:
                needs_reply_count += 1
            last_text = (customer_msg.get('text') or '')[:200]
            ts_us = int(customer_msg.get('timestamp') or 0)
            try:
                customer_at = datetime.fromtimestamp(ts_us / 1_000_000, tz=IST).isoformat() if ts_us else ''
            except Exception:
                customer_at = ''

        # Last bot reply + inFlight badge state from the same in-memory doc
        last_bot_reply = ''
        last_bot_ts = ''
        in_flight = False
        in_flight_owner = ''
        in_flight_since = ''
        if last_reply:
            last_bot_reply = (last_reply.get('reply') or '')[:200]
            last_bot_ts = last_reply.get('ts') or ''
        if tr_doc.get('inFlight'):
            since_iso = tr_doc.get('inFlightSince') or ''
            try:
                since_dt = datetime.fromisoformat(since_iso.replace('Z', '+00:00'))
                age = (now_utc - since_dt).total_seconds()
                if age < _INFLIGHT_STALE_SECONDS:
                    in_flight = True
                    in_flight_owner = tr_doc.get('inFlightOwner') or ''
                    in_flight_since = since_iso
            except (ValueError, AttributeError):
                pass

        out.append({
            'threadId': tid,
            'username': username,
            'source': t.get('_source', 'primary'),
            'lastActivityAt': last_act_iso,
            'status': status,
            'customerMessage': last_text,
            'customerMessageAt': customer_at,
            'lastBotReply': last_bot_reply,
            'lastBotReplyAt': last_bot_ts,
            'inFlight': in_flight,
            'inFlightOwner': in_flight_owner,
            'inFlightSince': in_flight_since,
        })

    no_msg_count = sum(1 for x in out if x['status'] == 'already_replied' and not x['customerMessage'])
    return {
        'totalThreads': len(out),
        'needsReplyCount': needs_reply_count,
        'alreadyRepliedCount': already_replied_count,
        'closedCount': sum(1 for x in out if x['status'] == 'closed_handoff_sent'),
        'noCustomerMsgCount': no_msg_count,
        'pendingFolderCount': sum(1 for x in out if x['source'] == 'pending'),
        'threads': out,
    }


async def reply_all_awaiting(max_threads: int = 30) -> dict:
    """Fire one-shot replies for every thread currently in `needs_reply`
    state. Borrows the live bot's Playwright sender if running, else
    spins up an ephemeral one. Bounded by `max_threads` and a 5-12s
    cooldown between sends to avoid IG rate-limit flags. Early-aborts
    if the FIRST 2 attempts both fail (likely a session/browser issue).
    """
    # Lazy import — `_lifecycle` itself depends on snapshot via manual paths,
    # so importing at module level would create an import cycle.
    from ._lifecycle import manual_send_to_thread

    snap = await get_inbox_snapshot()
    if snap.get('error'):
        return {'sent': 0, 'errors': 0, 'queued': 0, 'error': snap['error']}
    candidates = [t for t in (snap.get('threads') or []) if t.get('status') == 'needs_reply']
    candidates = candidates[:max(0, max_threads)]
    if not candidates:
        return {'sent': 0, 'errors': 0, 'queued': 0}

    sent = errors = 0
    details: list[dict] = []
    await _log_activity('info', f'[REPLY-ALL] Starting bulk reply for {len(candidates)} thread(s)')
    for idx, t in enumerate(candidates, start=1):
        thread_id = t.get('threadId') or ''
        username = t.get('username') or 'unknown'
        customer_text = t.get('customerMessage') or ''
        if not thread_id or not customer_text:
            continue

        # Build minimal conversation history from our audit log
        history: list[dict] = []
        tr_doc = await db.ig_thread_replies.find_one(
            {'threadId': thread_id}, {'_id': 0, 'replies': 1},
        )
        for r in (tr_doc or {}).get('replies', [])[-3:]:
            if (r.get('incoming') or '').strip():
                history.append({'role': 'user', 'text': r['incoming']})
            if (r.get('reply') or '').strip():
                history.append({'role': 'bot', 'text': r['reply']})
        history.append({'role': 'user', 'text': customer_text})

        result = await manual_send_to_thread(thread_id, username, customer_text, history)
        if result.get('sent'):
            sent += 1
            details.append({'username': username, 'sent': True})
            # IG rate-limit hygiene — 5-12s spacing between sends
            await asyncio.sleep(random.uniform(5, 12))
        elif result.get('lockedByAnotherWorker'):
            # Another path (live loop / catchup) is already handling this
            # thread. Don't count it as an error — just skip and move on.
            details.append({'username': username, 'sent': False, 'skipped': 'locked'})
        else:
            errors += 1
            details.append({'username': username, 'sent': False, 'error': result.get('error', '')[:120]})
            # Bail if first 2 attempts both fail (probably browser/session issue)
            if errors >= 2 and sent == 0:
                await _log_activity(
                    'warn',
                    '[REPLY-ALL] Aborting — 2 consecutive failures. Check Recent Errors.',
                )
                break
    await _log_activity('info', f'[REPLY-ALL] Complete: sent={sent}, errors={errors}')
    return {
        'sent': sent,
        'errors': errors,
        'queued': len(candidates),
        'details': details,
    }


async def backfill_missing_conversations() -> dict:
    """One-time admin-triggered repair for the historical "silent send"
    bug — when `MessageSender.send()` returned True after pressing Enter
    without verification, every successful delivery wrote to
    `ig_thread_replies` (the per-thread audit log) but the matching mirror
    to `ig_messages` + `ig_conversations` (the Phase-4 UI collections) was
    only triggered on `success=True`. Many real sends never persisted to
    the UI collections because of the false-failure bug in v1 of `send()`.

    For each reply entry in `ig_thread_replies` we now:
      • Look for a matching `ig_messages` doc by (threadId, reply text
        prefix). If absent, create it.
      • Ensure a `ig_conversations` doc exists for the thread (kind=live)
        and that the customer+bot message pair is present in `messages[]`.

    Returns counts so the admin can see exactly what was backfilled.
    Idempotent — re-running won't create duplicates because we match on
    threadId + replyText prefix before inserting."""
    threads = await db.ig_thread_replies.find({}, {'_id': 0}).to_list(2000)
    scanned_threads = 0
    scanned_replies = 0
    backfilled_messages = 0
    created_conversations = 0
    skipped_existing = 0

    for t in threads:
        thread_id = t.get('threadId')
        username = t.get('username') or 'unknown'
        replies = t.get('replies') or []
        if not thread_id or not replies:
            continue
        scanned_threads += 1

        # Ensure a live conversation doc exists for this thread.
        conv = await db.ig_conversations.find_one(
            {'kind': 'live', 'senderId': username},
            {'_id': 0, 'id': 1, 'messages': 1},
        )
        if not conv:
            conv_id = str(uuid.uuid4())
            now_iso = datetime.now(timezone.utc).isoformat()
            await db.ig_conversations.insert_one({
                'id': conv_id,
                'kind': 'live',
                'senderId': username,
                'threadId': thread_id,
                'messages': [],
                'createdAt': now_iso,
                'updatedAt': now_iso,
            })
            existing_msg_texts: set[str] = set()
            created_conversations += 1
        else:
            conv_id = conv['id']
            existing_msg_texts = {
                (m.get('text') or '')[:100]
                for m in (conv.get('messages') or [])
                if (m.get('role') or '') == 'bot'
            }

        # For each historical reply entry, ensure both ig_messages and
        # ig_conversations.messages have a record. Match by threadId +
        # reply text prefix so re-running doesn't duplicate.
        for r in replies:
            scanned_replies += 1
            reply_text = (r.get('reply') or '').strip()
            if not reply_text:
                continue
            reply_prefix = reply_text[:100]
            existing_msg = await db.ig_messages.find_one(
                {
                    'threadId': thread_id,
                    'replyText': {'$regex': f'^{re.escape(reply_prefix[:60])}'},
                },
                {'_id': 0, 'id': 1},
            )
            if existing_msg:
                skipped_existing += 1
                continue

            ts_iso = r.get('ts') or datetime.now(timezone.utc).isoformat()
            incoming = (r.get('incoming') or '').strip()
            source = r.get('source') or 'ai'

            # Insert into ig_messages — historical so responseTimeMs=0
            await db.ig_messages.insert_one({
                'id': str(uuid.uuid4()),
                'senderId': username,
                'threadId': thread_id,
                'conversationId': conv_id,
                'inboundText': incoming,
                'replyText': reply_text,
                'source': source,
                'status': 'replied',
                'responseTimeMs': 0,
                'createdAt': ts_iso,
                'backfilled': True,
            })
            backfilled_messages += 1

            # Push the user+bot pair onto ig_conversations.messages if not
            # already there (dedupe on text prefix).
            if reply_prefix not in existing_msg_texts:
                push_msgs = []
                if incoming:
                    push_msgs.append({'role': 'user', 'text': incoming, 'ts': ts_iso})
                push_msgs.append({'role': 'bot', 'text': reply_text, 'source': source, 'ts': ts_iso})
                await db.ig_conversations.update_one(
                    {'id': conv_id},
                    {
                        '$push': {'messages': {'$each': push_msgs}},
                        '$set': {'updatedAt': ts_iso},
                    },
                )
                existing_msg_texts.add(reply_prefix)

    return {
        'scannedThreads': scanned_threads,
        'scannedReplies': scanned_replies,
        'backfilledMessages': backfilled_messages,
        'createdConversations': created_conversations,
        'skippedAlreadyPresent': skipped_existing,
    }
