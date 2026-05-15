"""Telegram Bot service — centralised outbound alerts + delivery logging.

Design:
- We only SEND messages (no command interpreter beyond /start and /link <code>).
- Rate-limit aware: respect Telegram's 429 retry_after.
- Delivery log + retry queue stored in `db.telegram_deliveries`.
- Silent-hours and severity gates honoured via the `severity` parameter +
  the admin-configurable settings stored in `db.telegram_config`.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone, time
from typing import Optional

import httpx

from core.config import TELEGRAM_BOT_TOKEN, IST_OFFSET
from core.database import db

logger = logging.getLogger(__name__)

_API = 'https://api.telegram.org/bot{token}/{method}'

# Severity hierarchy. Silent hours suppress anything with severity < CRITICAL.
SEV_INFO = 'info'
SEV_WARN = 'warn'
SEV_CRITICAL = 'critical'
_SEV_RANK = {SEV_INFO: 0, SEV_WARN: 1, SEV_CRITICAL: 2}


# ─── Configuration ────────────────────────────────────────────────────────

async def get_settings() -> dict:
    """Admin-tunable settings, with safe defaults if no doc exists."""
    doc = await db.telegram_config.find_one({'_id': 'config'}) or {}
    return {
        'enabled': doc.get('enabled', True),
        # Minutes after deadline before notifying the reporting head (Tier 1)
        'escalationDelayMinutes': int(doc.get('escalationDelayMinutes', 15)),
        # Minutes after Tier-1 alert (without head ack) before escalating to admins
        # and power retailers (Tier 2)
        'tier2EscalationDelayMinutes': int(doc.get('tier2EscalationDelayMinutes', 60)),
        # Minutes before deadline for the pre-deadline reminder
        'reminderLeadMinutes': int(doc.get('reminderLeadMinutes', 30)),
        # Silent hours (IST). During silent hours, only severity=critical goes out.
        'silentHoursStartIst': doc.get('silentHoursStartIst', '22:00'),
        'silentHoursEndIst': doc.get('silentHoursEndIst', '07:00'),
        # Master "Operations" group chat ID (optional)
        'opsGroupChatId': doc.get('opsGroupChatId', ''),
    }


async def is_silent_now(settings: dict = None) -> bool:
    """Return True if current IST time falls inside the silent-hours window."""
    settings = settings or await get_settings()
    try:
        start = time.fromisoformat(settings['silentHoursStartIst'])
        end = time.fromisoformat(settings['silentHoursEndIst'])
    except (KeyError, ValueError):
        return False
    now_ist = (datetime.now(timezone.utc) + IST_OFFSET).time()
    if start <= end:
        return start <= now_ist <= end
    # Wraps midnight (e.g. 22:00 → 07:00)
    return now_ist >= start or now_ist <= end


# ─── Core HTTP ────────────────────────────────────────────────────────────

async def _api_call(method: str, payload: dict, timeout: float = 10.0) -> dict:
    """Call Telegram Bot API. Handles 429 retry-after up to 3 attempts."""
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError('TELEGRAM_BOT_TOKEN not configured')
    url = _API.format(token=TELEGRAM_BOT_TOKEN, method=method)
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.post(url, json=payload)
            if r.status_code == 429:
                retry_after = (r.json().get('parameters') or {}).get('retry_after', 1)
                await asyncio.sleep(min(retry_after, 30))
                continue
            data = r.json()
            if not data.get('ok'):
                raise RuntimeError(f"Telegram API error: {data}")
            return data['result']
        except Exception as e:
            last_exc = e
            await asyncio.sleep(0.5 * (2 ** attempt))
    raise last_exc or RuntimeError('Telegram API call failed')


# ─── Public send helpers ──────────────────────────────────────────────────

async def send_to_chat(chat_id: int | str, text: str,
                       severity: str = SEV_INFO,
                       dedupe_key: Optional[str] = None,
                       parse_mode: str = 'HTML',
                       reply_markup: Optional[dict] = None) -> bool:
    """Send a message to a single chat_id.

    `dedupe_key` (optional): if a delivery with this key was already sent in the
    last 24h, this call is a no-op. Prevents duplicate alert spam.

    `reply_markup` (optional): Telegram inline keyboard for one-tap actions, e.g.
        {'inline_keyboard': [[{'text': '✓ Acknowledge', 'callback_data': 'ack:<id>'}]]}

    Honours silent-hours unless severity=critical.
    """
    settings = await get_settings()
    if not settings['enabled'] or not TELEGRAM_BOT_TOKEN:
        return False

    if dedupe_key:
        cutoff = (datetime.now(timezone.utc) - _timedelta_hours(24)).isoformat()
        existing = await db.telegram_deliveries.find_one({
            'dedupeKey': dedupe_key, 'createdAt': {'$gte': cutoff},
        }, {'_id': 1})
        if existing:
            return False

    if _SEV_RANK.get(severity, 0) < _SEV_RANK[SEV_CRITICAL]:
        if await is_silent_now(settings):
            await _log_delivery(chat_id, text, severity, dedupe_key, status='suppressed_silent_hours')
            return False

    payload = {
        'chat_id': chat_id, 'text': text,
        'parse_mode': parse_mode, 'disable_web_page_preview': True,
    }
    if reply_markup:
        payload['reply_markup'] = reply_markup
    try:
        await _api_call('sendMessage', payload)
        await _log_delivery(chat_id, text, severity, dedupe_key, status='sent')
        return True
    except Exception as e:
        logger.warning('Telegram send failed to %s: %s', chat_id, e)
        await _log_delivery(chat_id, text, severity, dedupe_key, status=f'failed: {e}')
        return False


async def answer_callback_query(callback_query_id: str, text: str = '') -> None:
    """Dismiss the spinner on an inline-button click. Show optional toast text."""
    try:
        await _api_call('answerCallbackQuery', {
            'callback_query_id': callback_query_id,
            'text': text[:200],
            'show_alert': False,
        })
    except Exception as e:
        logger.debug('answerCallbackQuery failed: %s', e)


async def send_to_user(user_id: str, text: str, **kwargs) -> bool:
    """Send to a registered Emergent user (looks up their linked Telegram chat_id)."""
    chat = await db.telegram_chats.find_one({'userId': user_id, 'active': True})
    if not chat:
        return False
    return await send_to_chat(chat['chatId'], text, **kwargs)

async def send_to_users(user_ids: list[str], text: str, **kwargs) -> int:
    """Fan-out: send the same text to many users; respects per-chat 1msg/sec.
    Returns the number of successful deliveries."""
    delivered = 0
    for uid in user_ids:
        ok = await send_to_user(uid, text, **kwargs)
        if ok:
            delivered += 1
            await asyncio.sleep(0.05)  # gentle pacing
    return delivered


# ─── Delivery log ────────────────────────────────────────────────────────

async def _log_delivery(chat_id, text: str, severity: str,
                        dedupe_key: Optional[str], status: str) -> None:
    await db.telegram_deliveries.insert_one({
        'chatId': str(chat_id),
        'text': text[:2000],  # cap stored size
        'severity': severity,
        'dedupeKey': dedupe_key,
        'status': status,
        'createdAt': datetime.now(timezone.utc).isoformat(),
    })


def _timedelta_hours(h: int):
    from datetime import timedelta
    return timedelta(hours=h)


# ─── Webhook helpers ──────────────────────────────────────────────────────

async def set_webhook(webhook_url: str) -> dict:
    """Register webhook URL with Telegram. Idempotent."""
    return await _api_call('setWebhook', {
        'url': webhook_url,
        'allowed_updates': ['message', 'callback_query'],
        'drop_pending_updates': True,
    })


async def delete_webhook() -> dict:
    return await _api_call('deleteWebhook', {})


async def get_me() -> dict:
    return await _api_call('getMe', {})
