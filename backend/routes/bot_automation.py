"""Instagram DM Automation routes — controls the live Playwright bot.

All endpoints under `/api/bot/automation/*` require admin role (the Bot ·
Instagram page is `adminOnly` for the same reason — only the platform owner
should be starting the headless browser worker).
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core.database import db
from core.security import User, get_current_user, require_admin
from services import instagram_bot as bot

router = APIRouter(prefix='/bot/automation', tags=['bot-automation'])


# ─── Schemas ──────────────────────────────────────────────────────────────

class CookieImport(BaseModel):
    """Frontend posts the raw Cookie Editor JSON array here. We store it
    server-side in MongoDB and never echo it back."""
    cookies: list


class SettingsInput(BaseModel):
    startHour: int = 10
    startMinute: int = 0
    endHour: int = 21
    endMinute: int = 0
    maxRepliesPerHour: int = 15
    pollMin: int = 90
    pollMax: int = 180
    highPriorityDelayMin: int = 3
    highPriorityDelayMax: int = 8
    mediumPriorityDelayMin: int = 8
    mediumPriorityDelayMax: int = 20
    lowPriorityDelayMin: int = 15
    lowPriorityDelayMax: int = 40


# ─── Cookie + session management ─────────────────────────────────────────

@router.post('/cookies')
async def import_cookies(payload: CookieImport, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    if not payload.cookies or not isinstance(payload.cookies, list):
        raise HTTPException(400, 'Expected a JSON array of cookie objects')
    if not any(c.get('name') == 'sessionid' and c.get('value') for c in payload.cookies):
        raise HTTPException(400, 'Cookie set must include a non-empty sessionid')
    meta = await bot.save_cookies(payload.cookies)
    return {'saved': True, **meta}


@router.get('/session')
async def session_status(current_user: User = Depends(get_current_user)):
    """Returns whether a session exists and which IG user it belongs to.
    Never returns the cookies themselves."""
    require_admin(current_user)
    doc = await db.ig_config.find_one(
        {'_id': 'session'},
        {'_id': 0, 'hasSessionId': 1, 'igUserId': 1, 'updatedAt': 1, 'cookies': 1},
    )
    if not doc:
        return {'exists': False}
    return {
        'exists': True,
        'igUserId': doc.get('igUserId'),
        'hasSessionId': doc.get('hasSessionId', False),
        'updatedAt': doc.get('updatedAt'),
        'cookieCount': len(doc.get('cookies') or []),
    }


@router.delete('/session')
async def delete_session(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.ig_config.delete_one({'_id': 'session'})
    return {'exists': False}


# ─── Bot lifecycle ────────────────────────────────────────────────────────

@router.post('/start')
async def start(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    session = await db.ig_config.find_one({'_id': 'session'}, {'_id': 0, 'hasSessionId': 1})
    if not session or not session.get('hasSessionId'):
        raise HTTPException(400, 'Import Instagram cookies first')
    result = await bot.start_bot()
    if 'error' in result:
        raise HTTPException(409, result['error'])
    return result


@router.post('/catchup-now')
async def catchup_now(dry_run: bool = False, current_user: User = Depends(get_current_user)):
    """Admin-triggered on-demand catch-up sweep. Works whether the live bot
    is running (reuses its sender) or stopped (spins up an ephemeral
    Playwright sender). Set `?dry_run=true` to preview targets without
    sending."""
    require_admin(current_user)
    return await bot.run_catchup_now(dry_run=dry_run)


@router.post('/backfill-missing')
async def backfill_missing(current_user: User = Depends(get_current_user)):
    """One-time admin-triggered repair for the "silent send" bug — backfill
    `ig_messages` + `ig_conversations` from the `ig_thread_replies` audit
    log for historical sends that weren't persisted to the UI collections.
    Idempotent — safe to re-run; existing entries are skipped."""
    require_admin(current_user)
    return await bot.backfill_missing_conversations()


@router.get('/inbox-snapshot')
async def inbox_snapshot(current_user: User = Depends(get_current_user)):
    """Return a live snapshot of the IG inbox (Primary + Pending), with
    each thread classified into needs-reply / already-replied. Used by
    the "Awaiting Reply" tab on Bot · Conversations so admins can see
    every thread the bot can see, even before catch-up runs.

    Cached by the live bot when running (reuses its inbox reader); spins
    up an ephemeral reader otherwise."""
    require_admin(current_user)
    return await bot.get_inbox_snapshot()


@router.post('/reply-thread')
async def reply_thread(payload: dict, current_user: User = Depends(get_current_user)):
    """One-shot manual reply for a specific IG thread. Body: {threadId,
    username, customerText, forceClose?}. Used by the Awaiting Reply tab's
    per-row "Reply now" button."""
    require_admin(current_user)
    thread_id = (payload or {}).get('threadId')
    username = (payload or {}).get('username') or 'unknown'
    customer_text = (payload or {}).get('customerText') or ''
    if not thread_id or not customer_text:
        raise HTTPException(400, 'threadId and customerText required')
    # Build a minimal conversation history from our audit log (so the LLM
    # has context for the reply).
    from services import instagram_bot as ig_bot_mod
    history: list[dict] = []
    tr_doc = await ig_bot_mod.db.ig_thread_replies.find_one(
        {'threadId': thread_id}, {'_id': 0, 'replies': 1},
    )
    for r in (tr_doc or {}).get('replies', [])[-3:]:
        if (r.get('incoming') or '').strip():
            history.append({'role': 'user', 'text': r['incoming']})
        if (r.get('reply') or '').strip():
            history.append({'role': 'bot', 'text': r['reply']})
    history.append({'role': 'user', 'text': customer_text})
    return await bot.manual_send_to_thread(thread_id, username, customer_text, history)


@router.post('/reply-all-awaiting')
async def reply_all_awaiting(payload: dict | None = None, current_user: User = Depends(get_current_user)):
    """Bulk-reply to every thread currently marked `needs_reply` in the
    live IG inbox snapshot. Bounded by `?max=N` (default 30) to keep a
    single sweep under IG rate-limit territory."""
    require_admin(current_user)
    max_n = int((payload or {}).get('max', 30))
    return await bot.reply_all_awaiting(max_threads=max_n)


@router.post('/stop')
async def stop(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await bot.stop_bot()


@router.get('/status')
async def status(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await bot.get_status()


@router.post('/install-browser')
async def install_browser(current_user: User = Depends(get_current_user)):
    """Manually trigger `playwright install chromium`. Useful when the
    automatic install on bot start failed and the admin wants to retry
    without restarting the worker. Returns the install output so the admin
    can see what went wrong (missing system libs, network, disk quota)."""
    require_admin(current_user)
    from services.instagram_bot import MessageSender
    ok, output = await MessageSender._ensure_chromium_installed()
    return {'ok': ok, 'output': output[-3000:]}


@router.get('/install-log')
async def install_log(current_user: User = Depends(get_current_user)):
    """Last 10 chromium-install attempts (return codes + tail of output)."""
    require_admin(current_user)
    docs = await db.ig_install_log.find({}, {'_id': 0}).sort('createdAt', -1).limit(10).to_list(10)
    return docs


@router.post('/backfill-conversations')
async def backfill_conversations(current_user: User = Depends(get_current_user)):
    """One-shot: replay every `ig_thread_replies` row into `ig_messages` +
    `ig_conversations` (kind='live') so the Bot Dashboard / Analytics /
    Conversations pages show data that was sent by the bot before those
    collections started being populated.

    Idempotent — skips threads that already have a `live` conversation
    with the same senderId so re-runs don't duplicate."""
    require_admin(current_user)
    import uuid as _uuid
    from datetime import datetime as _dt, timezone as _tz

    threads = await db.ig_thread_replies.find({}, {'_id': 0}).to_list(2000)
    new_convs = 0
    new_msgs = 0
    for t in threads:
        username = t.get('username') or 'unknown'
        thread_id = t.get('threadId')
        replies = t.get('replies') or []
        existing = await db.ig_conversations.find_one(
            {'kind': 'live', 'senderId': username}, {'_id': 0, 'id': 1},
        )
        if existing:
            conv_id = existing['id']
        else:
            conv_id = str(_uuid.uuid4())
            now = _dt.now(_tz.utc).isoformat()
            await db.ig_conversations.insert_one({
                'id': conv_id, 'kind': 'live', 'senderId': username,
                'threadId': thread_id, 'messages': [],
                'createdAt': replies[0].get('ts') if replies else now,
                'updatedAt': replies[-1].get('ts') if replies else now,
            })
            new_convs += 1

        # Build the message list from replies and append (skip duplicates by ts)
        existing_doc = await db.ig_conversations.find_one({'id': conv_id}, {'_id': 0, 'messages': 1})
        existing_ts = {(m.get('ts'), m.get('role')) for m in (existing_doc.get('messages') or [])}
        to_push = []
        for r in replies:
            in_ts = r.get('ts')
            if (in_ts, 'user') not in existing_ts:
                to_push.append({'role': 'user', 'text': r.get('incoming', ''), 'ts': in_ts})
            if (in_ts, 'bot') not in existing_ts:
                to_push.append({'role': 'bot', 'text': r.get('reply', ''), 'source': r.get('source', 'ai'), 'ts': in_ts})
            # Also seed ig_messages so Analytics has data
            exists = await db.ig_messages.find_one(
                {'senderId': username, 'createdAt': in_ts}, {'_id': 0, 'id': 1},
            )
            if not exists and in_ts:
                await db.ig_messages.insert_one({
                    'id': str(_uuid.uuid4()),
                    'senderId': username,
                    'threadId': thread_id,
                    'conversationId': conv_id,
                    'inboundText': r.get('incoming', ''),
                    'replyText': r.get('reply', ''),
                    'source': r.get('source', 'ai'),
                    'ruleName': None,
                    'status': 'replied',
                    'responseTimeMs': 0,
                    'createdAt': in_ts,
                })
                new_msgs += 1
        if to_push:
            await db.ig_conversations.update_one(
                {'id': conv_id},
                {'$push': {'messages': {'$each': to_push}}, '$set': {'updatedAt': replies[-1].get('ts')}},
            )

    return {
        'threadsScanned': len(threads),
        'newConversations': new_convs,
        'newMessages': new_msgs,
    }


