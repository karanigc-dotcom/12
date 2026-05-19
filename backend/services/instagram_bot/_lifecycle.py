"""Lifecycle entry points — start / stop / status / autoresume, plus
admin-triggered single-shot operations (`run_catchup_now`,
`manual_send_to_thread`).

These are the functions exported as the public API of the package.
Routes / server.py import them via the package's `__init__.py`.
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import datetime, timedelta, timezone

from core.database import db
from services.bot_rule_engine import generate_reply

from . import _state
from ._core import InstagramBot
from ._helpers import (
    _customer_gave_useful_info,
    _reply_is_closing,
    IST,
    find_unreplied_customer_message,
    get_settings,
    is_active,
    is_thread_closed,
    now_ist,
)
from ._locks import _thread_send_guard
from ._messages import (
    _log_activity,
    _log_thread_reply,
    _persist_message_and_conversation,
    _send_reply_with_msgs,
)
from ._reader import InboxReader
from ._recovery import _classify_recovery
from ._sender import MessageSender
from ._session import load_session

logger = logging.getLogger('instagram_bot')


# ─── Start / Stop / Status / AutoResume ──────────────────────────────────

async def start_bot() -> dict:
    if _state._bot and _state._bot.running:
        return {'error': 'Bot is already running'}
    _state._bot = InstagramBot()
    _state._task = asyncio.create_task(_state._bot.start())
    return {'message': 'Bot started'}


async def autoresume_on_startup() -> dict:
    """Called from the FastAPI lifespan startup hook. If the DB still
    says the bot was `running=True` but the heartbeat is stale (>60s),
    the previous process died (container restart, deploy, OOM, etc.).

    Decision matrix:
      • No prior state at all              → do nothing, return.
      • `running=False` (manual stop)       → respect the admin's intent, do not auto-start.
      • `running=True` + recent heartbeat   → another worker already has it (won't happen with --workers 1).
      • `running=True` + stale heartbeat    → process died. If session cookies exist AND we're inside active hours,
                                              auto-call start_bot() and write an `auto_resumed_after_restart`
                                              activity entry. Otherwise mark `stopReason=process_died_*` so the UI can show why.
    """
    try:
        state = await db.ig_config.find_one({'_id': 'bot_state'}, {'_id': 0}) or {}
    except Exception as e:
        logger.error('autoresume: state read failed: %s', e)
        return {'resumed': False, 'reason': 'db_unavailable'}

    if not state:
        return {'resumed': False, 'reason': 'no_prior_state'}
    if not state.get('running'):
        return {'resumed': False, 'reason': 'previously_stopped_manually'}

    hb_iso = state.get('lastHeartbeatAt') or ''
    hb_stale = True
    if hb_iso:
        try:
            hb_dt = datetime.fromisoformat(hb_iso.replace('Z', '+00:00'))
            age_s = (datetime.now(timezone.utc) - hb_dt).total_seconds()
            hb_stale = age_s > 60
        except ValueError:
            hb_stale = True

    if not hb_stale:
        # Heartbeat is fresh — should not happen with --workers 1, but be safe.
        return {'resumed': False, 'reason': 'heartbeat_fresh_other_worker'}

    # Process died. Mark `running=False` + stop reason so the UI is accurate
    # while we attempt the resume.
    await db.ig_config.update_one(
        {'_id': 'bot_state'},
        {'$set': {
            'running': False,
            'stopReason': 'process_died',
            'stopDetail': f'Heartbeat stale since {hb_iso} — FastAPI process restarted',
            'stoppedAt': datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    await _log_activity('warn', f'[AUTORESUME] Detected process_died (heartbeat stale since {hb_iso[:19]})')

    # Verify session cookies exist
    session_exists = await db.ig_config.count_documents({'_id': 'session'}) > 0
    if not session_exists:
        await _log_activity('warn', '[AUTORESUME] Skipped — no IG session cookies on file.')
        return {'resumed': False, 'reason': 'no_session_cookies'}

    # Respect active hours so we don't fire the bot at 4 AM after a redeploy.
    settings = await get_settings()
    if not is_active(settings):
        await _log_activity('info', '[AUTORESUME] Skipped — outside active hours; admin can Start manually.')
        return {'resumed': False, 'reason': 'outside_active_hours'}

    # All good — fire it up.
    await _log_activity('info', '[AUTORESUME] Restoring bot after process restart')
    result = await start_bot()
    return {
        'resumed': 'error' not in result,
        'reason': 'auto_resumed_after_process_died',
        **(result or {}),
    }


async def stop_bot() -> dict:
    if _state._bot:
        await _state._bot.stop()
    if _state._task:
        _state._task.cancel()
        try:
            await _state._task
        except asyncio.CancelledError:
            pass
    _state._bot, _state._task = None, None
    return {'message': 'Bot stopped'}


async def get_status() -> dict:
    settings = await get_settings()
    state = await db.ig_config.find_one({'_id': 'bot_state'}, {'_id': 0}) or {}
    session_exists = await db.ig_config.count_documents({'_id': 'session'}) > 0
    # Heartbeat-based watchdog: if the DB still says running=True but the
    # last heartbeat is >60s old, the in-process task is dead (e.g. the
    # container restarted between heartbeats). Surface this as a definitive
    # stop reason so the operator knows WHY the bot vanished.
    hb_iso = state.get('lastHeartbeatAt') or ''
    hb_stale = True
    if hb_iso:
        try:
            hb_dt = datetime.fromisoformat(hb_iso.replace('Z', '+00:00'))
            age_s = (datetime.now(timezone.utc) - hb_dt).total_seconds()
            hb_stale = age_s > 60
        except ValueError:
            hb_stale = True

    if _state._bot and not hb_stale:
        return {
            **_state._bot.stats,
            'running': _state._bot.running,
            'paused': _state._bot.paused,
            'pauseReason': _state._bot.pause_reason,
            'sessionExists': True,
            'activeHours': is_active(settings),
            'currentTimeIst': now_ist().strftime('%Y-%m-%d %H:%M:%S'),
            'settings': settings,
            'stopReason': state.get('stopReason') or '',
            'stopDetail': state.get('stopDetail') or '',
            'stoppedAt': state.get('stoppedAt') or '',
            'lastHeartbeatAt': hb_iso,
        }

    # Bot is NOT running (or the in-process task died — heartbeat is stale).
    # Pull cumulative counters from persisted state so historical stats
    # survive restart. Surface `stopReason` so the UI can explain WHY
    # the bot is down.
    return {
        'running': False,
        'paused': False,
        'pauseReason': '',
        'sessionExists': session_exists,
        'activeHours': is_active(settings),
        'currentTimeIst': now_ist().strftime('%Y-%m-%d %H:%M:%S'),
        'status': 'stopped',
        'totalChecked': state.get('totalChecked', 0),
        'totalReplied': state.get('totalReplied', 0),
        'totalSkipped': state.get('totalSkipped', 0),
        'errors': state.get('errors', 0),
        'lastPoll': state.get('lastPoll'),
        'startedAt': state.get('startedAt'),
        'settings': settings,
        # The 4 new fields the UI uses to render the "Stopped — reason: …" line.
        'stopReason': state.get('stopReason') or ('process_died' if (state.get('running') and hb_stale) else ''),
        'stopDetail': state.get('stopDetail') or ('Heartbeat went stale; FastAPI process likely restarted (deploy/OOM)' if (state.get('running') and hb_stale) else ''),
        'stoppedAt': state.get('stoppedAt') or '',
        'lastHeartbeatAt': hb_iso,
    }


# ─── On-demand admin operations ─────────────────────────────────────────

async def run_catchup_now(dry_run: bool = False) -> dict:
    """On-demand catch-up sweep — works whether the live bot is running or
    stopped (uses an ephemeral Playwright sender in the stopped case).

    Returns {scanned, queued, sent, errors, dryRun, details: [...]}. When
    `dry_run=True`, returns the list of threads catch-up WOULD nudge
    without actually sending anything.

    Pre-flight: if the last 10 min of error logs show >= 2 SESSION-pattern
    entries (wrong_url, expired cookies, login redirects), the function
    refuses to start a new sweep and returns a clear actionable error.
    Saves the operator from clicking the button 5x and watching every
    attempt fail the same way.
    """
    session = await load_session()
    if not session:
        return {
            'scanned': 0, 'queued': 0, 'sent': 0, 'errors': 0,
            'dryRun': dry_run,
            'error': 'No Instagram session — import cookies first.',
            'details': [],
        }

    # ── Pre-flight session check ──
    # Only enforced for actual runs (not dry-run preview).
    if not dry_run:
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(minutes=10)).astimezone(IST).isoformat()
        session_hits = 0
        cur = db.ig_activity.find(
            {'kind': 'error', 'ts': {'$gte': cutoff_iso}},
            {'_id': 0, 'message': 1},
        )
        async for d in cur:
            if _classify_recovery(d.get('message', '')) == 'SESSION':
                session_hits += 1
        if session_hits >= 2:
            await _log_activity(
                'warn',
                f'[CATCHUP-MANUAL] Refused — {session_hits} SESSION errors in last 10 min. Admin must re-import cookies first.',
            )
            return {
                'scanned': 0, 'queued': 0, 'sent': 0, 'errors': 0,
                'dryRun': False,
                'error': (
                    f'Session looks expired ({session_hits} recent SESSION errors). '
                    'Re-import Instagram cookies under Bot · Instagram → Session, '
                    'then try Catch-up again.'
                ),
                'details': [],
            }

    now_utc = datetime.now(timezone.utc)

    # ── IG-inbox-driven candidate detection ──
    # Mirror what the live bot's catchup does — fetch the actual IG inbox
    # (via aiohttp) and identify every thread where we owe a reply. This
    # captures threads the bot has never processed (yesterday's missed
    # messages, IG-auto-welcome poisoning, etc.) which the previous
    # DB-driven approach would skip entirely.
    use_existing_for_read = bool(_state._bot and _state._bot.running and _state._bot.reader)
    if use_existing_for_read:
        reader = _state._bot.reader
    else:
        reader = InboxReader()
        ok_r = await reader.load()
        if not ok_r:
            return {
                'scanned': 0, 'queued': 0, 'sent': 0, 'errors': 0,
                'dryRun': dry_run,
                'error': 'Could not connect to IG inbox — re-import cookies and try again.',
                'details': [],
            }
    threads = await reader.get_inbox_paginated(total=100)
    pending = await reader.get_pending_inbox(limit=50)
    if isinstance(pending, list) and pending:
        existing_ids = {t.get('thread_id') for t in threads}
        for p in pending:
            if p.get('thread_id') and p['thread_id'] not in existing_ids:
                threads.append(p)
    if not threads:
        return {
            'scanned': 0, 'queued': 0, 'sent': 0, 'errors': 0,
            'dryRun': dry_run,
            'error': 'IG inbox returned no threads',
            'details': [],
        }
    try:
        threads.sort(key=lambda t: int(t.get('last_activity_at') or 0), reverse=True)
    except Exception:
        pass

    to_handle: list[dict] = []
    skipped_closed = skipped_recent = skipped_cooldown = 0
    for thread in threads:
        thread_id = thread.get('thread_id') or ''
        if not thread_id:
            continue
        if await is_thread_closed(thread_id):
            skipped_closed += 1
            continue
        customer_msg = await find_unreplied_customer_message(thread, reader.user_id)
        if not customer_msg:
            continue
        text = (customer_msg.get('text') or '').strip()
        if not text:
            continue
        users = thread.get('users') or []
        username = users[0].get('username') if users else 'unknown'
        conv = await db.ig_conversations.find_one(
            {'kind': 'live', 'threadId': thread_id},
            {'_id': 0, 'id': 1, 'lastCatchupNudgeAt': 1},
        )
        if conv and conv.get('lastCatchupNudgeAt'):
            try:
                last_nudge_dt = datetime.fromisoformat(conv['lastCatchupNudgeAt'].replace('Z', '+00:00'))
                if (now_utc - last_nudge_dt) < timedelta(hours=24):
                    skipped_cooldown += 1
                    continue
            except ValueError:
                pass

        # Force-close only when the bot already sent a non-closing reply
        # >2h ago AND the customer's latest message has no useful info
        # (no city / area / product mention). Otherwise let the regular
        # AI handle the reply — dumping a state-wide directory when the
        # customer DID give us their city is bad UX.
        force_close = False
        if not _customer_gave_useful_info(text):
            tr_doc = await db.ig_thread_replies.find_one(
                {'threadId': thread_id}, {'_id': 0, 'replies': {'$slice': -1}},
            )
            if tr_doc and tr_doc.get('replies'):
                last_reply = tr_doc['replies'][-1] or {}
                last_reply_text = (last_reply.get('reply') or '').strip()
                if last_reply_text and not _reply_is_closing(last_reply_text):
                    try:
                        last_reply_dt = datetime.fromisoformat((last_reply.get('ts') or '').replace('Z', '+00:00'))
                        if last_reply_dt.tzinfo is None:
                            last_reply_dt = last_reply_dt.replace(tzinfo=IST)
                        age_hours = (now_utc - last_reply_dt.astimezone(timezone.utc)).total_seconds() / 3600
                        if age_hours >= 2:
                            force_close = True
                    except ValueError:
                        pass

        to_handle.append({
            'threadId': thread_id,
            'username': username,
            'customerText': text,
            '_forceClose': force_close,
            '_lastRole': 'user',  # since find_unreplied_customer_message returned a customer msg
            'id': (conv or {}).get('id'),
        })

    if dry_run:
        return {
            'scanned': len(threads),
            'queued': len(to_handle),
            'sent': 0, 'errors': 0,
            'skipped': {
                'alreadyClosed': skipped_closed,
                'tooRecent': skipped_recent,
                'cooldown24h': skipped_cooldown,
            },
            'dryRun': True,
            'details': [
                {
                    'username': c.get('username'),
                    'threadId': c.get('threadId'),
                    'lastRole': c.get('_lastRole'),
                    'forceClose': c.get('_forceClose'),
                    'lastText': (c.get('customerText') or '')[:120],
                }
                for c in to_handle
            ],
        }

    if not to_handle:
        return {
            'scanned': len(threads), 'queued': 0, 'sent': 0, 'errors': 0,
            'skipped': {
                'alreadyClosed': skipped_closed,
                'tooRecent': skipped_recent,
                'cooldown24h': skipped_cooldown,
            },
            'dryRun': False, 'details': [],
        }

    # Acquire a sender — borrow the live bot's if running, else ephemeral.
    use_existing = bool(_state._bot and _state._bot.running and _state._bot.sender)
    sender = _state._bot.sender if use_existing else MessageSender(session)
    started_ephemeral = False
    if not use_existing:
        ok, err = await sender.start()
        if not ok:
            return {
                'scanned': len(threads), 'queued': len(to_handle),
                'sent': 0, 'errors': 1, 'dryRun': False,
                'error': f'Browser failed to start: {err[:200]}',
                'details': [],
            }
        started_ephemeral = True

    sent = errors = 0
    details: list[dict] = []
    try:
        await _log_activity('info', f'Manual catch-up triggered: {len(to_handle)} thread(s) to nudge')
        for item in to_handle:
            thread_id = item['threadId']
            username = item.get('username') or 'unknown'
            last_incoming = item.get('customerText', '')
            force_close = bool(item.get('_forceClose'))
            label = '[CATCHUP-MANUAL-FORCE]' if force_close else '[CATCHUP-MANUAL]'

            # ── Per-thread guard so live loop / reply-all / manual don't
            #    double-send to this same thread while we're working it.
            async with _thread_send_guard(thread_id, 'manual-catchup') as guard:
                if not guard.entered:
                    details.append({'username': username, 'forceClose': force_close, 'sent': False, 'skipped': 'locked'})
                    continue

                # Synthesize minimal history from our thread audit log (last 3 turns)
                history: list[dict] = []
                tr_doc = await db.ig_thread_replies.find_one(
                    {'threadId': thread_id}, {'_id': 0, 'replies': 1},
                )
                for r in (tr_doc or {}).get('replies', [])[-3:]:
                    if (r.get('incoming') or '').strip():
                        history.append({'role': 'user', 'text': r['incoming']})
                    if (r.get('reply') or '').strip():
                        history.append({'role': 'bot', 'text': r['reply']})
                history.append({'role': 'user', 'text': last_incoming})

                t0 = time.time()
                reply = await generate_reply(
                    last_incoming,
                    conversation_history=history,
                    customer_name=username,
                    force_close=force_close,
                )
                success = await _send_reply_with_msgs(sender, thread_id, reply)
                elapsed_ms = int((time.time() - t0) * 1000)
                if success:
                    sent += 1
                    if use_existing:
                        _state._bot.stats['totalReplied'] += 1
                        await _state._bot._save_state()
                    await _log_activity('replied', f'{label} Replied @{username} ({reply["source"]}): {reply["response"][:60]}')
                    await _log_thread_reply(thread_id, username, last_incoming, reply['response'], reply['source'])
                    await _persist_message_and_conversation(thread_id, username, last_incoming, reply, elapsed_ms)
                    await db.ig_conversations.update_one(
                        {'kind': 'live', 'threadId': thread_id},
                        {'$set': {'lastCatchupNudgeAt': datetime.now(timezone.utc).isoformat()}},
                    )
                    details.append({'username': username, 'forceClose': force_close, 'sent': True})
                    # Cooldown between sends to avoid IG rate flags
                    await asyncio.sleep(random.uniform(5, 12))
                else:
                    errors += 1
                    await _log_activity('error', f'{label} Send failed @{username}')
                    await db.ig_config.update_one(
                        {'_id': 'bot_state'},
                        {'$inc': {'errors': 1}},
                        upsert=True,
                    )
                    if use_existing:
                        _state._bot.stats['errors'] = _state._bot.stats.get('errors', 0) + 1
                        await _state._bot._save_state()
                    details.append({'username': username, 'forceClose': force_close, 'sent': False})
                    # Early abort
                    if errors >= 2 and sent == 0:
                        await _log_activity(
                            'warn',
                            f'{label} Aborting catch-up — 2 consecutive failures, likely a session/browser issue. Check Recent Errors.',
                        )
                        break
        await _log_activity('info', f'Manual catch-up complete: sent={sent}, errors={errors}')
    finally:
        if started_ephemeral:
            try:
                await sender.close()
            except Exception:
                pass

    return {
        'scanned': len(threads),
        'queued': len(to_handle),
        'sent': sent,
        'errors': errors,
        'skipped': {
            'alreadyClosed': skipped_closed,
            'tooRecent': skipped_recent,
            'cooldown24h': skipped_cooldown,
        },
        'dryRun': False,
        'usedEphemeralSender': started_ephemeral,
        'details': details,
    }


async def manual_send_to_thread(thread_id: str, username: str, last_incoming: str, conv_history: list) -> dict:
    """Bypass ALL guardrails (delay / hourly cap / active hours / running
    state) and send the bot's AI reply RIGHT NOW for a specific thread.
    Used by the admin "Send AI reply now" button in the Conversations UI.

    Workflow:
      1. SYNC step — fetch the live IG thread (last 20 msgs) so any
         customer messages that arrived AFTER our DB was last updated
         are factored in. The reply should ALWAYS respond to the
         customer's most recent message, not a stale snapshot.
      2. Acquire the per-thread send guard so the live loop / catchup
         can't double-send the same reply.
      3. Two sender paths:
         • FAST: live bot is running → reuse its warm Playwright sender.
         • EPHEMERAL: bot stopped → spin up a one-shot sender, tear down.

    Returns {sent, reply, source, ruleName, responseMs, ephemeral,
    syncedFromIg, originalText, latestText}.
    """
    session = await load_session()
    if not session:
        return {
            'sent': False,
            'error': 'No Instagram session — import cookies in Bot · Instagram first.',
        }

    # ── Step 1: SYNC from live IG inbox ──
    # The frontend passes the customerText it last cached. But the customer
    # may have sent newer messages on IG since then. Fetch the live thread,
    # extract the latest unreplied customer message, and use THAT as the
    # input to the AI. Also persist any new messages to ig_messages so the
    # UI updates next refresh.
    synced = False
    original_text = last_incoming
    latest_text = last_incoming
    use_existing_reader = bool(_state._bot and _state._bot.running and _state._bot.reader)
    if use_existing_reader:
        reader = _state._bot.reader
    else:
        reader = InboxReader()
        try:
            await reader.load()
        except Exception as e:
            logger.warning('manual_send sync: reader load failed: %s', e)
            reader = None
    if reader and reader.cookies:
        try:
            live_thread = await reader.get_thread(thread_id, limit=20)
            if isinstance(live_thread, dict) and live_thread.get('items'):
                latest_customer = await find_unreplied_customer_message(live_thread, reader.user_id)
                if latest_customer:
                    fresh_text = (latest_customer.get('text') or '').strip()
                    if fresh_text and fresh_text != last_incoming:
                        latest_text = fresh_text
                        synced = True
                        # Rebuild conversation_history from the live IG thread
                        # items (newest-first) so the LLM sees the actual
                        # most-recent exchange. Take up to 8 most recent text
                        # items, then reverse to chronological order for the
                        # prompt.
                        live_history: list[dict] = []
                        items = (live_thread.get('items') or [])[:8]
                        for it in items:
                            if it.get('item_type') != 'text':
                                continue
                            txt = (it.get('text') or '').strip()
                            if not txt:
                                continue
                            role = 'bot' if str(it.get('user_id') or '') == str(reader.user_id) else 'user'
                            live_history.append({'role': role, 'text': txt})
                        live_history.reverse()
                        conv_history = live_history if live_history else conv_history
                        await _log_activity(
                            'info',
                            f'[MANUAL-SYNC] @{username}: pulled fresh message from IG (was: "{last_incoming[:40]}" → now: "{fresh_text[:40]}")',
                        )
        except Exception as e:
            logger.warning('manual_send sync error: %s', e)

    # ── Step 2: acquire the per-thread send guard ──
    async with _thread_send_guard(thread_id, 'manual-send') as guard:
        if not guard.entered:
            return {
                'sent': False,
                'error': 'This thread is already being processed by the bot — try again in a moment.',
                'lockedByAnotherWorker': True,
            }

        # ── Step 3: pick a sender (warm live bot's or ephemeral) ──
        use_existing = bool(_state._bot and _state._bot.running and _state._bot.sender)
        sender = _state._bot.sender if use_existing else MessageSender(session)
        started_ephemeral = False
        if not use_existing:
            ok, err = await sender.start()
            if not ok:
                return {
                    'sent': False,
                    'error': f'Browser failed to start: {err[:280]}',
                }
            started_ephemeral = True

        start = time.time()
        try:
            reply = await generate_reply(latest_text, conversation_history=conv_history, customer_name=username)
            success = await _send_reply_with_msgs(sender, thread_id, reply)
            elapsed_ms = int((time.time() - start) * 1000)

            if success:
                label = '[MANUAL]' if use_existing else '[MANUAL-EPHEMERAL]'
                if synced:
                    label += '[SYNCED]'
                await _log_activity('replied', f'{label} Replied @{username} ({reply["source"]}): {reply["response"][:60]}')
                await _log_thread_reply(thread_id, username, latest_text, reply['response'], reply['source'])
                await _persist_message_and_conversation(thread_id, username, latest_text, reply, elapsed_ms)
                if use_existing:
                    # Only bump the live bot's counter when it actually owns
                    # the sender; otherwise the stat would persist on the
                    # next loop iteration and double-count if the bot were
                    # started later.
                    _state._bot.stats['totalReplied'] += 1
                    await _state._bot._save_state()
            else:
                await _log_activity('error', f'[MANUAL] Send failed @{username}')

            return {
                'sent': bool(success),
                'reply': reply['response'],
                'source': reply['source'],
                'ruleName': reply.get('ruleName'),
                'responseMs': elapsed_ms,
                'ephemeral': not use_existing,
                'syncedFromIg': synced,
                'originalText': original_text,
                'latestText': latest_text,
                'messageCount': len(reply.get('messages') or [reply['response']]),
            }
        finally:
            # Always tear down the one-shot sender so we don't leak a
            # Chromium process. The persistent live-bot sender (when we
            # borrowed one) stays untouched.
            if started_ephemeral:
                try:
                    await sender.close()
                except Exception:
                    pass
