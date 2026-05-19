"""Weekly Promoter Payout Digest — sent every Monday 9:30 AM IST via Telegram.

For each active promoter with a linked Telegram chat, builds a personalised
recap covering:
  • Last Mon→Sun activity (uploaded, PayMe'd, manager-confirmed)
  • Outstanding action items (awaiting promoter's PayMe click, with manager)
  • YTD earned total (sum of `amount` where status='manager_confirmed' this year)
  • Bank-details-missing warning (kept short so it's not nagging)

Promoters who haven't linked Telegram are gracefully skipped — no errors.
Dedupe key `weekly_payout_digest:<promoterId>:<iso-week>` prevents a re-run
within the same week from double-sending.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Tuple

from core.config import APP_BASE_URL, IST_OFFSET
from core.database import db
from services.telegram import send_to_user

logger = logging.getLogger(__name__)


# ─── Deep-link helper ─────────────────────────────────────────────────────

async def resolve_app_base_url() -> str:
    """Pick the public base URL for the deployed app, in priority order:
      1. APP_BASE_URL env var (best — deterministic, set once at deploy)
      2. db.telegram_config.appBaseUrl (auto-captured on first manual run)
      3. empty → no inline button attached (text-only digest still sent)
    """
    if APP_BASE_URL:
        return APP_BASE_URL.rstrip('/')
    cfg = await db.telegram_config.find_one({'_id': 'config'}, {'_id': 0, 'appBaseUrl': 1})
    return ((cfg or {}).get('appBaseUrl') or '').rstrip('/')


async def remember_app_base_url(origin: str) -> None:
    """Persist the admin's request Origin into telegram_config so future
    cron-runs get a working "Open Payouts" inline button without anyone
    needing to set the APP_BASE_URL env var. Idempotent — only writes
    when the new origin is different from the stored value (avoids
    flapping if the project has multiple preview URLs).

    Normalises any URL-like input to JUST scheme+host (no path/query/fragment)
    so a Referer header like `https://app.com/incharge/payouts` correctly
    persists as `https://app.com` — without this normalisation, the
    inline-keyboard URL would end up double-pathed."""
    if not origin:
        return
    from urllib.parse import urlsplit
    try:
        parsed = urlsplit(origin.strip())
    except ValueError:
        return
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return
    canonical = f'{parsed.scheme}://{parsed.netloc}'
    cfg = await db.telegram_config.find_one({'_id': 'config'}, {'_id': 0, 'appBaseUrl': 1})
    if (cfg or {}).get('appBaseUrl') == canonical:
        return
    await db.telegram_config.update_one(
        {'_id': 'config'},
        {'$set': {'appBaseUrl': canonical, 'appBaseUrlCapturedAt': datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )


def _payouts_deep_link(base_url: str) -> str:
    """Return the Promoter Dashboard URL pointing at the Payouts tab. The
    frontend reads `?tab=payouts` on mount and switches the active tab,
    then scrolls to the awaiting-pay section. See PromoterDashboard.js."""
    return f"{base_url}/promoter?tab=payouts&src=tg_digest"


def _build_inline_keyboard(base_url: str) -> Optional[dict]:
    """Inline keyboard with a single URL button. Telegram renders this
    below the message text with one-tap action — far higher click-rate
    than burying the link inside the prose."""
    if not base_url:
        return None
    return {
        'inline_keyboard': [[
            {'text': '🚀 Open Payouts', 'url': _payouts_deep_link(base_url)},
        ]],
    }


def _last_completed_week_ist() -> Tuple[str, str, date, date]:
    """Last completed Mon→Sun in IST.

    Returns:
        (start_iso_utc, end_iso_utc, w_start_date, w_end_date)
        — `start_iso_utc` and `end_iso_utc` are ISO timestamps with `+00:00`
          suffix matching how Mongo docs store dates (so str comparisons work).
        — `w_start_date` is last Monday (IST), `w_end_date` is last Sunday (IST).
    """
    now_ist = datetime.now(timezone.utc) + IST_OFFSET
    days_since_mon = now_ist.weekday()  # Mon=0 … Sun=6
    this_mon_ist_naive = (now_ist - timedelta(days=days_since_mon)).replace(
        hour=0, minute=0, second=0, microsecond=0, tzinfo=None,
    )
    last_mon_ist_naive = this_mon_ist_naive - timedelta(days=7)
    # Convert IST naive → UTC tz-aware
    start_utc = (last_mon_ist_naive - IST_OFFSET).replace(tzinfo=timezone.utc)
    end_utc = (this_mon_ist_naive - IST_OFFSET).replace(tzinfo=timezone.utc)
    w_start_d = last_mon_ist_naive.date()
    w_end_d = (this_mon_ist_naive - timedelta(days=1)).date()
    return start_utc.isoformat(), end_utc.isoformat(), w_start_d, w_end_d


def _fmt_inr(n) -> str:
    try:
        return f'₹{int(round(float(n))):,}'
    except (TypeError, ValueError):
        return '₹0'


async def build_digest_for_promoter(
    promoter_id: str,
    start_iso: str,
    end_iso: str,
    w_start: date,
    w_end: date,
) -> Optional[str]:
    """Build a Telegram HTML digest for one promoter.

    Returns None when there's nothing worth saying (no weekly activity, no
    outstanding action items, no YTD earnings, AND bank details on file).
    That's intentional — we don't want to ping every promoter every Monday
    if their week was quiet AND everything is in order.
    """
    weekly = await db.promoter_payouts.find(
        {
            'promoterId': promoter_id,
            '$or': [
                {'uploadedAt': {'$gte': start_iso, '$lt': end_iso}},
                {'promoterClickedAt': {'$gte': start_iso, '$lt': end_iso}},
                {'managerConfirmedAt': {'$gte': start_iso, '$lt': end_iso}},
            ],
        },
        {'_id': 0},
    ).to_list(200)

    outstanding = await db.promoter_payouts.find(
        {
            'promoterId': promoter_id,
            'status': {'$in': ['awaiting_promoter', 'awaiting_manager']},
        },
        {'_id': 0},
    ).to_list(200)

    # YTD = manager_confirmed sum since Jan 1 of the current calendar year (IST).
    now_ist_now = datetime.now(timezone.utc) + IST_OFFSET
    ytd_start_ist_naive = datetime(now_ist_now.year, 1, 1, 0, 0, 0)
    ytd_start_utc = (ytd_start_ist_naive - IST_OFFSET).replace(tzinfo=timezone.utc).isoformat()
    ytd_pipeline = [
        {'$match': {
            'promoterId': promoter_id,
            'status': 'manager_confirmed',
            'managerConfirmedAt': {'$gte': ytd_start_utc},
        }},
        {'$group': {'_id': None, 'total': {'$sum': '$amount'}, 'count': {'$sum': 1}}},
    ]
    ytd_doc = await db.promoter_payouts.aggregate(ytd_pipeline).to_list(1)
    ytd_total = (ytd_doc[0]['total'] if ytd_doc else 0) or 0
    ytd_count = (ytd_doc[0]['count'] if ytd_doc else 0) or 0

    bank = await db.promoter_bank_details.find_one(
        {'promoterId': promoter_id}, {'_id': 0, 'bankAccNo': 1, 'bankName': 1},
    )
    bank_on_file = bool(bank and bank.get('bankAccNo'))

    # Skip when truly nothing to say — quiet week, all clear, bank on file.
    if not weekly and not outstanding and ytd_total <= 0 and bank_on_file:
        return None

    awaiting_me = [p for p in outstanding if p['status'] == 'awaiting_promoter']
    awaiting_mgr = [p for p in outstanding if p['status'] == 'awaiting_manager']
    confirmed_week = [
        p for p in weekly
        if p.get('managerConfirmedAt') and start_iso <= p['managerConfirmedAt'] < end_iso
    ]
    new_week = [
        p for p in weekly
        if p.get('uploadedAt') and start_iso <= p['uploadedAt'] < end_iso
    ]

    # ── Compose ──────────────────────────────────────────────────────────
    lines: list[str] = []
    week_label = f"{w_start.strftime('%d %b')} – {w_end.strftime('%d %b')}"
    lines.append("📊 <b>Your Payout Digest</b>")
    lines.append(f"<i>Week of {week_label}</i>")
    lines.append('')

    if awaiting_me:
        sum_me = sum(float(p.get('amount') or 0) for p in awaiting_me)
        plural = 's' if len(awaiting_me) > 1 else ''
        lines.append(f"🔔 <b>{len(awaiting_me)} incentive{plural} waiting for your PayMe</b>")
        lines.append(f"   {_fmt_inr(sum_me)} — open the app and tap PayMe to release the payout")
        lines.append('')

    if new_week:
        sum_new = sum(float(p.get('amount') or 0) for p in new_week)
        plural = 's' if len(new_week) > 1 else ''
        lines.append(f"🆕 <b>{len(new_week)} new incentive{plural} this week</b> · {_fmt_inr(sum_new)}")
        for p in new_week[:3]:
            narr = (p.get('narration') or '')[:50]
            lines.append(f"   • {_fmt_inr(p.get('amount'))} — {narr}")
        if len(new_week) > 3:
            lines.append(f"   …and {len(new_week) - 3} more")
        lines.append('')

    if awaiting_mgr:
        sum_mgr = sum(float(p.get('amount') or 0) for p in awaiting_mgr)
        plural = 's' if len(awaiting_mgr) > 1 else ''
        lines.append(f"⏳ <b>{len(awaiting_mgr)} with your store manager</b> · {_fmt_inr(sum_mgr)}")
        lines.append('   They will confirm shortly so Accounts can release the payout.')
        lines.append('')

    if confirmed_week:
        sum_conf = sum(float(p.get('amount') or 0) for p in confirmed_week)
        plural = 's' if len(confirmed_week) > 1 else ''
        lines.append(f"✅ <b>{len(confirmed_week)} confirmed this week</b> · {_fmt_inr(sum_conf)}")
        lines.append('   Payout cleared with your manager — Accounts is on it.')
        lines.append('')

    if ytd_total > 0:
        plural = 's' if ytd_count != 1 else ''
        lines.append(f"🎯 <b>YTD earned (confirmed):</b> {_fmt_inr(ytd_total)} across {ytd_count} payout{plural}")
        lines.append('')

    if not bank_on_file:
        lines.append("⚠️ <b>Add your bank details</b> — open the app to enter them so payouts can be released.")
        lines.append('')

    lines.append("<i>Sent weekly. Reply STOP in the app's Telegram settings to unsubscribe.</i>")

    return '\n'.join(lines).strip()


async def send_weekly_digest_to_all() -> dict:
    """Cron entry-point. Fan-out the weekly digest to every active promoter
    who has linked Telegram. Returns delivery counts so the admin UI can
    show the last-run result."""
    start_iso, end_iso, w_start, w_end = _last_completed_week_ist()
    iso_week = w_start.strftime('%G-W%V')

    # Resolve deep-link base URL once for the whole batch
    base_url = await resolve_app_base_url()
    keyboard = _build_inline_keyboard(base_url)

    # Active promoters whose linked user has an active Telegram chat
    chat_user_ids = await db.telegram_chats.distinct('userId', {'active': True})
    if not chat_user_ids:
        await db.ig_activity.insert_one({  # log via existing activity collection for visibility
            'id': 'weekly_payout_digest_' + iso_week,
            'kind': 'info',
            'message': f'[PAYOUT-DIGEST] {iso_week}: skipped — no promoter has linked Telegram',
            'ts': datetime.now(timezone.utc).isoformat(),
        })
        return {
            'sent': 0, 'skipped_no_content': 0, 'totalPromoters': 0,
            'isoWeek': iso_week, 'weekStart': w_start.isoformat(), 'weekEnd': w_end.isoformat(),
            'deepLinkConfigured': bool(base_url),
            'note': 'No promoter has linked Telegram yet — nothing sent.',
        }

    promoters = await db.promoters.find(
        {'userId': {'$in': chat_user_ids}, 'status': 'active'},
        {'_id': 0, 'id': 1, 'userId': 1, 'name': 1},
    ).to_list(2000)

    sent = skipped = 0
    failures: list[dict] = []
    for p in promoters:
        try:
            text = await build_digest_for_promoter(p['id'], start_iso, end_iso, w_start, w_end)
        except Exception as e:
            logger.exception('digest build error for promoter %s: %s', p['id'], e)
            failures.append({'promoterId': p['id'], 'name': p.get('name'), 'error': str(e)[:120]})
            continue
        if not text:
            skipped += 1
            continue
        try:
            ok = await send_to_user(
                p['userId'], text,
                dedupe_key=f"weekly_payout_digest:{p['id']}:{iso_week}",
                reply_markup=keyboard,
            )
            if ok:
                sent += 1
            else:
                failures.append({'promoterId': p['id'], 'name': p.get('name'), 'error': 'send returned False (silent hours / disabled / duplicate)'})
        except Exception as e:
            logger.exception('digest send error for promoter %s: %s', p['id'], e)
            failures.append({'promoterId': p['id'], 'name': p.get('name'), 'error': str(e)[:120]})

    summary = {
        'sent': sent,
        'skipped_no_content': skipped,
        'totalPromoters': len(promoters),
        'failures': failures,
        'isoWeek': iso_week,
        'weekStart': w_start.isoformat(),
        'weekEnd': w_end.isoformat(),
        'deepLinkConfigured': bool(base_url),
    }
    # Persist the run summary so the UI can show "last run" + counts.
    await db.ig_config.update_one(
        {'_id': 'payout_digest_last_run'},
        {'$set': {
            '_id': 'payout_digest_last_run',
            'ranAt': datetime.now(timezone.utc).isoformat(),
            **summary,
        }},
        upsert=True,
    )
    logger.info('[PAYOUT-DIGEST] week=%s sent=%s skipped=%s total=%s deepLink=%s',
                iso_week, sent, skipped, len(promoters), bool(base_url))
    return summary
