"""Persistence helpers — activity log, per-thread reply log, mirror to
the UI collections (ig_messages / ig_conversations), and the generic
"send 1 or N messages" dispatcher.

Kept module-level so `manual_send_to_thread` and other lifecycle paths
can reuse them without depending on an InstagramBot instance.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from core.database import db

from ._helpers import THREAD_MAX_REPLIES, now_ist

logger = logging.getLogger('instagram_bot')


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
