"""Regression tests for the unreplied-customer-message detector.

Bug: the live bot + catchup used `thread.last_permanent_item.user_id !=
our_user_id` as the only "we owe a reply" signal. This skipped threads
where IG's "Quick Reply" auto-welcome ("Thanks for messaging us...") was
sent from our account, making us appear to be the last sender even when
the customer's actual question was unanswered.

Pooja Kundra's screenshot was the smoking gun — her "Hi" went unanswered
for 14+ hours because IG auto-replied for us.

The new helper `find_unreplied_customer_message(thread, our_user_id)`
inspects `thread.items` (the message timeline) and compares against our
own `ig_thread_replies` audit log. We owe a reply only when the
customer's latest message is newer than our latest bot reply.
"""
from __future__ import annotations

import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database import db  # noqa: E402
from services.instagram_bot import find_unreplied_customer_message  # noqa: E402


IST = ZoneInfo('Asia/Kolkata')
OUR_USER_ID = '999000111'  # arbitrary bot account id used in tests


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def _us_ts(dt: datetime) -> int:
    """Convert datetime → IG-style microsecond unix timestamp."""
    return int(dt.timestamp() * 1_000_000)


def _make_thread(thread_id: str, items: list[dict]) -> dict:
    return {
        'thread_id': thread_id,
        'users': [{'username': 'test_customer'}],
        'items': items,
    }


def test_customer_messaged_last_no_prior_reply_returns_msg():
    """The simplest case — customer sent a message, bot never replied."""
    tid = f'T_{uuid.uuid4().hex[:8]}'
    now = datetime.now(timezone.utc)
    thread = _make_thread(tid, [
        {'item_type': 'text', 'text': 'Hi', 'user_id': 12345, 'timestamp': _us_ts(now)},
    ])
    msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
    assert msg is not None
    assert msg['text'] == 'Hi'


def test_ig_autowelcome_doesnt_silence_customer_message():
    """The Pooja Kundra bug.

    IG's Quick Reply sends "Thanks for messaging us..." from our account
    AFTER the customer's "Hi" — making last_permanent_item ours. The old
    code would skip. The new helper looks at thread.items, finds the
    customer's "Hi" message, sees we haven't logged any bot reply, and
    correctly returns the customer message."""
    tid = f'T_{uuid.uuid4().hex[:8]}'
    now = datetime.now(timezone.utc)
    customer_ts = _us_ts(now - timedelta(seconds=5))
    autowelcome_ts = _us_ts(now)
    # IG returns items newest-first
    thread = _make_thread(tid, [
        {'item_type': 'text', 'text': 'Thanks for messaging us...', 'user_id': int(OUR_USER_ID), 'timestamp': autowelcome_ts},
        {'item_type': 'text', 'text': 'Hi', 'user_id': 12345, 'timestamp': customer_ts},
    ])
    msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
    assert msg is not None, 'Must detect the customer Hi even though IG auto-welcome was last'
    assert msg['text'] == 'Hi'


def test_we_already_replied_returns_none():
    """When our bot has already sent a reply newer than the customer's
    last message, the helper must return None (no work to do)."""
    tid = f'T_{uuid.uuid4().hex[:8]}'
    now = datetime.now(timezone.utc)
    customer_dt = now - timedelta(minutes=10)
    our_reply_dt = now - timedelta(minutes=5)
    thread = _make_thread(tid, [
        {'item_type': 'text', 'text': 'Hi', 'user_id': 12345, 'timestamp': _us_ts(customer_dt)},
    ])
    # Seed our reply in ig_thread_replies
    _run(db.ig_thread_replies.insert_one({
        'threadId': tid,
        'username': 'test_customer',
        'lastTs': our_reply_dt.astimezone(IST).isoformat(),
        'replies': [{
            'ts': our_reply_dt.astimezone(IST).isoformat(),
            'incoming': 'Hi',
            'reply': 'Hello, kis area se ho?',
            'source': 'ai',
        }],
    }))
    try:
        msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
        assert msg is None, 'Must skip — we already replied to this message'
    finally:
        _run(db.ig_thread_replies.delete_one({'threadId': tid}))


def test_we_replied_old_but_new_customer_msg_arrived():
    """The follow-up case — bot replied yesterday, customer sent another
    message today. Helper must surface the new message even though we have
    a prior reply on file."""
    tid = f'T_{uuid.uuid4().hex[:8]}'
    now = datetime.now(timezone.utc)
    old_reply_dt = now - timedelta(hours=20)
    new_customer_dt = now - timedelta(minutes=2)
    thread = _make_thread(tid, [
        {'item_type': 'text', 'text': 'aap kahan ho', 'user_id': 12345, 'timestamp': _us_ts(new_customer_dt)},
    ])
    _run(db.ig_thread_replies.insert_one({
        'threadId': tid,
        'username': 'test_customer',
        'lastTs': old_reply_dt.astimezone(IST).isoformat(),
        'replies': [{
            'ts': old_reply_dt.astimezone(IST).isoformat(),
            'incoming': 'Hi',
            'reply': 'Hi! kis city se ho?',
            'source': 'ai',
        }],
    }))
    try:
        msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
        assert msg is not None, 'Must detect the follow-up customer message'
        assert msg['text'] == 'aap kahan ho'
    finally:
        _run(db.ig_thread_replies.delete_one({'threadId': tid}))


def test_empty_thread_returns_none():
    thread = _make_thread('T_empty', [])
    msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
    assert msg is None


def test_only_our_messages_returns_none():
    """A thread where every message is from us (e.g., we DM'd them first,
    no reply yet) — nothing to do."""
    tid = f'T_{uuid.uuid4().hex[:8]}'
    now = datetime.now(timezone.utc)
    thread = _make_thread(tid, [
        {'item_type': 'text', 'text': 'Hello sir', 'user_id': int(OUR_USER_ID), 'timestamp': _us_ts(now)},
    ])
    msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
    assert msg is None


def test_non_text_items_are_ignored():
    """IG items can be reactions, media shares, etc. Only `item_type==text`
    counts as a real customer message we should reply to."""
    tid = f'T_{uuid.uuid4().hex[:8]}'
    now = datetime.now(timezone.utc)
    thread = _make_thread(tid, [
        {'item_type': 'like', 'user_id': 12345, 'timestamp': _us_ts(now)},
        {'item_type': 'media_share', 'user_id': 12345, 'timestamp': _us_ts(now - timedelta(seconds=1))},
    ])
    msg = _run(find_unreplied_customer_message(thread, OUR_USER_ID))
    assert msg is None, 'Likes and media shares are not text messages we should reply to'
