"""Instagram connection + webhook routes. The connection endpoints are
admin-only (gated to the bot module). The two webhook endpoints
(`GET /api/bot/instagram/webhook` for verification, `POST` for inbound
events) are intentionally **public** — Meta needs to hit them without auth.

The webhook handler also drives the live reply pipeline by delegating to
`services.bot_rule_engine.generate_reply` so business logic stays in one
place.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from core.database import db
from core.security import User, get_current_user, require_admin
from services.bot_rule_engine import generate_reply

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/bot/instagram', tags=['bot-instagram'])

GRAPH_API_VERSION = 'v21.0'


# ─── Schemas ──────────────────────────────────────────────────────────────

class InstagramConfigInput(BaseModel):
    accessToken: str
    pageId: str
    igAccountId: Optional[str] = ''


# ─── Config (admin-only) ─────────────────────────────────────────────────

@router.get('/app-config')
async def get_app_config(current_user: User = Depends(get_current_user)):
    """Tell the frontend whether Facebook-Login OAuth is available (i.e.
    whether the platform admin has set FB_APP_ID env)."""
    require_admin(current_user)
    fb_app_id = os.environ.get('FB_APP_ID', '').strip()
    return {
        'oauthAvailable': bool(fb_app_id),
        'appId': fb_app_id or None,
        'graphApiVersion': GRAPH_API_VERSION,
    }


@router.get('/config')
async def get_config(current_user: User = Depends(get_current_user)):
    """Return the active Instagram config (token always masked)."""
    require_admin(current_user)
    config = await db.ig_config.find_one({'_id': 'active'}, {'_id': 0})
    if not config:
        return {'connected': False}
    token = config.get('accessToken') or ''
    if token:
        config['accessTokenMasked'] = (
            token[:8] + '…' + token[-4:] if len(token) > 12 else '***'
        )
    config.pop('accessToken', None)
    config['connected'] = True
    return config


@router.post('/config')
async def save_config(payload: InstagramConfigInput, current_user: User = Depends(get_current_user)):
    """Manual-setup flow: admin pastes token + page_id + ig_account_id."""
    require_admin(current_user)
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        '_id': 'active',
        'accessToken': payload.accessToken,
        'pageId': payload.pageId,
        'igAccountId': payload.igAccountId or '',
        'connectionMethod': 'manual',
        'updatedAt': now,
        'savedByEmail': current_user.email,
    }
    await db.ig_config.update_one({'_id': 'active'}, {'$set': doc}, upsert=True)
    return {'connected': True, 'pageId': payload.pageId, 'updatedAt': now}


@router.delete('/config')
async def delete_config(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.ig_config.delete_one({'_id': 'active'})
    return {'connected': False}


@router.get('/webhook-url')
async def get_webhook_url(request: Request, current_user: User = Depends(get_current_user)):
    """Return the public webhook URL + verify token so the admin can paste
    them into the Meta developer console."""
    require_admin(current_user)
    # request.base_url already has the proper external host (Kubernetes ingress)
    base = str(request.base_url).rstrip('/')
    return {
        'webhookUrl': f'{base}/api/bot/instagram/webhook',
        'verifyToken': os.environ.get('WEBHOOK_VERIFY_TOKEN', 'insta_bot_verify_2024'),
    }


# ─── Webhook (PUBLIC — Meta calls this without auth) ─────────────────────

@router.get('/webhook')
async def verify_webhook(request: Request):
    """Meta sends a `hub.challenge` query on subscription. Echo it back if
    `hub.verify_token` matches our env."""
    params = request.query_params
    mode = params.get('hub.mode')
    token = params.get('hub.verify_token')
    challenge = params.get('hub.challenge')
    verify_token = os.environ.get('WEBHOOK_VERIFY_TOKEN', 'insta_bot_verify_2024')
    if mode == 'subscribe' and token == verify_token and challenge is not None:
        return PlainTextResponse(content=challenge, status_code=200)
    raise HTTPException(403, 'Verification failed')


@router.post('/webhook')
async def handle_webhook(request: Request):
    """Receive Instagram message events from Meta. Persists every inbound
    message + bot reply to `ig_messages` and `ig_conversations`, then
    attempts to send the reply via the Graph API."""
    try:
        body = await request.json()
    except Exception:
        return {'status': 'ignored', 'reason': 'invalid_json'}
    logger.info('IG webhook received: %s', body)

    if body.get('object') != 'instagram':
        return {'status': 'ignored', 'reason': 'not_instagram'}

    config = await db.ig_config.find_one({'_id': 'active'}, {'_id': 0})
    access_token = (config or {}).get('accessToken') if config else None

    for entry in body.get('entry') or []:
        for messaging in entry.get('messaging') or []:
            msg = messaging.get('message') or {}
            if msg.get('is_echo'):
                continue  # bot's own reply echoed back — ignore
            sender_id = (messaging.get('sender') or {}).get('id')
            text = msg.get('text') or ''
            if not sender_id or not text:
                continue
            try:
                await _process_incoming(sender_id, text, access_token)
            except Exception as e:
                logger.exception('Webhook process error: %s', e)
    return {'status': 'ok'}


async def _process_incoming(sender_id: str, text: str, access_token: Optional[str]) -> None:
    """Persist inbound message → generate reply → persist outbound message
    → fire-and-forget send via Graph API. Designed to be safe to call
    repeatedly (idempotent enough for retries)."""
    import time
    import uuid

    start = time.time()
    now = datetime.now(timezone.utc).isoformat()

    # Get-or-create thread
    conv = await db.ig_conversations.find_one(
        {'kind': 'live', 'senderId': sender_id}, {'_id': 0},
    )
    if not conv:
        conv_id = str(uuid.uuid4())
        conv = {
            'id': conv_id,
            'kind': 'live',
            'senderId': sender_id,
            'messages': [],
            'createdAt': now,
            'updatedAt': now,
        }
        await db.ig_conversations.insert_one(conv)
        conv.pop('_id', None)
    else:
        conv_id = conv['id']

    history = (conv.get('messages') or [])[-6:]
    reply = await generate_reply(text, conversation_history=history)
    elapsed_ms = int((time.time() - start) * 1000)

    await db.ig_messages.insert_one({
        'id': str(uuid.uuid4()),
        'senderId': sender_id,
        'conversationId': conv_id,
        'inboundText': text,
        'replyText': reply['response'],
        'source': reply['source'],
        'ruleName': reply.get('ruleName'),
        'status': 'replied',
        'responseTimeMs': elapsed_ms,
        'createdAt': now,
    })
    await db.ig_conversations.update_one(
        {'id': conv_id},
        {
            '$push': {'messages': {'$each': [
                {'role': 'user', 'text': text, 'ts': now},
                {'role': 'bot', 'text': reply['response'], 'source': reply['source'], 'ts': now},
            ]}},
            '$set': {'updatedAt': now},
        },
    )

    if access_token:
        await _send_via_graph(access_token, sender_id, reply['response'])


async def _send_via_graph(access_token: str, recipient_id: str, message: str) -> None:
    """POST the reply to Meta's Graph API. Logged but never raised — the
    business logic above must stay decoupled from delivery failures."""
    try:
        import requests
        resp = requests.post(
            f'https://graph.facebook.com/{GRAPH_API_VERSION}/me/messages',
            json={
                'recipient': {'id': recipient_id},
                'message': {'text': message},
            },
            headers={
                'Authorization': f'Bearer {access_token}',
                'Content-Type': 'application/json',
            },
            timeout=10,
        )
        logger.info('Graph send → %d: %s', resp.status_code, resp.text[:200])
    except Exception as e:
        logger.error('Graph send failed: %s', e)
