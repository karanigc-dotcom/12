"""InstagramBot — the orchestrator class. Owns the asyncio main loop
that polls IG, generates replies via `bot_rule_engine`, and sends them
through the Playwright `MessageSender`.

Stop semantics:
  • Manual stop  → `_save_stop_reason('manual', ...)` from `stop()`
  • Loop exits   → `_save_stop_reason('loop_exited' or 'session_expired')`
  • Cancellation → `_save_stop_reason('process_died', ...)` (container restart)
  • Exception    → `_save_stop_reason('crashed', ...)` (unhandled error)
The watchdog in `get_status()` synthesises 'process_died' when DB still
says running=True but the heartbeat is stale > 60s.
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.database import db
from services.bot_rule_engine import generate_reply

from ._helpers import (
    _customer_gave_useful_info,
    _reply_is_closing,
    IST,
    classify_priority,
    find_unreplied_customer_message,
    get_settings,
    is_active,
    is_thread_closed,
    is_wind_down,
    now_ist,
    reply_delay,
)
from ._locks import _thread_send_guard
from ._messages import (
    _log_activity,
    _log_thread_reply,
    _persist_message_and_conversation,
    _send_reply_with_msgs,
)
from ._reader import InboxReader
from ._recovery import _auto_recovery_tick
from ._sender import MessageSender
from ._session import load_session

logger = logging.getLogger('instagram_bot')


class InstagramBot:
    def __init__(self):
        self.reader = InboxReader()
        self.sender: Optional[MessageSender] = None
        self.running = False
        self.paused = False
        self.pause_reason = ''
        self.stats = {
            'totalChecked': 0, 'totalReplied': 0, 'totalSkipped': 0,
            'errors': 0, 'lastPoll': None, 'startedAt': None, 'status': 'stopped',
        }
        self.replies_this_hour = 0
        self.hour_start = time.time()

    async def _log(self, kind: str, message: str) -> None:
        await _log_activity(kind, message)

    async def _log_thread_reply(self, thread_id: str, username: str, incoming: str, reply: str, source: str) -> None:
        await _log_thread_reply(thread_id, username, incoming, reply, source)

    async def _persist_message_and_conversation(
        self, thread_id: str, username: str, incoming: str,
        reply: dict, response_ms: int,
    ) -> None:
        await _persist_message_and_conversation(thread_id, username, incoming, reply, response_ms)

    async def _save_state(self) -> None:
        """Persist counters + status to MongoDB. ALWAYS bumps
        `lastHeartbeatAt` so a watchdog at startup can detect "process
        died" (running=True flag in DB but heartbeat is stale > 60s).
        """
        await db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {
                **self.stats,
                'running': self.running,
                'paused': self.paused,
                'pauseReason': self.pause_reason,
                'lastHeartbeatAt': datetime.now(timezone.utc).isoformat(),
                'updatedAt': datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True,
        )

    async def _save_stop_reason(self, reason: str, detail: str = '') -> None:
        """Persist a definitive stop reason + timestamp to the bot_state
        doc so the UI can render WHY the bot stopped (not just THAT it
        stopped). Called from the `start()` finally-block when the loop
        exits — covers session_expired, IG_CHALLENGE, manual stop,
        uncaught exception, and asyncio.CancelledError (container
        restart) cases.
        """
        await db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {
                'stopReason': reason,
                'stopDetail': detail[:300],
                'stoppedAt': datetime.now(timezone.utc).isoformat(),
                'running': False,
                'lastHeartbeatAt': datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True,
        )

    async def start(self) -> None:
        self.running = True
        self.stats['startedAt'] = now_ist().isoformat()
        self.stats['status'] = 'starting'
        # Clear any prior stop reason — we're alive again.
        await db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$unset': {'stopReason': '', 'stopDetail': '', 'stoppedAt': ''}},
            upsert=True,
        )
        await self._save_state()
        await self._log('info', 'Bot starting…')

        if not await self.reader.load():
            self.stats['status'] = 'needs_login'
            self.pause_reason = 'No session — import cookies first.'
            self.paused = True
            await self._save_state()
            await self._save_stop_reason('needs_login', 'No IG session cookies found')
            await self._log('error', 'No session found — import cookies first')
            self.running = False
            return

        session = await load_session()
        self.sender = MessageSender(session)
        self.stats['status'] = 'preparing browser (one-time install if needed, can take ~60s)'
        await self._save_state()
        await self._log('info', 'Preparing browser — first-time Chromium install if needed')
        ok, err = await self.sender.start()
        if not ok:
            # Don't proceed if the sender failed — pause cleanly with the
            # actual error so the admin can act instead of seeing a parade
            # of "Send failed" entries for every inbox thread.
            self.stats['status'] = 'browser_failed'
            self.pause_reason = f'Browser failed to start. {err[:300]}'
            self.paused = True
            await self._save_state()
            await self._save_stop_reason('browser_failed', err[:200])
            await self._log('error', f'Browser failed: {err[:200]}')
            self.running = False
            try:
                await self.sender.close()
            except Exception:
                pass
            return
        await self._log('info', 'Browser sender ready')

        threads = await self.reader.get_inbox()
        if threads in ('rate_limited', 'session_expired', None):
            if threads == 'session_expired':
                self.stats['status'] = 'session_expired'
                self.pause_reason = 'Session expired — re-import cookies.'
                self.paused = True
                await self._save_state()
                await self._save_stop_reason('session_expired', 'IG returned 401/403 on first inbox read after start')
                await self._log('error', 'Session expired — re-import cookies')
                if self.sender:
                    await self.sender.close()
                self.running = False
                return
            await self._log('warn', f'Inbox check returned: {threads}')
        else:
            await self._log('info', f'Bot running — {len(threads)} threads in inbox')

        self.stats['status'] = 'running'
        await self._save_state()

        # Catch up on any threads that went unanswered while the bot was
        # offline. Bounded by `lastCatchupAt` so admins toggling Start/Stop
        # don't keep re-firing it. See `_catchup_missed_threads` for details.
        try:
            await self._catchup_missed_threads()
        except Exception as e:
            logger.exception('catchup error: %s', e)
            await self._log('warn', f'Catch-up sweep failed: {str(e)[:120]}')

        try:
            await self._loop()
            # Loop returned cleanly (e.g. session_expired exit path
            # already set pause_reason).
            await self._save_stop_reason(
                'session_expired' if self.pause_reason and 'session' in self.pause_reason.lower() else 'loop_exited',
                self.pause_reason or self.stats.get('status', ''),
            )
        except asyncio.CancelledError:
            # Container restart / explicit task.cancel() — the asyncio
            # task was killed (uvicorn reload, deploy, OOM, etc.). The
            # session is still valid; we just lost the in-process state.
            await self._save_stop_reason('process_died', 'asyncio task cancelled (likely container/uvicorn restart)')
            raise
        except Exception as e:
            # Uncaught exception that escaped the per-iteration try/except.
            logger.exception('Bot.start() crashed: %s', e)
            await self._save_stop_reason('crashed', f'{type(e).__name__}: {str(e)[:200]}')
        finally:
            self.running = False
            self.stats['status'] = 'stopped'
            await self._save_state()
            await self._log('info', 'Bot stopped')
            if self.sender:
                await self.sender.close()

    async def _catchup_missed_threads(self) -> None:
        """One-shot sweep at bot start: walk `ig_conversations` updated in
        the last 7 days where the conversation hasn't yet received the
        concierge closing handoff. Send the AI reply right away — bounded
        rate, in priority order.

        Per-conversation cooldown (`lastCatchupNudgeAt` = 24h) prevents
        spamming the same customer across repeated Start presses. There is
        no global sweep cooldown — every Start press is an explicit admin
        intent and should result in a fresh scan.
        """
        now_utc = datetime.now(timezone.utc)

        # ── IG-inbox-driven catchup (deep scan) ──
        # Previous version queried `db.ig_conversations` which only knew
        # about threads the bot had ALREADY processed. That was a huge
        # blind spot. Now we read the live IG inbox directly, paginating
        # through ~100 threads + the pending requests inbox, so old
        # threads buried below the top 20 (like Pooja Kundra's "Hi" from
        # yesterday) are still found.
        if not self.reader:
            await self._log('warn', 'Catch-up: inbox reader not ready yet, skipping')
            return
        threads = await self.reader.get_inbox_paginated(total=100)
        # ALSO scan pending requests — new (non-following) customers' first
        # DMs land there. Many "missed" messages are stuck in this folder.
        pending = await self.reader.get_pending_inbox(limit=50)
        if isinstance(pending, list) and pending:
            existing_ids = {t.get('thread_id') for t in threads}
            for p in pending:
                if p.get('thread_id') and p['thread_id'] not in existing_ids:
                    threads.append(p)
        if not threads:
            await self._log('warn', 'Catch-up: inbox empty or fetch failed, skipping')
            return
        await self._log('info', f'Catch-up: deep-scanned {len(threads)} threads (Primary + Pending)')

        # Sort newest-first so 30-min-old threads get replied to before
        # 6-hour-old threads (better UX for recent customers).
        try:
            threads.sort(key=lambda t: int(t.get('last_activity_at') or 0), reverse=True)
        except Exception:
            pass

        to_handle: list[dict] = []
        for thread in threads:
            thread_id = thread.get('thread_id') or ''
            if not thread_id:
                continue
            if await is_thread_closed(thread_id):
                continue
            customer_msg = await find_unreplied_customer_message(thread, self.reader.user_id)
            if not customer_msg:
                continue
            text = (customer_msg.get('text') or '').strip()
            if not text:
                continue

            # Per-conversation 24h catchup cooldown via ig_conversations doc
            # (best-effort — many catchup targets won't have a conversation
            # yet, in which case we proceed).
            users = thread.get('users') or []
            username = users[0].get('username') if users else 'unknown'
            conv = await db.ig_conversations.find_one(
                {'kind': 'live', 'threadId': thread_id},
                {'_id': 0, 'lastCatchupNudgeAt': 1},
            )
            if conv and conv.get('lastCatchupNudgeAt'):
                try:
                    last_nudge_dt = datetime.fromisoformat(conv['lastCatchupNudgeAt'].replace('Z', '+00:00'))
                    if (now_utc - last_nudge_dt) < timedelta(hours=24):
                        continue
                except ValueError:
                    pass

            # Decide whether to force-close — true when:
            #   1. bot's previous reply was a non-closing question
            #   2. bot's previous reply was >2h ago
            #   3. AND customer's latest message has NO useful info (no
            #      city / area / product mention). If they DID give us a
            #      city like "im from Ghaziabad", let the AI handle it
            #      normally — dumping a state-wide store directory in that
            #      case is awful UX (and was the Samaira Agarwal bug).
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
                'id': (conv or {}).get('id'),  # might be None if no conv yet
            })

        if not to_handle:
            await db.ig_config.update_one(
                {'_id': 'bot_state'},
                {'$set': {'lastCatchupAt': now_utc.isoformat()}},
                upsert=True,
            )
            await self._log('info', 'Catch-up: nothing to do (no missed threads in last 7 days)')
            return

        await self._log('info', f'Catch-up: replying to {len(to_handle)} missed thread(s) from the last 7 days')
        self.stats['status'] = f'catch-up: 0/{len(to_handle)} missed threads'
        await self._save_state()

        handled = 0
        for idx, item in enumerate(to_handle, start=1):
            if not self.running:
                break
            thread_id = item['threadId']
            username = item.get('username') or 'unknown'
            last_incoming = item.get('customerText', '')
            force_close = bool(item.get('_forceClose'))

            # Build a short conversation_history from our DB (best-effort).
            # The IG-inbox catchup path doesn't always have a stored
            # `ig_conversations` doc yet, so we synthesize a minimal one
            # from `ig_thread_replies` and the current customer message.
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

            label = '[CATCHUP-FORCE]' if force_close else '[CATCHUP]'
            self.stats['status'] = f'catch-up: {idx}/{len(to_handle)} → @{username}{" (force-close)" if force_close else ""}'
            await self._save_state()

            # ── Per-thread guard so live loop / reply-all / manual don't
            #    double-send to this same thread while we're working it.
            async with _thread_send_guard(thread_id, 'startup-catchup') as guard:
                if not guard.entered:
                    continue

                reply_start = time.time()
                reply = await generate_reply(
                    last_incoming,
                    conversation_history=history,
                    customer_name=username,
                    force_close=force_close,
                )
                success = await _send_reply_with_msgs(self.sender, thread_id, reply)
                response_ms = int((time.time() - reply_start) * 1000)
                if success:
                    handled += 1
                    self.replies_this_hour += 1
                    self.stats['totalReplied'] += 1
                    await self._save_state()
                    await self._log('replied', f'{label} Replied @{username} ({reply["source"]}): {reply["response"][:60]}')
                    await self._log_thread_reply(thread_id, username, last_incoming, reply['response'], reply['source'])
                    await self._persist_message_and_conversation(thread_id, username, last_incoming, reply, response_ms)
                    # Stamp the conversation so catch-up won't re-nudge within
                    # 24h. _persist_message_and_conversation just created/upserted
                    # the conv doc for us — find it by threadId to be robust.
                    await db.ig_conversations.update_one(
                        {'kind': 'live', 'threadId': thread_id},
                        {'$set': {'lastCatchupNudgeAt': datetime.now(timezone.utc).isoformat()}},
                    )
                    # Short cooldown between catch-up sends — fast enough to clear
                    # a backlog but staggered enough to avoid IG rate-limit flags.
                    await asyncio.sleep(random.uniform(5, 12))
                else:
                    self.stats['errors'] += 1
                    await self._save_state()
                    await self._log('error', f'{label} Send failed @{username}')

        await db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {'lastCatchupAt': now_utc.isoformat()}},
            upsert=True,
        )
        await self._log('info', f'Catch-up complete: replied to {handled}/{len(to_handle)} missed thread(s)')

    async def _loop(self) -> None:
        while self.running:
            try:
                # Run auto-recovery FIRST so we react to recent error
                # clusters before doing another inbox poll that might add
                # to the pile. Decision functions are idempotent + bounded
                # by 30-min per-action cooldowns.
                await _auto_recovery_tick(self)

                if self.paused:
                    # Auto-recovery may have paused us (e.g. IG challenge);
                    # back off and re-check periodically. Admin will Stop +
                    # fix the underlying issue + Start again.
                    self.stats['status'] = f'paused: {self.pause_reason or "manual"}'
                    await self._save_state()
                    await asyncio.sleep(300)
                    continue

                settings = await get_settings()
                if not is_active(settings):
                    self.stats['status'] = 'sleeping (outside active hours)'
                    await self._save_state()
                    await asyncio.sleep(random.randint(600, 900))
                    continue

                if time.time() - self.hour_start > 3600:
                    self.replies_this_hour = 0
                    self.hour_start = time.time()

                if self.replies_this_hour >= settings['maxRepliesPerHour']:
                    self.stats['status'] = 'hourly limit reached'
                    await self._save_state()
                    await asyncio.sleep(random.randint(180, 360))
                    continue

                self.stats['status'] = 'checking inbox'
                self.stats['lastPoll'] = now_ist().isoformat()
                await self._save_state()

                threads = await self.reader.get_inbox()
                if threads == 'rate_limited':
                    self.stats['status'] = 'rate limited (waiting 10 min)'
                    await self._save_state()
                    await asyncio.sleep(600)
                    continue
                if threads == 'session_expired':
                    self.pause_reason = 'Session expired — re-import cookies.'
                    self.stats['status'] = 'session_expired'
                    await self._save_state()
                    self.running = False
                    return
                if threads is None:
                    self.stats['errors'] += 1
                    await asyncio.sleep(120)
                    continue

                try:
                    threads.sort(key=lambda t: int(t.get('last_activity_at') or 0), reverse=True)
                except Exception:
                    pass

                for thread in threads:
                    if not self.running:
                        break
                    users = thread.get('users') or []
                    username = users[0].get('username', 'unknown') if users else 'unknown'
                    thread_id = thread.get('thread_id', '')

                    # Authoritative unreplied-message detection. Replaces
                    # the brittle `last_permanent_item.user_id` check that
                    # broke on IG's "Quick Reply" auto-welcome (which sends
                    # from our account, falsely flagging the thread as
                    # already-answered).
                    customer_msg = await find_unreplied_customer_message(thread, self.reader.user_id)
                    if not customer_msg:
                        continue
                    text = (customer_msg.get('text') or '').strip()
                    if not text:
                        continue

                    # ── Acquire per-thread send guard so no other path
                    #    (catch-up / reply-all / manual / etc.) can also
                    #    send to this same thread concurrently.
                    async with _thread_send_guard(thread_id, 'live-loop') as guard:
                        if not guard.entered:
                            continue

                        self.stats['totalChecked'] += 1

                        # ── Active-conversation acceleration ──────────────────
                        # If the bot has NOT yet delivered the store + manager
                        # handoff for this thread, we treat it as "open" and use
                        # a snappy 2-5s delay regardless of priority. Customers
                        # keep typing while waiting — we want to close the loop
                        # with store details ASAP. Once the bot has sent the
                        # closing reply (Maps + WhatsApp), normal pacing resumes.
                        closed = await is_thread_closed(thread_id)
                        if not closed:
                            delay = random.uniform(
                                settings['activeFastDelayMin'],
                                settings['activeFastDelayMax'],
                            )
                            accel = ' ⚡ accelerated'
                        else:
                            priority = classify_priority(text)
                            delay = reply_delay(priority, settings)
                            if is_wind_down(settings):
                                delay += random.uniform(60, 180)
                            if random.random() < 0.03:
                                await asyncio.sleep(random.randint(300, 900))
                            accel = ''

                        remaining = int(delay)
                        while remaining > 0 and self.running:
                            self.stats['status'] = f'replying to @{username} in {remaining}s{accel}'
                            await self._save_state()
                            step = min(2, remaining)
                            await asyncio.sleep(step)
                            remaining -= step

                        # ── Build conversation_history from IG thread items.
                        # IG's `items` are newest-first; we want chronological
                        # order for the LLM/matcher. Take the most recent 8 text
                        # items so `_pick_best_store` can see "Main meerut hu"
                        # even when the customer's LATEST message is just
                        # "Career ki ac chahiye" (no city). Without this, the
                        # bot replies city-blind and asks "kaunsi city me ho"
                        # again — the exact bug screenshot reported 26 May.
                        live_history: list[dict] = []
                        items = (thread.get('items') or [])[:8]
                        for it in items:
                            if it.get('item_type') != 'text':
                                continue
                            txt = (it.get('text') or '').strip()
                            if not txt:
                                continue
                            role = 'bot' if str(it.get('user_id') or '') == str(self.reader.user_id) else 'user'
                            live_history.append({'role': role, 'text': txt})
                        live_history.reverse()

                        reply_start = time.time()
                        # When the thread has ALREADY received the concierge
                        # handoff (closed=True), we short-circuit the AI to
                        # avoid the "kaunsi city me ho" re-ask that confused
                        # customers in prod. Send ONE warm re-ack pointing the
                        # customer back to the manager — only the FIRST follow-
                        # up after a handoff gets re-acked; subsequent customer
                        # messages stay silent (manager is in the loop now).
                        if closed:
                            already_reacked = False
                            doc = await db.ig_thread_replies.find_one(
                                {'threadId': thread_id}, {'_id': 0, 'replies': 1},
                            )
                            for r in (doc or {}).get('replies', []):
                                if r.get('source') == 'handoff_reack':
                                    already_reacked = True
                                    break
                            if already_reacked:
                                self.stats['status'] = f'silent — handoff complete @{username}'
                                await self._save_state()
                                await self._log(
                                    'info',
                                    f'[HANDOFF-SILENT] @{username} sent follow-up after handoff already re-acked — staying silent (manager owns this thread now)',
                                )
                                # Still log a no-op thread_reply so the live-
                                # loop doesn't keep firing on the same msg
                                await self._log_thread_reply(
                                    thread_id, username, text,
                                    '(silent — handoff already delivered + re-acked)',
                                    'handoff_silent',
                                )
                                continue
                            from services.bot_rule_engine import _build_handoff_reack_reply
                            reply = await _build_handoff_reack_reply(
                                text, conversation_history=live_history,
                                customer_name=username,
                            )
                        else:
                            reply = await generate_reply(
                                text,
                                conversation_history=live_history,
                                customer_name=username,
                            )
                        self.stats['status'] = f'sending to @{username}…'
                        await self._save_state()
                        success = await _send_reply_with_msgs(self.sender, thread_id, reply)
                        response_ms = int((time.time() - reply_start) * 1000)
                        if success:
                            self.replies_this_hour += 1
                            self.stats['totalReplied'] += 1
                            self.stats['status'] = f'sent to @{username} ✓'
                            await self._save_state()
                            await self._log('replied', f'Replied @{username} ({reply["source"]}): {reply["response"][:60]}')
                            await self._log_thread_reply(thread_id, username, text, reply['response'], reply['source'])
                            await self._persist_message_and_conversation(thread_id, username, text, reply, response_ms)
                            await asyncio.sleep(random.uniform(8, 15))
                        else:
                            self.stats['errors'] += 1
                            self.stats['status'] = f'send failed @{username}'
                            await self._save_state()
                            await self._log('error', f'Send failed @{username}')

                interval = random.randint(settings['pollMin'], settings['pollMax'])
                self.stats['status'] = f'next check in {interval}s'
                await self._save_state()
                await asyncio.sleep(interval)
            except Exception as e:
                logger.exception('Loop error: %s', e)
                self.stats['errors'] += 1
                self.stats['status'] = f'error: {str(e)[:80]}'
                await self._save_state()
                await asyncio.sleep(60)

    async def stop(self) -> None:
        self.running = False
        self.stats['status'] = 'stopping'
        await self._save_state()
        await self._save_stop_reason('manual', 'Admin clicked Stop')
        if self.sender:
            await self.sender.close()