# ─── Activity feed + thread reply log + screenshot review ───────────────

@router.get('/activity')
async def activity_feed(limit: int = 50, kind: Optional[str] = None, current_user: User = Depends(get_current_user)):
    """Recent bot activity log. Optional `kind` filter (e.g. `?kind=error`)
    surfaces only entries of that kind — used by the Errors card so admins
    can see exactly what's failing without the noisy info/replied rows in
    the way."""
    require_admin(current_user)
    q = {'kind': kind} if kind else {}
    docs = await db.ig_activity.find(q, {'_id': 0}).sort('ts', -1).limit(min(limit, 200)).to_list(200)
    return docs


@router.get('/thread-replies')
async def thread_replies(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    docs = await db.ig_thread_replies.find({}, {'_id': 0}).sort('lastTs', -1).limit(50).to_list(50)
    return docs


@router.get('/screenshots')
async def list_screenshots(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    docs = await db.ig_screenshots.find({}, {'_id': 0}).sort('createdAt', -1).limit(30).to_list(30)
    return docs


@router.get('/screenshots/{shot_id}')
async def serve_screenshot(shot_id: str, current_user: User = Depends(get_current_user)):
    """Serve the actual PNG so the admin can debug send failures."""
    require_admin(current_user)
    doc = await db.ig_screenshots.find_one({'id': shot_id}, {'_id': 0, 'path': 1})
    if not doc or not os.path.exists(doc.get('path', '')):
        raise HTTPException(404, 'Screenshot not found')
    return FileResponse(doc['path'], media_type='image/png')


# ─── Settings ─────────────────────────────────────────────────────────────

@router.get('/settings')
async def get_bot_settings(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await bot.get_settings()


@router.put('/settings')
async def update_bot_settings(payload: SettingsInput, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.ig_config.update_one(
        {'_id': 'bot_settings'},
        {'$set': payload.model_dump()},
        upsert=True,
    )
    return await bot.get_settings()
