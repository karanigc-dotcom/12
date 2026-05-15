"""Telegram routes — admin config, link-code generation, webhook handler."""
from __future__ import annotations

import logging
import secrets
import string
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from pydantic import BaseModel, Field

from core.config import TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET
from core.database import db
from core.security import User, get_current_user, require_admin
from services import telegram as tg

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/telegram', tags=['Telegram'])


# ─── Models ───────────────────────────────────────────────────────────────

class ConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    escalationDelayMinutes: Optional[int] = Field(None, ge=0, le=1440)
    tier2EscalationDelayMinutes: Optional[int] = Field(None, ge=0, le=1440)
    reminderLeadMinutes: Optional[int] = Field(None, ge=0, le=720)
    silentHoursStartIst: Optional[str] = None  # "HH:MM"
    silentHoursEndIst: Optional[str] = None
    opsGroupChatId: Optional[str] = None


class LinkCodeIssue(BaseModel):
    userId: str


# ─── Admin: config ────────────────────────────────────────────────────────

@router.get('/config')
async def get_config(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    settings = await tg.get_settings()
    settings['botConfigured'] = bool(TELEGRAM_BOT_TOKEN)
    return settings


@router.post('/config')
async def update_config(payload: ConfigUpdate, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    update = {k: v for k, v in payload.dict().items() if v is not None}
    if not update:
        return await tg.get_settings()
    update['updatedAt'] = datetime.now(timezone.utc).isoformat()
    await db.telegram_config.update_one(
        {'_id': 'config'}, {'$set': update}, upsert=True,
    )
    return await tg.get_settings()


# ─── Admin: link-code generation ──────────────────────────────────────────

# Roles that participate in operational Telegram alerts (everyone except plain promoters)
TELEGRAM_ELIGIBLE_ROLES = {
    'admin', 'power_user', 'po_manager', 'promoter_incharge', 'crm',
    'head', 'head_mobile', 'head_marketing', 'head_accounts',
    'manager', 'manager_mobile', 'manager_accounts',
}


async def _generate_link_code_for(user_id: str, user_email: str) -> dict:
    """Internal helper — issue a fresh 6-char one-time code for a user (and
    invalidate any prior unused codes). Used by both the admin and the
    self-service endpoints."""
    code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
    # Clear any older unused codes for this user
    await db.telegram_link_codes.delete_many({'userId': user_id, 'usedAt': None})
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    await db.telegram_link_codes.insert_one({
        'code': code,
        'userId': user_id,
        'userEmail': user_email,
        'expiresAt': expires_at,
        'usedAt': None,
        'createdAt': datetime.now(timezone.utc).isoformat(),
    })
    return {
        'code': code,
        'expiresAt': expires_at,
        'botUsername': 'ValuePlusUPbot',
        'deepLink': f"https://t.me/ValuePlusUPbot?start={code}",
        'instructions': f"Open Telegram → @ValuePlusUPbot → send: /link {code}",
    }


@router.post('/link-code')
async def issue_link_code(payload: LinkCodeIssue, current_user: User = Depends(get_current_user)):
    """Generate a one-time 6-char code the user can DM to the bot to link their
    chat. Codes expire in 30 minutes and may be used once."""
    require_admin(current_user)
    target = await db.users.find_one({'id': payload.userId}, {'_id': 0, 'id': 1, 'email': 1})
    if not target:
        raise HTTPException(404, 'User not found')
    return await _generate_link_code_for(payload.userId, target['email'])


# ─── Self-service: any eligible user can link their own Telegram ──────────

async def _get_or_create_link_code(user_id: str, user_email: str) -> dict:
    """Return the user's CURRENT valid unused code if one exists (and is not
    yet expired). Only generates a brand-new code if no live code exists.

    This is critical for the dialog UX: the frontend polls /my-link-status
    every few seconds while the dialog is open. If we re-issued codes on
    every probe, the deep link in the user's open Telegram tab would
    invalidate the moment they switched back to the app — leading to the
    `/start CODE` → "Invalid or expired code" loop reported by users."""
    now_iso = datetime.now(timezone.utc).isoformat()
    existing = await db.telegram_link_codes.find_one(
        {'userId': user_id, 'usedAt': None, 'expiresAt': {'$gte': now_iso}},
        {'_id': 0, 'code': 1, 'expiresAt': 1},
        sort=[('createdAt', -1)],
    )
    if existing:
        return {
            'code': existing['code'],
            'expiresAt': existing['expiresAt'],
            'botUsername': 'ValuePlusUPbot',
            'deepLink': f"https://t.me/ValuePlusUPbot?start={existing['code']}",
            'instructions': f"Open Telegram → @ValuePlusUPbot → send: /link {existing['code']}",
            'reused': True,
        }
    return await _generate_link_code_for(user_id, user_email)


@router.get('/my-link-status')
async def my_link_status(current_user: User = Depends(get_current_user)):
    """Lightweight polling endpoint — returns ONLY whether the current user
    is linked yet. Safe to hit every few seconds from the dialog without
    touching the codes collection."""
    if current_user.role not in TELEGRAM_ELIGIBLE_ROLES:
        raise HTTPException(403, 'Telegram alerts are not available for your role')
    existing = await db.telegram_chats.find_one(
        {'userId': current_user.id, 'active': True}, {'_id': 0, 'chatId': 1, 'linkedAt': 1},
    )
    return {'linked': bool(existing), **(existing or {})}


@router.get('/my-link-code')
async def my_link_code(current_user: User = Depends(get_current_user)):
    """Self-service endpoint — current user requests their own one-time link
    code. If they're already linked, return `{linked: true}` and the frontend
    hides the button. Reuses the existing valid code instead of regenerating
    on every call (see _get_or_create_link_code docstring)."""
    if current_user.role not in TELEGRAM_ELIGIBLE_ROLES:
        raise HTTPException(403, 'Telegram alerts are not available for your role')

    # If already actively linked, surface that and stop (no unlink for users).
    existing = await db.telegram_chats.find_one(
        {'userId': current_user.id, 'active': True}, {'_id': 0},
    )
    if existing:
        return {
            'linked': True,
            'chatId': existing.get('chatId'),
            'username': existing.get('username'),
            'firstName': existing.get('firstName'),
            'linkedAt': existing.get('linkedAt'),
            'botUsername': 'ValuePlusUPbot',
        }

    payload = await _get_or_create_link_code(current_user.id, current_user.email or '')
    return {'linked': False, **payload}


# ─── Admin: linked users ──────────────────────────────────────────────────

@router.get('/users')
async def list_linked_users(current_user: User = Depends(get_current_user)):
    """List which Emergent users have linked Telegram chat IDs."""
    require_admin(current_user)
    chats = await db.telegram_chats.find({'active': True}, {'_id': 0}).to_list(2000)
    # Enrich with user info
    user_ids = [c['userId'] for c in chats]
    users = await db.users.find({'id': {'$in': user_ids}}, {'_id': 0, 'id': 1, 'email': 1, 'role': 1}).to_list(2000)
    by_id = {u['id']: u for u in users}
    return [{
        **c,
        'email': (by_id.get(c['userId']) or {}).get('email', ''),
        'role': (by_id.get(c['userId']) or {}).get('role', ''),
    } for c in chats]


@router.delete('/users/{user_id}')
async def unlink_user(user_id: str, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.telegram_chats.update_many({'userId': user_id}, {'$set': {'active': False}})
    return {'success': True}


# ─── Admin: delivery log ──────────────────────────────────────────────────

@router.get('/deliveries')
async def list_deliveries(limit: int = 100, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    docs = await db.telegram_deliveries.find({}, {'_id': 0}).sort('createdAt', -1).limit(min(limit, 500)).to_list(500)
    return docs


@router.get('/summary')
async def deliveries_summary(current_user: User = Depends(get_current_user)):
    """24h health snapshot for the admin dashboard. Counts delivery outcomes +
    escalation lifecycle so the admin can confirm the day's alerts went out
    without scrolling the full log."""
    require_admin(current_user)
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

    # Aggregate delivery outcomes (sent / failed / suppressed)
    pipeline = [
        {'$match': {'createdAt': {'$gte': cutoff}}},
        {'$group': {
            '_id': {
                '$cond': [
                    {'$eq': ['$status', 'sent']}, 'sent',
                    {'$cond': [
                        {'$regexMatch': {'input': '$status', 'regex': '^failed'}}, 'failed',
                        'suppressed',
                    ]},
                ],
            },
            'count': {'$sum': 1},
        }},
    ]
    buckets = {b['_id']: b['count'] async for b in db.telegram_deliveries.aggregate(pipeline)}

    # Escalation lifecycle
    tier1_total = await db.telegram_escalations.count_documents({'tier1SentAt': {'$gte': cutoff}})
    tier1_acked = await db.telegram_escalations.count_documents(
        {'tier1SentAt': {'$gte': cutoff}, 'tier1AckAt': {'$ne': None}},
    )
    tier2_fired = await db.telegram_escalations.count_documents({'tier2SentAt': {'$gte': cutoff}})
    auto_resolved = await db.telegram_escalations.count_documents(
        {'tier1SentAt': {'$gte': cutoff}, 'resolved': True},
    )

    # Active linked users (point-in-time, not 24h-bounded)
    linked_users = await db.telegram_chats.count_documents({'active': True})

    return {
        'windowHours': 24,
        'sent': buckets.get('sent', 0),
        'failed': buckets.get('failed', 0),
        'suppressed': buckets.get('suppressed', 0),
        'tier1Total': tier1_total,
        'tier1Acked': tier1_acked,
        'tier2Fired': tier2_fired,
        'autoResolved': auto_resolved,
        'linkedUsers': linked_users,
    }


@router.post('/test')
async def send_test_message(payload: dict, current_user: User = Depends(get_current_user)):
    """Send a test alert to a specific user or chat_id."""
    require_admin(current_user)
    text = (payload.get('text') or '✅ <b>Test alert from Value Plus</b>\nIf you can read this, Telegram is wired up correctly.').strip()
    if payload.get('userId'):
        ok = await tg.send_to_user(payload['userId'], text, severity=tg.SEV_CRITICAL)
        return {'sent': ok, 'target': payload['userId']}
    if payload.get('chatId'):
        ok = await tg.send_to_chat(payload['chatId'], text, severity=tg.SEV_CRITICAL)
        return {'sent': ok, 'target': payload['chatId']}
    raise HTTPException(400, 'Provide either userId or chatId')


@router.post('/test/me')
async def send_test_to_me(current_user: User = Depends(get_current_user)):
    """Send a test alert to the CURRENT user's own linked Telegram chat.

    No payload required. Useful for admins / anyone linked to verify wiring
    in 5 seconds without hunting through the linked-users table.
    """
    chat = await db.telegram_chats.find_one(
        {'userId': current_user.id, 'active': True}, {'_id': 0, 'chatId': 1},
    )
    if not chat:
        raise HTTPException(
            400,
            "You haven't linked your Telegram yet. Tap 'Link Telegram' on your dashboard first.",
        )
    text = (
        "🟢 <b>Test alert — wiring confirmed</b>\n\n"
        f"Hi <b>{current_user.email}</b>, this is a self-test from Value Plus.\n"
        "If you can read this, you'll receive operational alerts here from now on."
    )
    ok = await tg.send_to_chat(chat['chatId'], text, severity=tg.SEV_CRITICAL)
    return {'sent': bool(ok), 'chatId': chat['chatId']}


# ─── Telegram webhook (incoming /start /link <code>) ──────────────────────

@router.post('/webhook/{secret}')
async def telegram_webhook(secret: str, request: Request, background_tasks: BackgroundTasks):
    if secret != TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(403, 'Invalid webhook secret')

    update = await request.json()

    # Inline button clicks come as `callback_query` (not `message`)
    cb = update.get('callback_query')
    if cb:
        background_tasks.add_task(_handle_callback, cb)
        return {'ok': True}

    msg = update.get('message') or update.get('edited_message')
    if not msg:
        return {'ok': True}
    chat = msg.get('chat') or {}
    chat_id = chat.get('id')
    text = (msg.get('text') or '').strip()
    if not chat_id:
        return {'ok': True}

    # Schedule the handler in background to acknowledge fast
    background_tasks.add_task(_handle_incoming, chat_id, text, chat)
    return {'ok': True}


async def _handle_callback(cb: dict) -> None:
    """Handle inline-button callbacks. Currently supports `ack:<escalationId>`."""
    try:
        from services import telegram_alerts
        data = (cb.get('data') or '').strip()
        cq_id = cb.get('id')
        from_user = cb.get('from') or {}
        chat_id = str((cb.get('message') or {}).get('chat', {}).get('id') or '')

        if data.startswith('ack:'):
            escalation_id = data.split(':', 1)[1].strip()
            result = await telegram_alerts.ack_escalation(escalation_id, chat_id)
            if result:
                await tg.answer_callback_query(cq_id, '✓ Acknowledged. Tier-2 escalation cancelled.')
                # Edit the original message to remove the button
                try:
                    msg = cb.get('message') or {}
                    new_text = (msg.get('text') or '') + f"\n\n<b>✓ Acknowledged by {from_user.get('first_name', '')}</b>"
                    await tg._api_call('editMessageReplyMarkup', {
                        'chat_id': msg.get('chat', {}).get('id'),
                        'message_id': msg.get('message_id'),
                        'reply_markup': {'inline_keyboard': []},
                    })
                    await tg._api_call('sendMessage', {
                        'chat_id': msg.get('chat', {}).get('id'),
                        'text': new_text,
                        'parse_mode': 'HTML',
                    })
                except Exception:
                    pass
            else:
                await tg.answer_callback_query(cq_id, 'Already acknowledged or expired.')
            return

        # Unknown callback
        await tg.answer_callback_query(cq_id, '')
    except Exception as e:
        logger.exception('callback handler error: %s', e)


async def _handle_incoming(chat_id: int, text: str, chat: dict) -> None:
    try:
        # /start with a payload (deep link) → auto-link in one tap.
        # When a user opens `t.me/ValuePlusUPbot?start=CODE` and presses
        # "Start" in Telegram, the bot receives `"/start CODE"`.
        if text.startswith('/start'):
            parts = text.split(maxsplit=1)
            payload = parts[1].strip().upper() if len(parts) > 1 else ''
            if payload:
                await _attempt_link(chat_id, payload, chat)
                return
            await tg.send_to_chat(
                chat_id,
                "<b>Welcome to Value Plus alerts.</b>\n"
                "Open the Value Plus app → your profile → tap <b>Link my Telegram</b>. "
                "It will redirect you back here and link automatically.\n\n"
                "Already have a code? Send <code>/link CODE</code>.",
                severity=tg.SEV_CRITICAL,
            )
            return
        if text.startswith('/link'):
            parts = text.split(maxsplit=1)
            if len(parts) < 2:
                await tg.send_to_chat(chat_id, "Usage: <code>/link CODE</code>", severity=tg.SEV_CRITICAL)
                return
            code = parts[1].strip().upper()
            await _attempt_link(chat_id, code, chat)
            return
        if text.startswith('/whoami'):
            chat_link = await db.telegram_chats.find_one({'chatId': str(chat_id), 'active': True})
            if chat_link:
                u = await db.users.find_one({'id': chat_link['userId']}, {'_id': 0, 'email': 1, 'role': 1})
                if u:
                    await tg.send_to_chat(chat_id, f"You are linked as <b>{u['email']}</b> ({u['role']})", severity=tg.SEV_CRITICAL)
                    return
            await tg.send_to_chat(chat_id, "You are not linked yet. Open the Value Plus app → profile → <b>Link my Telegram</b>.", severity=tg.SEV_CRITICAL)
            return
        # Fallback
        await tg.send_to_chat(chat_id, "Commands: <code>/link CODE</code> · <code>/whoami</code>",
                              severity=tg.SEV_CRITICAL)
    except Exception as e:
        logger.exception('Telegram webhook handler error: %s', e)


async def _attempt_link(chat_id: int, code: str, chat: dict) -> None:
    """Shared linking logic for both `/start CODE` (deep link) and `/link CODE`."""
    now = datetime.now(timezone.utc).isoformat()
    entry = await db.telegram_link_codes.find_one({
        'code': code, 'usedAt': None, 'expiresAt': {'$gte': now},
    }, {'_id': 0})
    if not entry:
        # If this chat is already actively linked, don't say "invalid code" —
        # the user just re-tapped Start and Telegram re-sent the old payload.
        existing_link = await db.telegram_chats.find_one(
            {'chatId': str(chat_id), 'active': True}, {'_id': 0, 'userId': 1},
        )
        if existing_link:
            u = await db.users.find_one({'id': existing_link['userId']}, {'_id': 0, 'email': 1})
            who = u.get('email', 'your account') if u else 'your account'
            await tg.send_to_chat(
                chat_id,
                f"✅ <b>You're already linked</b> as <b>{who}</b>.\n"
                "Alerts will reach you automatically — no further action needed.",
                severity=tg.SEV_CRITICAL,
            )
            return
        await tg.send_to_chat(
            chat_id,
            "❌ <b>Invalid or expired code.</b>\n"
            "Go back to the Value Plus app → profile → tap <b>Link my Telegram</b> again to get a fresh code.",
            severity=tg.SEV_CRITICAL,
        )
        return
    # Bind chat_id to user
    await db.telegram_chats.update_one(
        {'userId': entry['userId']},
        {'$set': {
            'userId': entry['userId'],
            'chatId': str(chat_id),
            'firstName': chat.get('first_name', ''),
            'username': chat.get('username', ''),
            'active': True,
            'linkedAt': now,
        }},
        upsert=True,
    )
    await db.telegram_link_codes.update_one({'code': code}, {'$set': {'usedAt': now, 'chatId': str(chat_id)}})
    await tg.send_to_chat(
        chat_id,
        f"✅ <b>Linked successfully</b>\nYou will now receive operational alerts for <b>{entry['userEmail']}</b>.",
        severity=tg.SEV_CRITICAL,
    )


# ─── Initial webhook registration (admin trigger) ─────────────────────────

@router.post('/setup-webhook')
async def setup_webhook(payload: dict, current_user: User = Depends(get_current_user)):
    """Register the webhook URL with Telegram. Run once after deploying.

    Body: {"baseUrl": "https://yourdomain.com"}  → ends up as
    https://yourdomain.com/api/telegram/webhook/<TELEGRAM_WEBHOOK_SECRET>
    """
    require_admin(current_user)
    base = (payload.get('baseUrl') or '').rstrip('/')
    if not base.startswith('https://'):
        raise HTTPException(400, 'baseUrl must be an https URL')
    if not TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(500, 'TELEGRAM_WEBHOOK_SECRET not set')
    webhook_url = f"{base}/api/telegram/webhook/{TELEGRAM_WEBHOOK_SECRET}"
    result = await tg.set_webhook(webhook_url)
    return {'webhookUrl': webhook_url, 'telegramResponse': result}


@router.get('/me')
async def bot_me(current_user: User = Depends(get_current_user)):
    """Sanity check — returns bot username & id from Telegram."""
    require_admin(current_user)
    return await tg.get_me()
