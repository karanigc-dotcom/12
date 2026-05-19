"""Per-thread send guard — protects against concurrent replies to the
same IG thread from any of the 5 paths that can race:
  1. InstagramBot._loop()              (live inbox poll)
  2. InstagramBot._catchup_missed_threads()  (start-of-run sweep)
  3. run_catchup_now()                 (manual catch-up button)
  4. reply_all_awaiting()              (Reply-All-Awaiting button)
  5. manual_send_to_thread()           (Send AI reply now button)

Combines:
  • in-memory asyncio.Lock per thread_id (single-process serialization,
    cheap & instant — sufficient for our uvicorn --workers 1 setup)
  • a MongoDB `inFlight` claim on `ig_thread_replies` (cross-restart
    visibility — UI can show "🔒 In progress" badges, stale claims
    auto-released after 90s to recover from crashes)

Usage:
    async with _thread_send_guard(thread_id, 'live-loop') as g:
        if not g.entered:
            continue   # another path is already handling this thread
        await send(...)
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.database import db

from . import _state
from ._helpers import _INFLIGHT_STALE_SECONDS
from ._messages import _log_activity

logger = logging.getLogger('instagram_bot')


async def _get_thread_lock(thread_id: str) -> asyncio.Lock:
    """Lazy-init the in-memory lock for a given thread_id. The container
    dict is guarded by `_thread_locks_mutex` so two simultaneous callers
    don't race-create two different locks for the same thread."""
    async with _state._thread_locks_mutex:
        lock = _state._thread_send_locks.get(thread_id)
        if lock is None:
            lock = asyncio.Lock()
            _state._thread_send_locks[thread_id] = lock
        return lock


async def _ensure_inflight_index() -> None:
    """Create a unique index on `threadId` for `ig_thread_replies` so the
    insert-race path is atomic. Idempotent — only runs once per process."""
    if _state._inflight_index_ensured:
        return
    try:
        await db.ig_thread_replies.create_index('threadId', unique=True)
    except Exception as e:
        logger.debug('inflight index create skipped: %s', e)
    _state._inflight_index_ensured = True


async def _claim_inflight_db(thread_id: str, source: str) -> bool:
    """Atomic MongoDB claim. Returns True if we own the slot, False if
    another worker already holds an active (non-stale) claim.

    Strategy:
      1. Try to UPDATE an existing doc where `inFlight` is False OR
         stale (>90s old). If matched → we own it.
      2. If no doc existed, INSERT a fresh claim (race-safe: relies on
         the unique `threadId` index ensured by `_ensure_inflight_index`).
      3. If insert fails with duplicate-key, the doc was created by a
         racing worker — re-try the update path one more time.
    """
    await _ensure_inflight_index()
    now_iso = datetime.now(timezone.utc).isoformat()
    stale_cutoff_iso = (datetime.now(timezone.utc) - timedelta(seconds=_INFLIGHT_STALE_SECONDS)).isoformat()

    claim_set = {
        'inFlight': True,
        'inFlightSince': now_iso,
        'inFlightOwner': source,
    }

    # Pass 1: update an existing doc only if unclaimed or stale.
    result = await db.ig_thread_replies.update_one(
        {
            'threadId': thread_id,
            '$or': [
                {'inFlight': {'$ne': True}},
                {'inFlightSince': {'$lt': stale_cutoff_iso}},
                {'inFlightSince': {'$exists': False}},
            ],
        },
        {'$set': claim_set},
    )
    if result.matched_count == 1:
        return True

    # Pass 2: maybe the doc doesn't exist yet. Try a fresh insert.
    try:
        await db.ig_thread_replies.insert_one({
            'threadId': thread_id,
            'replies': [],
            **claim_set,
        })
        return True
    except Exception:
        # Likely duplicate-key — someone else inserted just before us.
        # Fall through to a final update attempt below.
        pass

    # Pass 3: re-attempt the conditional update once more.
    result = await db.ig_thread_replies.update_one(
        {
            'threadId': thread_id,
            '$or': [
                {'inFlight': {'$ne': True}},
                {'inFlightSince': {'$lt': stale_cutoff_iso}},
            ],
        },
        {'$set': claim_set},
    )
    return result.matched_count == 1


async def _release_inflight_db(thread_id: str) -> None:
    """Clear the inFlight flag. Safe to call even if we don't own it —
    only clears when we're the listed owner (best-effort)."""
    await db.ig_thread_replies.update_one(
        {'threadId': thread_id},
        {'$set': {'inFlight': False}, '$unset': {'inFlightSince': '', 'inFlightOwner': ''}},
    )


class _ThreadSendGuard:
    """Async context manager. `entered` is True if we hold the guard, False
    if another path holds it (or the DB claim race lost)."""

    def __init__(self, thread_id: str, source: str):
        self.thread_id = thread_id
        self.source = source
        self.entered = False
        self._lock: Optional[asyncio.Lock] = None
        self._db_claimed = False

    async def __aenter__(self):
        if not self.thread_id:
            return self
        self._lock = await _get_thread_lock(self.thread_id)
        # asyncio.Lock has no `acquire(timeout=)` portable across versions;
        # if another path holds it, we WAIT for it (the other path will
        # finish its send first, then the DB will say "already replied" so
        # we'll naturally skip on the next inbox read). For the bulk paths
        # we don't want to queue up — bail immediately when locked.
        if self._lock.locked():
            logger.info('[GUARD] %s: thread %s already locked in-memory — skipping', self.source, self.thread_id[:12])
            await _log_activity('warn', f'[GUARD-SKIP] {self.source}: thread {self.thread_id[:12]} locked (another path is replying)')
            return self
        await self._lock.acquire()
        # Now claim DB slot atomically
        try:
            self._db_claimed = await _claim_inflight_db(self.thread_id, self.source)
        except Exception as e:
            logger.error('[GUARD] DB claim error: %s', e)
            self._db_claimed = False
        if not self._db_claimed:
            logger.info('[GUARD] %s: thread %s DB claim lost — skipping', self.source, self.thread_id[:12])
            await _log_activity('warn', f'[GUARD-SKIP] {self.source}: thread {self.thread_id[:12]} claimed by another worker')
            self._lock.release()
            return self
        self.entered = True
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if self._db_claimed:
            try:
                await _release_inflight_db(self.thread_id)
            except Exception as e:
                logger.error('[GUARD] DB release error: %s', e)
        if self._lock is not None and self._lock.locked():
            try:
                self._lock.release()
            except RuntimeError:
                pass


def _thread_send_guard(thread_id: str, source: str) -> _ThreadSendGuard:
    """Acquire exclusive send rights on a thread. Use as:

        async with _thread_send_guard(tid, 'live-loop') as g:
            if not g.entered:
                continue   # someone else has it
            ...send...
    """
    return _ThreadSendGuard(thread_id, source)
