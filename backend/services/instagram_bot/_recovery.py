"""Auto-recovery — inspects recent error patterns and reacts.

Called once per main-loop iteration from `InstagramBot._loop`. All
recovery actions are idempotent and bounded by per-action cooldowns
stored in `ig_config.bot_recovery`.

Telegram alerts go through `services.telegram.send_to_users` so the
existing severity/silent-hours machinery applies — except SESSION
issues, which always bypass silent hours (every minute the bot is
paused, customer DMs pile up).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, TYPE_CHECKING

from core.database import db

from ._helpers import IST
from ._messages import _log_activity
from ._sender import MessageSender

if TYPE_CHECKING:
    from ._core import InstagramBot  # noqa: F401

logger = logging.getLogger('instagram_bot')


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


async def _auto_recovery_tick(bot_instance: 'InstagramBot') -> None:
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
