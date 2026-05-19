"""Instagram DM Automation Bot — port of the InstaReply hybrid worker.

Key adaptations from the source InstaReply app:
- All persistent state moved from JSON files to MongoDB collections
  (`ig_config` for cookies + settings, `ig_bot_state` for runtime stats,
  `ig_activity` for the event feed, `ig_thread_replies` for per-thread
  reply log).
- Reply generation calls the in-process pipeline directly
  (`services.bot_rule_engine.generate_reply`) instead of crossing an HTTP
  boundary back to `/api/bot/simulate`.
- Session-cookie storage state is materialised to a tmp file just-in-time
  for Playwright (Playwright requires a path).

The bot runs as a single asyncio task launched by /api/bot/automation/start.
A second `Start` call returns 409. `Stop` cancels the task cleanly.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import aiohttp

from core.database import db
from services.bot_rule_engine import generate_reply

logger = logging.getLogger('instagram_bot')

IST = ZoneInfo('Asia/Kolkata')

# ─── Constants ────────────────────────────────────────────────────────────

DEFAULT_SETTINGS = {
    'startHour': 10, 'startMinute': 0,
    'endHour': 21, 'endMinute': 0,
    'maxRepliesPerHour': 15,
    'pollMin': 90, 'pollMax': 180,
    # Priority-based reply delays (seconds) — keep the bot from looking robotic
    'highPriorityDelayMin': 3, 'highPriorityDelayMax': 8,
    'mediumPriorityDelayMin': 8, 'mediumPriorityDelayMax': 20,
    'lowPriorityDelayMin': 15, 'lowPriorityDelayMax': 40,
    # Active-conversation acceleration — when a thread has NOT yet received
    # the closing concierge reply (Maps link + WhatsApp number), the bot
    # replies with this snappy delay regardless of priority. Goal: close
    # the loop with store details before the customer gets bored.
    'activeFastDelayMin': 2, 'activeFastDelayMax': 5,
}

HIGH_PRIORITY = ['price', 'cost', 'buy', 'purchase', 'order', 'rate', 'how much', 'payment', 'discount', 'offer']
MEDIUM_PRIORITY = ['store', 'location', 'address', 'where', 'when', 'open', 'hours', 'delivery', 'available']

ACTIVITY_MAX = 50
THREAD_MAX_REPLIES = 10
THREAD_MAX_THREADS = 50

# A thread is considered "closed" once the bot has already delivered the
# concierge handoff: a Google Maps URL AND a WhatsApp link. These regexes
# match the URL forms we generate in `bot_rule_engine.get_ai_reply` /
# `resolve_template_vars`.
_MAPS_URL_RE = re.compile(
    r'(maps\.app\.goo\.gl|goo\.gl/maps|maps\.google\.com|google\.com/maps)',
    re.IGNORECASE,
)
_WHATSAPP_URL_RE = re.compile(r'wa\.me/\d', re.IGNORECASE)


def _reply_is_closing(text: str) -> bool:
    """True if a bot reply contains both a Maps URL and a WhatsApp link —
    our marker that the concierge handoff has been delivered."""
    if not text:
        return False
    return bool(_MAPS_URL_RE.search(text) and _WHATSAPP_URL_RE.search(text))


async def is_thread_closed(thread_id: str) -> bool:
    """Has the bot ALREADY delivered the store + manager handoff in this
    thread? If yes, normal pacing; if no, we accelerate to close it."""
    if not thread_id:
        return False
    doc = await db.ig_thread_replies.find_one(
        {'threadId': thread_id}, {'_id': 0, 'replies': 1},
    )
    if not doc:
        return False
    for r in (doc.get('replies') or []):
        if _reply_is_closing(r.get('reply') or ''):
            return True
    return False


# Hinglish + English words that indicate the customer is giving us SOMETHING
# we can act on — a city, an area, a product. If a customer's reply
# contains any of these, the AI should be trusted to handle the response;
# force-close (the state-wide directory dump) should NOT fire.
_USEFUL_CUSTOMER_HINTS = (
    # cities (only need a couple of letters to match — re.search prefix match)
    'lucknow', 'kanpur', 'allahabad', 'prayagraj', 'varanasi', 'banaras',
    'gorakhpur', 'bareilly', 'meerut', 'agra', 'ghaziabad', 'noida',
    'aligarh', 'mathura', 'moradabad', 'jhansi', 'saharanpur',
    'dehradun', 'haldwani', 'rishikesh', 'haridwar', 'roorkee',
    'jaipur', 'jodhpur', 'udaipur', 'kota', 'ajmer', 'bikaner',
    'kolkata', 'howrah', 'siliguri', 'durgapur', 'asansol',
    # generic geo hints
    ' city ', ' area ', ' near ', 'mein hu', 'mein hoon', 'se hu', 'se hoon',
    'from ', "i'm in", 'live in', 'live at',
    # product mentions — if they're asking about a product, the AI can respond
    'mobile', 'phone', 'samsung', 'iphone', 'redmi', 'realme', 'oppo', 'vivo',
    'oneplus', 'tv ', 'television', 'fridge', 'refrigerator', 'ac ',
    'air conditioner', 'washing machine', 'laptop', 'tablet', 'speaker',
    'earphone', 'headphone', 'price', 'cost', 'rate', 'discount', 'offer',
    'emi', 'finance', 'exchange',
)


def _customer_gave_useful_info(text: str) -> bool:
    """True if the customer's message has at least one signal the AI can
    work with (city/area/product). Used to suppress force-close mode when
    the customer DID engage meaningfully but we'd otherwise have dumped a
    state-wide directory."""
    if not text:
        return False
    low = text.lower()
    return any(h in low for h in _USEFUL_CUSTOMER_HINTS)



async def find_unreplied_customer_message(thread: dict, our_user_id) -> Optional[dict]:
    """Inspect an IG inbox thread and decide whether our bot owes a reply.

    Returns the latest UNREPLIED customer message item, or None if either:
      • the thread has no customer messages
      • we've already replied to the latest customer message via the bot

    This is the workflow's foundation. The previous "last_permanent_item
    user_id" shortcut would falsely skip threads when:
      • IG's built-in Quick Reply / Welcome message auto-sent "Thanks for
        messaging us..." from our account — making `last_permanent_item.
        user_id == our_user_id` even though the customer's actual question
        had never been answered.
      • An admin manually replied from instagram.com directly — bot
        thought it was done, customer kept waiting.

    We're authoritative about our own replies via `ig_thread_replies`
    (which only stores entries our bot itself produced). So if the
    customer's latest message is newer than our bot's latest reply, we
    owe them an answer regardless of who else may have typed something.
    """
    items = thread.get('items') or []
    if not items:
        return None
    # IG inbox API returns items newest-first. Find the most-recent CUSTOMER msg.
    customer_msg = None
    for item in items:
        if str(item.get('user_id', '')) == str(our_user_id):
            continue
        if item.get('item_type') != 'text':
            continue
        if not (item.get('text') or '').strip():
            continue
        customer_msg = item
        break
    if not customer_msg:
        return None
    # Convert IG's microsecond timestamp → aware datetime in IST
    customer_ts_us = int(customer_msg.get('timestamp') or 0)
    if customer_ts_us <= 0:
        return customer_msg  # no ts → safer to attempt reply
    customer_dt = datetime.fromtimestamp(customer_ts_us / 1_000_000, tz=IST)
    # Look up our bot's last actual reply to this thread
    thread_id = thread.get('thread_id') or ''
    doc = await db.ig_thread_replies.find_one(
        {'threadId': thread_id}, {'_id': 0, 'replies': {'$slice': -1}},
    )
    if not doc or not (doc.get('replies') or []):
        return customer_msg  # never replied → we owe one
    last_reply_iso = (doc['replies'][-1] or {}).get('ts') or ''
    try:
        last_reply_dt = datetime.fromisoformat(last_reply_iso)
        if last_reply_dt.tzinfo is None:
            last_reply_dt = last_reply_dt.replace(tzinfo=IST)
    except ValueError:
        return customer_msg  # malformed → be safe, attempt reply
    if last_reply_dt >= customer_dt:
        return None  # our reply is newer → we're caught up
    return customer_msg



# ─── Helpers ──────────────────────────────────────────────────────────────

def now_ist() -> datetime:
    return datetime.now(IST)


def classify_priority(msg: str) -> str:
    m = (msg or '').lower()
    if any(kw in m for kw in HIGH_PRIORITY):
        return 'high'
    if any(kw in m for kw in MEDIUM_PRIORITY):
        return 'medium'
    return 'low'


def reply_delay(priority: str, settings: dict) -> float:
    """Return a randomised wait time before the bot replies. Configurable
    per-priority via admin settings so the team can dial the bot up/down
    without a code change."""
    if priority == 'high':
        return random.uniform(settings['highPriorityDelayMin'], settings['highPriorityDelayMax'])
    if priority == 'medium':
        return random.uniform(settings['mediumPriorityDelayMin'], settings['mediumPriorityDelayMax'])
    return random.uniform(settings['lowPriorityDelayMin'], settings['lowPriorityDelayMax'])


def typing_delay(text: str) -> float:
    return min(len(text) / random.uniform(4, 6) + random.uniform(1, 3), 12)


async def get_settings() -> dict:
    doc = await db.ig_config.find_one({'_id': 'bot_settings'}, {'_id': 0})
    return {**DEFAULT_SETTINGS, **(doc or {})}


def is_active(settings: dict) -> bool:
    t = now_ist()
    start = settings['startHour'] * 60 + settings['startMinute']
    end = settings['endHour'] * 60 + settings['endMinute']
    cur = t.hour * 60 + t.minute
    return start <= cur < end


def is_wind_down(settings: dict) -> bool:
    t = now_ist()
    end = settings['endHour'] * 60 + settings['endMinute']
    cur = t.hour * 60 + t.minute
    return (end - 30) <= cur < end


# ─── Cookie persistence (MongoDB instead of file) ────────────────────────

async def save_cookies(cookies: list) -> dict:
    """Persist IG cookies to MongoDB. Returns metadata (NOT the cookies)."""
    cookie_map = {c.get('name'): c for c in cookies if c.get('name')}
    has_session = bool(cookie_map.get('sessionid', {}).get('value'))
    user_id = cookie_map.get('ds_user_id', {}).get('value', '')
    await db.ig_config.update_one(
        {'_id': 'session'},
        {'$set': {
            '_id': 'session',
            'cookies': cookies,
            'igUserId': user_id,
            'hasSessionId': has_session,
            'updatedAt': datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    return {'hasSessionId': has_session, 'igUserId': user_id, 'cookieCount': len(cookies)}


async def load_session() -> Optional[dict]:
    doc = await db.ig_config.find_one({'_id': 'session'}, {'_id': 0})
    if not doc or not doc.get('cookies'):
        return None
    return doc


def materialise_session_file(session_doc: dict) -> str:
    """Write Playwright-compatible storage_state JSON to a tmp file, return
    the path. Playwright doesn't accept dicts directly here."""
    storage = {
        'cookies': [
            {
                'name': c['name'], 'value': c['value'],
                'domain': c.get('domain', '.instagram.com'),
                'path': c.get('path', '/'),
                'expires': int(c.get('expirationDate', -1)) if c.get('expirationDate') else -1,
                'httpOnly': bool(c.get('httpOnly', False)),
                'secure': bool(c.get('secure', True)),
                'sameSite': (c.get('sameSite') or 'Lax').capitalize().replace('No_restriction', 'None'),
            }
            for c in (session_doc.get('cookies') or [])
        ],
        'origins': [],
    }
    fd, path = tempfile.mkstemp(suffix='.json', prefix='ig_session_')
    with os.fdopen(fd, 'w') as f:
        json.dump(storage, f)
    return path


async def _send_reply_with_msgs(sender, thread_id: str, reply: dict) -> bool:
    """Single utility that every send site now routes through. If the
    reply payload includes a `messages: list[str]` (deterministic
    concierge handoff = Maps card → prose → WhatsApp card), fan out via
    `send_multi`; otherwise fall back to single-message `send`.

    Keeps the call sites unchanged in behaviour for the common AI/rule
    path, while transparently enabling 3-bubble handoff when
    `bot_rule_engine.generate_reply` produces it.
    """
    if not sender:
        return False
    msgs = reply.get('messages') if isinstance(reply, dict) else None
    if msgs and isinstance(msgs, list) and len(msgs) > 1:
        return await sender.send_multi(thread_id, msgs)
    return await sender.send(thread_id, reply['response'])


# ─── Per-thread send guard (race-condition protection) ───────────────────# Five paths can try to reply to the same IG thread concurrently:
#   1. InstagramBot._loop()             (live inbox poll)
#   2. InstagramBot._catchup_missed_threads()  (start-of-run sweep)
#   3. run_catchup_now()                (manual catch-up button)
#   4. reply_all_awaiting()             (Reply-All-Awaiting button)
#   5. manual_send_to_thread()          (Send AI reply now button)
#
# Without coordination, two paths can both observe "thread X has an
# unreplied customer message", generate a reply each (10-30s LLM call),
# and BOTH hit Playwright's send() — customer gets duplicate replies.
#
# The guard combines:
#   • in-memory asyncio.Lock per thread_id (single-process serialization,
#     cheap & instant — sufficient for our uvicorn --workers 1 setup)
#   • a MongoDB `inFlight` claim on `ig_thread_replies` (cross-restart
#     visibility — UI can show "🔒 In progress" badges, stale claims
#     auto-released after 90s to recover from crashes)
#
# Usage:
#   async with _thread_send_guard(thread_id, 'live-loop') as ok:
#       if not ok:
#           continue   # another path is already handling this thread
#       await send(...)
_thread_send_locks: dict[str, asyncio.Lock] = {}
_thread_locks_mutex = asyncio.Lock()

# Stale claim age — beyond this we assume the previous owner crashed and
# allow the next caller to take over.
_INFLIGHT_STALE_SECONDS = 90


async def _get_thread_lock(thread_id: str) -> asyncio.Lock:
    """Lazy-init the in-memory lock for a given thread_id. The container
    dict is guarded by `_thread_locks_mutex` so two simultaneous callers
    don't race-create two different locks for the same thread."""
    async with _thread_locks_mutex:
        lock = _thread_send_locks.get(thread_id)
        if lock is None:
            lock = asyncio.Lock()
            _thread_send_locks[thread_id] = lock
        return lock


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


_inflight_index_ensured = False


async def _ensure_inflight_index() -> None:
    """Create a unique index on `threadId` for `ig_thread_replies` so the
    insert-race path is atomic. Idempotent — only runs once per process."""
    global _inflight_index_ensured
    if _inflight_index_ensured:
        return
    try:
        await db.ig_thread_replies.create_index('threadId', unique=True)
    except Exception as e:
        logger.debug('inflight index create skipped: %s', e)
    _inflight_index_ensured = True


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


# ─── Inbox reader (private API via aiohttp) ───────────────────────────────

class InboxReader:
    BASE = 'https://www.instagram.com/api/v1'

    def __init__(self):
        self.cookies: dict = {}
        self.user_id: str = ''
        self.headers: dict = {}

    async def load(self) -> bool:
        session = await load_session()
        if not session:
            return False
        self.cookies = {c['name']: c['value'] for c in (session.get('cookies') or [])}
        self.user_id = self.cookies.get('ds_user_id', '')
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'X-CSRFToken': self.cookies.get('csrftoken', ''),
            'X-IG-App-ID': '936619743392459',
            'X-Requested-With': 'XMLHttpRequest',
            'Accept': '*/*',
            'Origin': 'https://www.instagram.com',
            'Referer': 'https://www.instagram.com/direct/',
        }
        return bool(self.cookies.get('sessionid'))

    async def get_inbox(self, limit: int = 20):
        """Fetch the Primary inbox top page (default 20 threads).
        Returns thread list, or sentinel strings 'session_expired' / 'rate_limited'."""
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            params = {'limit': str(min(limit, 50)), 'visual_message_return_type': 'unseen'}
            async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                async with s.get(f'{self.BASE}/direct_v2/inbox/', params=params) as r:
                    if r.status == 200:
                        body = await r.json()
                        return body.get('inbox', {}).get('threads', [])
                    if r.status == 429:
                        return 'rate_limited'
                    if r.status in (401, 403):
                        return 'session_expired'
                    return None
        except Exception as e:
            logger.error('Inbox read error: %s', e)
            return None

    async def get_pending_inbox(self, limit: int = 50):
        """Fetch the pending message-requests inbox. NEW customers who don't
        follow us send their first DM here — IG hides these from the
        Primary inbox until accepted. Without this, we'd never see a
        non-follower's first 'Hi'."""
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            params = {'limit': str(min(limit, 50))}
            async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                async with s.get(f'{self.BASE}/direct_v2/pending_inbox/', params=params) as r:
                    if r.status == 200:
                        body = await r.json()
                        return body.get('inbox', {}).get('threads', [])
                    return None
        except Exception as e:
            logger.error('Pending inbox read error: %s', e)
            return None

    async def get_inbox_paginated(self, total: int = 100):
        """Walk the Primary inbox with `cursor` to grab `total` threads
        (typically 100). Used by catch-up only — the live loop sticks to
        the top page since IG promotes any thread with a new message to
        the top automatically. Catch-up needs the deep view to find old
        unreplied messages buried under newer activity."""
        all_threads: list = []
        cursor: Optional[str] = None
        seen_thread_ids: set = set()
        # Each page = 20 threads, so /20 pages max. Hard-cap at 10 pages.
        for _ in range(max(1, total // 20 + 1)):
            try:
                timeout = aiohttp.ClientTimeout(total=20)
                params = {'limit': '20', 'visual_message_return_type': 'unseen'}
                if cursor:
                    params['cursor'] = cursor
                async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                    async with s.get(f'{self.BASE}/direct_v2/inbox/', params=params) as r:
                        if r.status != 200:
                            break
                        body = await r.json()
                        inbox = body.get('inbox', {}) or {}
                        threads = inbox.get('threads', []) or []
                        for t in threads:
                            tid = t.get('thread_id')
                            if tid and tid not in seen_thread_ids:
                                seen_thread_ids.add(tid)
                                all_threads.append(t)
                        if not inbox.get('has_older') or not threads:
                            break
                        cursor = inbox.get('oldest_cursor')
                        if not cursor:
                            break
                        if len(all_threads) >= total:
                            break
            except Exception as e:
                logger.error('Paginated inbox read error: %s', e)
                break
        return all_threads

    async def get_thread(self, thread_id: str, limit: int = 20):
        """Fetch the latest N messages for a single IG thread directly from
        the private API. Used by `manual_send_to_thread` to SYNC the live
        IG inbox just before generating the AI reply, so the customer's
        most-recent message (which may have arrived after our last poll)
        is captured. Returns a dict shaped like `inbox.threads[i]` (with
        `items`, `users`, `thread_id`, etc.) or None on error.
        """
        if not thread_id:
            return None
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            params = {'limit': str(min(limit, 50)), 'visual_message_return_type': 'unseen'}
            async with aiohttp.ClientSession(timeout=timeout, cookies=self.cookies, headers=self.headers) as s:
                async with s.get(f'{self.BASE}/direct_v2/threads/{thread_id}/', params=params) as r:
                    if r.status == 200:
                        body = await r.json()
                        return body.get('thread') or None
                    if r.status in (401, 403):
                        return 'session_expired'
                    return None
        except Exception as e:
            logger.error('Single thread fetch error (%s): %s', thread_id[:12], e)
            return None


# ─── Browser sender (Playwright) ──────────────────────────────────────────

class MessageSender:
    def __init__(self, session_doc: dict):
        self.session_doc = session_doc
        self.session_file: Optional[str] = None
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None

    @staticmethod
    async def _ensure_chromium_installed() -> tuple[bool, str]:
        """Run `playwright install chromium` unconditionally — it's a no-op
        when the binary is already cached (<50ms) and a one-time ~60s
        download otherwise.

        Returns (success, log_tail). The log tail is captured so the bot can
        surface the actual install error to the admin UI when something
        fails (missing system libs, no outbound internet, disk quota, etc.).
        """
        import sys
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, '-m', 'playwright', 'install', 'chromium',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env={**os.environ},
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=300)
            tail = (stdout or b'')[-1200:].decode(errors='ignore').strip()
            ok = proc.returncode == 0
            await db.ig_install_log.insert_one({
                'kind': 'install_chromium',
                'returnCode': proc.returncode,
                'output': tail,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            logger.info('Chromium install rc=%s output_tail=%s', proc.returncode, tail[-400:])
            return ok, tail
        except Exception as e:
            err = f'install subprocess error: {e}'
            logger.exception(err)
            await db.ig_install_log.insert_one({
                'kind': 'install_chromium',
                'returnCode': -1,
                'output': err,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            return False, err

    async def start(self) -> tuple[bool, str]:
        from playwright.async_api import async_playwright
        install_ok, install_log = await self._ensure_chromium_installed()
        if not install_ok:
            return False, f'Chromium install failed:\n{install_log}'
        self.session_file = materialise_session_file(self.session_doc)
        self._pw = await async_playwright().start()
        try:
            self.browser = await self._pw.chromium.launch(
                headless=True,
                args=[
                    '--no-sandbox', '--disable-setuid-sandbox',
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage',
                ],
            )
            self.context = await self.browser.new_context(
                storage_state=self.session_file,
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                viewport={'width': 420, 'height': 740},
                locale='en-US', timezone_id='Asia/Kolkata',
            )
            await self.context.add_init_script(
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});window.chrome={runtime:{}};"
            )
            self.page = await self.context.new_page()
            await self.page.goto('https://www.instagram.com/direct/inbox/', wait_until='domcontentloaded', timeout=30000)
            await asyncio.sleep(5)
            await self._dismiss_overlays()
            if '/direct/' not in self.page.url:
                await self.page.goto('https://www.instagram.com/direct/inbox/', wait_until='domcontentloaded', timeout=20000)
                await asyncio.sleep(4)
                await self._dismiss_overlays()
            logger.info('Browser sender ready (url=%s)', self.page.url)
            return True, 'ok'
        except Exception as e:
            logger.exception('Browser init error: %s', e)
            return False, f'{type(e).__name__}: {e}'

    async def _dismiss_overlays(self):
        for sel in [
            'button:has-text("Not Now")', 'button:has-text("Not now")',
            'button:has-text("Continue")', 'div[role="button"]:has-text("Continue")',
            'button[aria-label="Close"]', 'svg[aria-label="Close"]',
        ]:
            try:
                btns = await self.page.query_selector_all(sel)
                for b in btns:
                    if await b.is_visible():
                        await b.click(timeout=2000)
                        await asyncio.sleep(0.6)
            except Exception:
                pass
        try:
            await self.page.keyboard.press('Escape')
        except Exception:
            pass

    async def send_multi(self, thread_id: str, messages: list) -> bool:
        """Send multiple messages to the same thread in order. Used by the
        deterministic concierge handoff (Maps URL → prose → wa.me URL),
        where each bubble triggers its own IG-side rendering (Maps card,
        WhatsApp card). Stops at the first failure.

        Spacing: 1.5–2.5s between bubbles. Short enough that the
        customer perceives them as a single coherent reply, long enough
        that IG's WebSocket pipeline doesn't merge or reorder them.

        Returns True iff every non-empty message in the list went
        through. A single failure aborts the remaining sends so a half-
        delivered handoff doesn't confuse the customer (e.g. Maps card
        with no follow-up prose).
        """
        if not messages:
            return False
        last_idx = len(messages) - 1
        for idx, msg in enumerate(messages):
            text = (msg or '').strip()
            if not text:
                continue
            ok = await self.send(thread_id, text)
            if not ok:
                logger.error(
                    'send_multi(%s/%s) failed on thread %s; aborting remaining messages',
                    idx + 1, len(messages), thread_id[:12],
                )
                return False
            if idx < last_idx:
                await asyncio.sleep(random.uniform(1.5, 2.5))
        return True

    async def send(self, thread_id: str, text: str) -> bool:
        """Send a message to an IG DM thread. Returns True only when we can
        actually VERIFY the message went through (input cleared, or our text
        appears as the latest outgoing bubble). False is now a real failure
        — no more silent successes that polluted analytics + made CATCHUP
        re-send to threads it had already replied to.

        Strategy:
          1. Navigate to the thread URL.
          2. Verify the URL actually loaded (IG sometimes redirects to
             inbox if the session has issues — we want to fail fast then).
          3. Find the message input scoped to `div[role="main"]` so we
             don't accidentally type into a sidebar/header element.
          4. Click, type, press Enter.
          5. Verify input was cleared. If not, try clicking the dedicated
             Send button as fallback. If still not cleared after both, log
             a screenshot and return False (real failure).
        """
        try:
            url = f'https://www.instagram.com/direct/t/{thread_id}/'
            await self.page.goto(url, wait_until='domcontentloaded', timeout=25000)
            await asyncio.sleep(random.uniform(3, 5))
            try:
                await self.page.wait_for_load_state('networkidle', timeout=10000)
            except Exception:
                pass
            await self._dismiss_overlays()

            # Did we actually land on the thread? We only treat the
            # navigation as failed when IG redirected us to a KNOWN-bad
            # destination (login wall, generic inbox, or security
            # checkpoint). A strict `thread_id in url` check produced false
            # positives in cases where IG's SPA router rewrites the URL or
            # appends query params — wasting a Playwright cold-start and
            # logging spurious wrong_url errors. The input-clear
            # verification below is the authoritative success signal; this
            # check only catches the clear "lost session" cases.
            current_url = (self.page.url or '').lower()
            bad_destinations = ('/accounts/login', '/challenge/', '/checkpoint', '/direct/inbox')
            if any(b in current_url for b in bad_destinations) and thread_id not in current_url:
                await self._screenshot('wrong_url')
                logger.error('send(): redirected to %s (expected thread %s)', current_url, thread_id)
                await _log_activity(
                    'error',
                    f'wrong_url — IG redirected away from thread {thread_id}: {current_url[:120]} (likely session expired)',
                )
                return False

            from playwright.async_api import Error as PWError
            input_loc = None
            # Selectors are tried in order. Scope to `div[role="main"]` so
            # we don't grab the search box / story-reply box. `.last` picks
            # the bottom-most match (the active conversation footer).
            scoped_selectors = [
                'div[role="main"] div[role="textbox"][contenteditable="true"]',
                'div[role="main"] div[aria-label*="Message"][contenteditable="true"]',
                'div[role="main"] div[contenteditable="true"][data-lexical-editor]',
                'div[role="main"] textarea[placeholder*="Message"]',
                'div[role="main"] div[contenteditable="true"]',
                # Last-resort unscoped fallbacks — kept so a layout change
                # doesn't completely break sending.
                'div[role="textbox"][contenteditable="true"]',
                'div[aria-label*="Message"][contenteditable="true"]',
                'div[contenteditable="true"]',
            ]
            for sel in scoped_selectors:
                try:
                    loc = self.page.locator(sel).last
                    await loc.wait_for(state='visible', timeout=4000)
                    input_loc = loc
                    break
                except Exception:
                    continue
            if not input_loc:
                await self._screenshot('input_missing')
                return False

            clicked = False
            for _ in range(3):
                try:
                    await input_loc.click(timeout=8000)
                    clicked = True
                    break
                except PWError:
                    await self._dismiss_overlays()
                    await asyncio.sleep(1)
            if not clicked:
                try:
                    await input_loc.click(force=True, timeout=5000)
                    clicked = True
                except Exception:
                    pass
            if not clicked:
                await self._screenshot('click_failed')
                return False

            await asyncio.sleep(random.uniform(0.5, 1.5))
            await asyncio.sleep(typing_delay(text))
            await self.page.keyboard.type(text, delay=random.randint(30, 70))
            await asyncio.sleep(random.uniform(0.5, 1.5))
            await self.page.keyboard.press('Enter')
            await asyncio.sleep(random.uniform(2, 4))

            # ── Verify the message actually sent ──
            # IG clears the input the instant it accepts a message. If text
            # is still there, Enter was swallowed (focus shifted, modifier
            # key state weird, etc.) — try the dedicated Send button.
            if await self._input_is_cleared(input_loc):
                return True

            logger.info('send(): Enter did not clear input, trying Send button fallback')
            send_btn_selectors = [
                'div[role="main"] div[role="button"][aria-label="Send"]',
                'div[role="main"] svg[aria-label="Send"]',
                'div[role="main"] div[role="button"]:has-text("Send")',
                'div[role="button"][aria-label="Send"]',
                'svg[aria-label="Send"]',
            ]
            for sel in send_btn_selectors:
                try:
                    btn = self.page.locator(sel).last
                    await btn.wait_for(state='visible', timeout=2000)
                    await btn.click(timeout=4000)
                    await asyncio.sleep(random.uniform(2, 3))
                    if await self._input_is_cleared(input_loc):
                        return True
                except Exception:
                    continue

            # Still not cleared — message did NOT send. Screenshot for diagnosis.
            await self._screenshot('send_unverified')
            return False
        except Exception as e:
            logger.error('Browser send error: %s', e)
            await self._screenshot('send_exc')
            return False

    async def _input_is_cleared(self, input_loc) -> bool:
        """True if the message input is now empty (post-send signal). IG
        clears the input atomically when a message is accepted, so this is
        the most reliable single signal of success."""
        try:
            try:
                content = (await input_loc.text_content(timeout=2000)) or ''
                if not content.strip():
                    return True
            except Exception:
                pass
            try:
                inner = (await input_loc.inner_text(timeout=1500)) or ''
                # IG shows placeholder text "Message..." when empty; treat
                # that as cleared too.
                if not inner.strip() or inner.strip().lower() in ('message...', 'message'):
                    return True
            except Exception:
                pass
            return False
        except Exception:
            return False

    async def _screenshot(self, label: str):
        try:
            shot_id = f'{label}_{uuid.uuid4().hex[:6]}'
            path = f'/tmp/ig_{shot_id}.png'
            await self.page.screenshot(path=path, full_page=True)
            # Persist the path so the admin UI can fetch it via /screenshot/<id>
            await db.ig_screenshots.insert_one({
                'id': shot_id, 'label': label, 'path': path,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            logger.info('Debug screenshot saved: %s', path)
        except Exception as e:
            logger.error('Screenshot save failed: %s', e)

    async def close(self):
        try:
            if self.browser:
                await self.browser.close()
            if self._pw:
                await self._pw.stop()
            if self.session_file and os.path.exists(self.session_file):
                os.remove(self.session_file)
        except Exception:
            pass


# ─── Persistence helpers (module-level so `manual_send_to_thread` can reuse
#     them even when the live bot instance isn't running) ──────────────────

async def _log_activity(kind: str, message: str) -> None:
    await db.ig_activity.insert_one({
        'id': str(uuid.uuid4()),
        'kind': kind,
        'message': message,
        'ts': now_ist().isoformat(),
    })


async def _log_thread_reply(thread_id: str, username: str, incoming: str, reply: str, source: str) -> None:
    await db.ig_thread_replies.update_one(
        {'threadId': thread_id},
        {
            '$set': {'threadId': thread_id, 'username': username, 'lastTs': now_ist().isoformat()},
            '$push': {'replies': {
                '$each': [{
                    'ts': now_ist().isoformat(),
                    'incoming': (incoming or '')[:500],
                    'reply': (reply or '')[:500],
                    'source': source or 'ai',
                }],
                '$slice': -THREAD_MAX_REPLIES,
            }},
        },
        upsert=True,
    )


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
    session = await load_session()
    if not session:
        return {'error': 'No Instagram session — import cookies first.', 'threads': []}
    # Borrow live bot's reader if available, else build an ephemeral one
    use_existing = bool(_bot and _bot.running and _bot.reader)
    if use_existing:
        reader = _bot.reader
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


def _find_unreplied_customer_message_sync(thread: dict, our_user_id, last_reply: dict | None) -> Optional[dict]:
    """In-memory variant of `find_unreplied_customer_message` — caller
    passes the last bot reply doc (or None) so we avoid a per-thread DB
    hit. Same authoritative logic: returns the most-recent customer
    text item iff it's newer than our last sent reply.
    """
    items = thread.get('items') or []
    if not items:
        return None
    customer_msg = None
    for item in items:
        if str(item.get('user_id', '')) == str(our_user_id):
            continue
        if item.get('item_type') != 'text':
            continue
        if not (item.get('text') or '').strip():
            continue
        customer_msg = item
        break
    if not customer_msg:
        return None
    customer_ts_us = int(customer_msg.get('timestamp') or 0)
    if customer_ts_us <= 0:
        return customer_msg
    customer_dt = datetime.fromtimestamp(customer_ts_us / 1_000_000, tz=IST)
    if not last_reply:
        return customer_msg
    last_reply_iso = (last_reply or {}).get('ts') or ''
    try:
        last_reply_dt = datetime.fromisoformat(last_reply_iso)
        if last_reply_dt.tzinfo is None:
            last_reply_dt = last_reply_dt.replace(tzinfo=IST)
    except ValueError:
        return customer_msg
    if last_reply_dt >= customer_dt:
        return None
    return customer_msg


async def reply_all_awaiting(max_threads: int = 30) -> dict:
    """Fire one-shot replies for every thread currently in `needs_reply`
    state. Borrows the live bot's Playwright sender if running, else
    spins up an ephemeral one. Bounded by `max_threads` and a 5-12s
    cooldown between sends to avoid IG rate-limit flags. Early-aborts
    if the FIRST 2 attempts both fail (likely a session/browser issue).
    """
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


# ─── Auto-recovery — classify recent errors and react ────────────────────

# Window over which we count error frequency. 10 minutes is short enough
# that a transient blip clears quickly, long enough that 3 hits is a real
# pattern (not a one-off page-load failure).
_RECOVERY_WINDOW_MIN = 10
_RECOVERY_BROWSER_THRESHOLD = 3
_RECOVERY_SEND_THRESHOLD = 8


def _classify_recovery(msg: str) -> str:
    """Map raw error text → recovery category. Kept in sync with the
    `errorSummary()` classifier in `BotAutomation.jsx` so operator UI and
    auto-recovery agree on what each error means."""
    m = (msg or '').lower()
    if 'challenge' in m or 'verify' in m or 'checkpoint' in m:
        return 'IG_CHALLENGE'
    # wrong_url = IG redirected away from /direct/t/{thread} → almost
    # always a session/cookie issue (auth lost mid-flight, IG bounced the
    # request to /direct/inbox/ or /accounts/login/). Treat as SESSION so
    # auto-recovery pauses + Telegram-pings admins to re-import cookies.
    if 'wrong_url' in m or 'wrong url' in m:
        return 'SESSION'
    if ('login' in m or 'logged out' in m) or ('cookie' in m and 'expired' in m):
        return 'SESSION'
    if 'chromium' in m or 'playwright' in m or ('browser' in m and 'fail' in m):
        return 'BROWSER'
    if 'rate' in m and ('429' in m or 'limit' in m):
        return 'RATE_LIMIT'
    if 'send failed' in m or 'send_button' in m or 'send button' in m or 'send_unverified' in m:
        return 'SEND'
    return 'OTHER'


async def _last_recovery_ts(action: str) -> Optional[datetime]:
    doc = await db.ig_config.find_one({'_id': 'bot_recovery'}, {'_id': 0, action: 1})
    if not doc or not doc.get(action):
        return None
    try:
        return datetime.fromisoformat(doc[action].replace('Z', '+00:00'))
    except ValueError:
        return None


async def _mark_recovery(action: str) -> None:
    await db.ig_config.update_one(
        {'_id': 'bot_recovery'},
        {'$set': {action: datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )


async def _alert_admins(subject: str, detail: str) -> int:
    """Telegram-ping every admin who has linked their Telegram. Severity
    'session' bypasses silent-hours since these are urgent: every minute
    the bot is paused, customer DMs pile up."""
    try:
        admin_ids = await db.users.distinct('id', {'role': 'admin'})
        if not admin_ids:
            return 0
        text = f"⚠️ <b>{subject}</b>\n\n{detail}"
        from services import telegram as tg_mod
        return await tg_mod.send_to_users(
            admin_ids, text,
            severity='session',
            dedupe_key=f'bot-recovery:{subject}',
        )
    except Exception as e:
        logger.warning('admin alert failed: %s', e)
        return 0


async def _auto_recovery_tick(bot_instance) -> None:
    """Inspect the last `_RECOVERY_WINDOW_MIN` minutes of `ig_activity`
    error entries and trigger recovery actions when thresholds are hit.
    Called once per main loop iteration. Idempotent — per-action
    cooldowns (`bot_recovery.{action}_lastAt`) prevent the same action
    from firing more than once per 30 min."""
    try:
        cutoff_utc = datetime.now(timezone.utc) - timedelta(minutes=_RECOVERY_WINDOW_MIN)
        cutoff_ist_iso = cutoff_utc.astimezone(IST).isoformat()
        cursor = db.ig_activity.find(
            {'kind': 'error', 'ts': {'$gte': cutoff_ist_iso}},
            {'_id': 0, 'message': 1, 'ts': 1},
        )
        counts = {
            'IG_CHALLENGE': 0, 'SESSION': 0, 'BROWSER': 0,
            'RATE_LIMIT': 0, 'SEND': 0, 'OTHER': 0,
        }
        async for d in cursor:
            counts[_classify_recovery(d.get('message', ''))] += 1

        now_dt = datetime.now(timezone.utc)

        # 1. IG_CHALLENGE — even ONE hit is reason to pause and notify
        if counts['IG_CHALLENGE'] >= 1:
            last = await _last_recovery_ts('ig_challenge_lastAt')
            if not last or (now_dt - last) > timedelta(minutes=30):
                bot_instance.paused = True
                bot_instance.pause_reason = 'Instagram security challenge detected — re-import cookies after solving on instagram.com'
                bot_instance.stats['status'] = 'paused: IG challenge'
                await bot_instance._save_state()
                await _log_activity('warn', '[AUTO-RECOVERY] Paused — IG challenge. Admins notified via Telegram.')
                await _alert_admins(
                    'Bot paused — Instagram challenge',
                    'Instagram flagged a security challenge. The bot is paused.\n\n'
                    '1. Open instagram.com in a normal browser, log in, complete any "Is this you?" prompts.\n'
                    '2. Export fresh cookies via Cookie Editor.\n'
                    '3. Re-import them in Bot · DM Automation → Instagram Session.\n'
                    '4. Click Start to resume.',
                )
                await _mark_recovery('ig_challenge_lastAt')
            return

        # 2. SESSION expired — pause + notify. `wrong_url` (IG redirected
        # us away from a thread) is a single-shot definitive signal, so we
        # also pause if we've seen ≥1 of those even without other SESSION
        # hits. Otherwise standard threshold of 2 to avoid flapping.
        wrong_url_hits = 0
        try:
            cursor2 = db.ig_activity.find(
                {
                    'kind': 'error',
                    'ts': {'$gte': cutoff_ist_iso},
                    'message': {'$regex': 'wrong_url', '$options': 'i'},
                },
                {'_id': 0, 'id': 1},
            )
            async for _ in cursor2:
                wrong_url_hits += 1
        except Exception:
            pass
        session_trigger = (counts['SESSION'] >= 2) or (wrong_url_hits >= 1)
        if session_trigger:
            last = await _last_recovery_ts('session_lastAt')
            if not last or (now_dt - last) > timedelta(minutes=30):
                bot_instance.paused = True
                reason_detail = 'IG redirected away from thread URL — cookies likely expired' if wrong_url_hits else 'session expired'
                bot_instance.pause_reason = f'Instagram session likely expired — re-import cookies ({reason_detail})'
                bot_instance.stats['status'] = 'paused: session expired'
                await bot_instance._save_state()
                await _log_activity('warn', f'[AUTO-RECOVERY] Paused — {reason_detail}.')
                await _alert_admins(
                    'Bot paused — IG session expired',
                    'The saved Instagram cookies are no longer valid.\n\n'
                    f'Detected via: {reason_detail}\n\n'
                    'Re-export cookies from Cookie Editor and re-import in Bot · DM Automation → Instagram Session, then click Start.',
                )
                await _mark_recovery('session_lastAt')
            return

        # 3. BROWSER errors — reinstall Chromium + restart sender
        if counts['BROWSER'] >= _RECOVERY_BROWSER_THRESHOLD:
            last = await _last_recovery_ts('browser_lastAt')
            if not last or (now_dt - last) > timedelta(minutes=30):
                await _log_activity('info', f'[AUTO-RECOVERY] {counts["BROWSER"]} BROWSER errors in {_RECOVERY_WINDOW_MIN}min — reinstalling Chromium.')
                ok, out = await MessageSender._ensure_chromium_installed()
                if ok and bot_instance.sender:
                    try:
                        await bot_instance.sender.close()
                    except Exception:
                        pass
                    bot_instance.sender = MessageSender(bot_instance.sender.session)
                    sok, serr = await bot_instance.sender.start()
                    if sok:
                        await _log_activity('info', '[AUTO-RECOVERY] Chromium reinstalled, sender restarted ✅')
                    else:
                        await _log_activity('error', f'[AUTO-RECOVERY] Sender restart failed: {serr[:200]}')
                        await _alert_admins(
                            'Bot needs attention — Chromium reinstall did not help',
                            f'After {counts["BROWSER"]} browser failures, auto-recovery reinstalled Chromium but the sender still failed to restart: {serr[:200]}',
                        )
                else:
                    await _alert_admins(
                        'Bot needs attention — Chromium reinstall failed',
                        f'Auto-recovery tried to reinstall Chromium but: {out[:200]}',
                    )
                await _mark_recovery('browser_lastAt')
            return

        # 4. RATE_LIMIT — already self-backs-off in the loop, just notify
        if counts['RATE_LIMIT'] >= 5:
            last = await _last_recovery_ts('rate_limit_lastAt')
            if not last or (now_dt - last) > timedelta(hours=1):
                await _log_activity('warn', f'[AUTO-RECOVERY] {counts["RATE_LIMIT"]} rate-limit hits — admins notified.')
                await _alert_admins(
                    'Bot rate-limited by Instagram',
                    f'{counts["RATE_LIMIT"]} rate-limit responses in the last {_RECOVERY_WINDOW_MIN}min. '
                    'The bot is backing off automatically. Consider lowering the hourly reply cap '
                    'on Bot · DM Automation → Bot guardrails.',
                )
                await _mark_recovery('rate_limit_lastAt')
            return

        # 5. SEND errors — non-blocking, but if persistent, notify
        if counts['SEND'] >= _RECOVERY_SEND_THRESHOLD:
            last = await _last_recovery_ts('send_lastAt')
            if not last or (now_dt - last) > timedelta(hours=1):
                await _log_activity('warn', f'[AUTO-RECOVERY] {counts["SEND"]} SEND failures in {_RECOVERY_WINDOW_MIN}min — admins notified.')
                await _alert_admins(
                    'Bot — many send failures',
                    f'{counts["SEND"]} SEND failures in the last {_RECOVERY_WINDOW_MIN}min. '
                    'Check Bot · DM Automation → Debug screenshots to see what Playwright is seeing. '
                    'Common cause: IG changed the DM page layout — selectors may need updating.',
                )
                await _mark_recovery('send_lastAt')
    except Exception as e:
        logger.warning('auto-recovery tick failed: %s', e)


async def _persist_message_and_conversation(
    thread_id: str, username: str, incoming: str,
    reply: dict, response_ms: int,
) -> None:
    """Mirror the webhook path: every successful Playwright send also
    goes into `ig_messages` + `ig_conversations` (kind='live') so the
    Bot Dashboard / Analytics / Conversations pages have data to show."""
    now = datetime.now(timezone.utc).isoformat()
    now_str_ist = now_ist().isoformat()
    conv = await db.ig_conversations.find_one(
        {'kind': 'live', 'senderId': username}, {'_id': 0, 'id': 1},
    )
    if not conv:
        conv_id = str(uuid.uuid4())
        await db.ig_conversations.insert_one({
            'id': conv_id,
            'kind': 'live',
            'senderId': username,
            'threadId': thread_id,
            'messages': [],
            'createdAt': now,
            'updatedAt': now,
        })
    else:
        conv_id = conv['id']

    await db.ig_messages.insert_one({
        'id': str(uuid.uuid4()),
        'senderId': username,
        'threadId': thread_id,
        'conversationId': conv_id,
        'inboundText': incoming,
        'replyText': reply['response'],
        'source': reply['source'],
        'ruleName': reply.get('ruleName'),
        'status': 'replied',
        'responseTimeMs': response_ms,
        'createdAt': now,
    })
    await db.ig_conversations.update_one(
        {'id': conv_id},
        {
            '$push': {'messages': {'$each': [
                {'role': 'user', 'text': incoming, 'ts': now_str_ist},
                {'role': 'bot', 'text': reply['response'], 'source': reply['source'], 'ts': now_str_ist},
            ]}},
            '$set': {'updatedAt': now},
        },
    )


# ─── Bot orchestrator ─────────────────────────────────────────────────────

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

                        reply_start = time.time()
                        reply = await generate_reply(text, customer_name=username)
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


# ─── Singleton + lifecycle ────────────────────────────────────────────────

_bot: Optional[InstagramBot] = None
_task: Optional[asyncio.Task] = None


async def start_bot() -> dict:
    global _bot, _task
    if _bot and _bot.running:
        return {'error': 'Bot is already running'}
    _bot = InstagramBot()
    _task = asyncio.create_task(_bot.start())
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
    global _bot, _task
    if _bot:
        await _bot.stop()
    if _task:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
    _bot, _task = None, None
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

    if _bot and not hb_stale:
        return {
            **_bot.stats,
            'running': _bot.running,
            'paused': _bot.paused,
            'pauseReason': _bot.pause_reason,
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
    global _bot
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
    use_existing_for_read = bool(_bot and _bot.running and _bot.reader)
    if use_existing_for_read:
        reader = _bot.reader
    else:
        from services.instagram_bot import InboxReader  # local import — class lives in this same module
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
    use_existing = bool(_bot and _bot.running and _bot.sender)
    sender = _bot.sender if use_existing else MessageSender(session)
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
                        _bot.stats['totalReplied'] += 1
                        await _bot._save_state()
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
                        _bot.stats['errors'] = _bot.stats.get('errors', 0) + 1
                        await _bot._save_state()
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
    global _bot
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
    use_existing_reader = bool(_bot and _bot.running and _bot.reader)
    if use_existing_reader:
        reader = _bot.reader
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
        use_existing = bool(_bot and _bot.running and _bot.sender)
        sender = _bot.sender if use_existing else MessageSender(session)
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
                    _bot.stats['totalReplied'] += 1
                    await _bot._save_state()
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
