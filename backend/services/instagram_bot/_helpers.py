"""Pure helpers + constants used across the instagram_bot package.

Functions here have minimal external dependencies (DB read-only). Kept
separate so the heavier modules (reader, sender, core) can import these
without dragging in Playwright/aiohttp setup just for a delay helper.
"""
from __future__ import annotations

import logging
import random
import re
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from core.database import db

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

# Stale claim age — beyond this we assume the previous owner crashed and
# allow the next caller to take over.
_INFLIGHT_STALE_SECONDS = 90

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


# ─── Time / settings / delay helpers ─────────────────────────────────────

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
