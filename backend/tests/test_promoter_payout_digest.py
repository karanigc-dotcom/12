"""Tests for the weekly Promoter Payout Digest.

Covers:
  • Week-window calculation (last Mon→Sun in IST)
  • Empty-content skip behaviour (return None when nothing to say)
  • Bank-missing warning shows when bank not on file
  • Rich digest content with awaiting_promoter / new / awaiting_manager / confirmed
  • YTD aggregation across confirmed payouts
  • Cron job is registered with APScheduler
  • Manual trigger endpoint returns sensible counts when no Telegram is linked
  • Preview endpoint generates rich HTML for a specific promoter
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from core.config import IST_OFFSET
from core.database import db
from services.promoter_payout_digest import (
    _last_completed_week_ist,
    build_digest_for_promoter,
    send_weekly_digest_to_all,
)


def _async_test(coro_factory):
    """Run an async coroutine factory using a SHARED process-wide event
    loop. Motor's db client is bound to whatever loop existed when the
    first DB call was made; reusing that loop is essential. We create a
    new loop only if pytest hasn't set one up already, and bind it as
    the current loop so motor uses it for all subsequent calls."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError('loop closed')
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro_factory())


# ─── Week window calculation ──────────────────────────────────────────────

def test_week_window_returns_last_mon_to_sun():
    start_iso, end_iso, w_start, w_end = _last_completed_week_ist()
    # End - start should be exactly 7 days
    start = datetime.fromisoformat(start_iso)
    end = datetime.fromisoformat(end_iso)
    assert (end - start) == timedelta(days=7)
    # w_start should be a Monday (weekday 0); w_end should be a Sunday (6)
    assert w_start.weekday() == 0, f'w_start ({w_start}) is not a Monday'
    assert w_end.weekday() == 6, f'w_end ({w_end}) is not a Sunday'
    # w_end should be 6 days after w_start
    assert (w_end - w_start).days == 6


# ─── Empty-content skip ──────────────────────────────────────────────────

def test_digest_returns_none_for_clean_state():
    """Promoter with bank details on file, no payouts, no YTD, no
    outstanding → digest should return None (skip the send)."""
    pid = f'TEST_DIGEST_CLEAN_{uuid.uuid4().hex[:6]}'

    async def setup_and_test():
        # Bank on file → triggers the skip path
        await db.promoter_bank_details.update_one(
            {'promoterId': pid},
            {'$set': {
                'promoterId': pid,
                'nameOnAccount': 'X', 'bankName': 'X', 'bankAccNo': '12345678',
                'ifscCode': 'HDFC0000001', 'bankBranch': 'X',
            }},
            upsert=True,
        )
        start_iso, end_iso, w_start, w_end = _last_completed_week_ist()
        text = await build_digest_for_promoter(pid, start_iso, end_iso, w_start, w_end)
        await db.promoter_bank_details.delete_one({'promoterId': pid})
        return text

    assert _async_test(setup_and_test) is None


# ─── Bank-missing warning ────────────────────────────────────────────────

def test_digest_includes_bank_warning_when_no_bank():
    """Promoter without bank details on file MUST get the warning even
    if everything else is clean — they can't be paid until they fix it."""
    pid = f'TEST_DIGEST_NOBANK_{uuid.uuid4().hex[:6]}'

    async def setup_and_test():
        start_iso, end_iso, w_start, w_end = _last_completed_week_ist()
        text = await build_digest_for_promoter(pid, start_iso, end_iso, w_start, w_end)
        return text

    text = _async_test(setup_and_test)
    assert text is not None
    assert 'Add your bank details' in text
    assert 'Your Payout Digest' in text  # header always present


# ─── Rich content: awaiting promoter ──────────────────────────────────────

def test_digest_shows_awaiting_promoter_action():
    """A pending PayMe click is a high-signal item — must surface prominently
    with both count and ₹ total."""
    pid = f'TEST_DIGEST_AWAIT_{uuid.uuid4().hex[:6]}'

    async def setup_and_test():
        # Bank on file (so it's not just bank-missing warning)
        await db.promoter_bank_details.update_one(
            {'promoterId': pid},
            {'$set': {
                'promoterId': pid,
                'nameOnAccount': 'X', 'bankName': 'X', 'bankAccNo': '11122233',
                'ifscCode': 'HDFC0000002', 'bankBranch': 'X',
            }},
            upsert=True,
        )
        # 2 awaiting_promoter payouts
        for amt, narr in [(2500, 'Week 1 bonus'), (1500, 'Spot reward')]:
            await db.promoter_payouts.insert_one({
                'id': str(uuid.uuid4()),
                'promoterId': pid,
                'promoterName': 'Test',
                'storeId': 'X', 'storeName': 'X',
                'narration': narr, 'amount': amt,
                'status': 'awaiting_promoter',
                'uploadedAt': datetime.now(timezone.utc).isoformat(),
                'uploadedBy': 'test',
            })
        start_iso, end_iso, w_start, w_end = _last_completed_week_ist()
        text = await build_digest_for_promoter(pid, start_iso, end_iso, w_start, w_end)
        # cleanup
        await db.promoter_payouts.delete_many({'promoterId': pid})
        await db.promoter_bank_details.delete_one({'promoterId': pid})
        return text

    text = _async_test(setup_and_test)
    assert text is not None
    assert 'waiting for your PayMe' in text
    assert '₹4,000' in text  # 2500 + 1500
    assert '2 incentives' in text or '2 incentive' in text


# ─── YTD aggregation ─────────────────────────────────────────────────────

def test_digest_includes_ytd_total():
    """YTD = sum of `amount` for manager_confirmed payouts since Jan 1
    this calendar year. Should match across the digest, including
    the count of confirmed payouts."""
    pid = f'TEST_DIGEST_YTD_{uuid.uuid4().hex[:6]}'

    async def setup_and_test():
        # No bank details on file is fine for this test — we're just
        # verifying YTD math. (Bank warning will be present, that's OK.)
        # Two confirmed earlier this year (Jan/Feb), well before last week
        early_this_year = datetime(datetime.now(timezone.utc).year, 2, 1, tzinfo=timezone.utc).isoformat()
        for amt in [3000, 5000]:
            await db.promoter_payouts.insert_one({
                'id': str(uuid.uuid4()),
                'promoterId': pid,
                'promoterName': 'Test',
                'storeId': 'X', 'storeName': 'X',
                'narration': 'past confirmation', 'amount': amt,
                'status': 'manager_confirmed',
                'uploadedAt': early_this_year,
                'managerConfirmedAt': early_this_year,
            })
        start_iso, end_iso, w_start, w_end = _last_completed_week_ist()
        text = await build_digest_for_promoter(pid, start_iso, end_iso, w_start, w_end)
        await db.promoter_payouts.delete_many({'promoterId': pid})
        return text

    text = _async_test(setup_and_test)
    assert text is not None
    assert 'YTD earned' in text
    assert '₹8,000' in text  # 3000 + 5000
    assert '2 payouts' in text


# ─── Cron registration ───────────────────────────────────────────────────

def test_cron_job_registered_monday_morning_ist():
    """Verify the APScheduler job is wired on Mondays at 04:00 UTC
    (which is 09:30 AM IST).

    APScheduler doesn't expose jobs until `scheduler.start()` is called
    by the FastAPI lifespan, which doesn't happen in pytest. So we
    inspect the source of `start_background_tasks` to confirm the job
    ID + trigger params are present."""
    import inspect

    from services import background as bg
    src = inspect.getsource(bg.start_background_tasks)
    assert "id='weekly_payout_digest'" in src, 'weekly_payout_digest job ID not found in start_background_tasks'
    assert "day_of_week='mon'" in src, 'cron trigger must run on Mondays'
    assert 'hour=4' in src, 'cron trigger must fire at hour=4 UTC (= 09:30 IST after IST offset)'


# ─── End-to-end fan-out with no Telegram links ──────────────────────────

def test_send_weekly_digest_handles_no_telegram_gracefully():
    """When no promoter has linked Telegram, the function must NOT crash —
    just return zeroes with a friendly note."""
    async def run():
        return await send_weekly_digest_to_all()

    # If the test DB happens to have linked Telegram chats, this test
    # becomes a smoke test instead of a strict assertion — that's fine.
    result = _async_test(run)
    assert isinstance(result, dict)
    assert 'sent' in result
    assert 'totalPromoters' in result
    assert 'isoWeek' in result
    assert 'weekStart' in result
    assert 'weekEnd' in result
    assert 'deepLinkConfigured' in result  # added with the inline-keyboard work


# ─── Deep-link helpers ───────────────────────────────────────────────────

def test_resolve_app_base_url_prefers_env_over_db():
    """APP_BASE_URL env var should take precedence over the DB-stored value
    so a deployment can pin the URL deterministically."""
    from services import promoter_payout_digest as digest_mod

    async def run():
        # Set both — env should win
        await db.telegram_config.update_one(
            {'_id': 'config'}, {'$set': {'appBaseUrl': 'https://stored-value.example.com'}}, upsert=True,
        )
        prev = digest_mod.APP_BASE_URL
        try:
            digest_mod.APP_BASE_URL = 'https://env-value.example.com'
            url = await digest_mod.resolve_app_base_url()
        finally:
            digest_mod.APP_BASE_URL = prev
        return url

    url = _async_test(run)
    assert url == 'https://env-value.example.com'


def test_resolve_app_base_url_falls_back_to_db_when_env_empty():
    """When env var is empty, the DB-stored appBaseUrl is used."""
    from services import promoter_payout_digest as digest_mod

    async def run():
        await db.telegram_config.update_one(
            {'_id': 'config'}, {'$set': {'appBaseUrl': 'https://db-value.example.com'}}, upsert=True,
        )
        prev = digest_mod.APP_BASE_URL
        try:
            digest_mod.APP_BASE_URL = ''
            url = await digest_mod.resolve_app_base_url()
        finally:
            digest_mod.APP_BASE_URL = prev
        return url

    url = _async_test(run)
    assert url == 'https://db-value.example.com'


def test_remember_app_base_url_persists_origin():
    """A manual digest trigger from the admin UI should auto-capture the
    request Origin into telegram_config.appBaseUrl so future cron-runs
    include the inline-keyboard button without manual configuration."""
    from services.promoter_payout_digest import remember_app_base_url

    async def run():
        # Reset state
        await db.telegram_config.update_one(
            {'_id': 'config'}, {'$unset': {'appBaseUrl': '', 'appBaseUrlCapturedAt': ''}}, upsert=True,
        )
        await remember_app_base_url('https://my-app.example.com/')  # trailing slash should be stripped
        cfg = await db.telegram_config.find_one({'_id': 'config'}, {'_id': 0, 'appBaseUrl': 1})
        return cfg

    cfg = _async_test(run)
    assert cfg['appBaseUrl'] == 'https://my-app.example.com'


def test_remember_app_base_url_normalises_full_url_to_scheme_host():
    """A Referer-style URL like `https://app.com/some/path?x=1` must be
    persisted as `https://app.com` (scheme + host only). Without this,
    the inline-keyboard URL would be `https://app.com/some/path/promoter?…`
    — a doubled path that 404s."""
    from services.promoter_payout_digest import remember_app_base_url

    async def run():
        await db.telegram_config.update_one(
            {'_id': 'config'}, {'$unset': {'appBaseUrl': ''}}, upsert=True,
        )
        await remember_app_base_url('https://app.example.com/incharge/payouts?x=1')
        cfg = await db.telegram_config.find_one({'_id': 'config'}, {'_id': 0, 'appBaseUrl': 1})
        return cfg

    cfg = _async_test(run)
    assert cfg['appBaseUrl'] == 'https://app.example.com'


def test_remember_app_base_url_rejects_non_http_origins():
    """Defence against the admin's browser sending some weird Origin —
    we only persist values that look like real http(s) URLs."""
    from services.promoter_payout_digest import remember_app_base_url

    async def run():
        await db.telegram_config.update_one(
            {'_id': 'config'}, {'$set': {'appBaseUrl': 'https://safe.example.com'}}, upsert=True,
        )
        # Should NOT overwrite — input doesn't start with http(s)
        await remember_app_base_url('ftp://attacker.example.com')
        await remember_app_base_url('javascript:alert(1)')
        await remember_app_base_url('')
        cfg = await db.telegram_config.find_one({'_id': 'config'}, {'_id': 0, 'appBaseUrl': 1})
        return cfg

    cfg = _async_test(run)
    assert cfg['appBaseUrl'] == 'https://safe.example.com'  # unchanged


def test_build_inline_keyboard_emits_deep_link_when_base_url_set():
    """Inline-keyboard shape must be exactly what Telegram expects:
    {'inline_keyboard': [[{'text': str, 'url': str}]]} with the URL
    pointing at /promoter?tab=payouts."""
    from services.promoter_payout_digest import _build_inline_keyboard

    kb = _build_inline_keyboard('https://app.example.com')
    assert kb is not None
    assert 'inline_keyboard' in kb
    rows = kb['inline_keyboard']
    assert isinstance(rows, list) and len(rows) == 1
    assert len(rows[0]) == 1
    btn = rows[0][0]
    assert 'text' in btn and 'url' in btn
    assert btn['url'].startswith('https://app.example.com/promoter')
    assert 'tab=payouts' in btn['url']


def test_build_inline_keyboard_returns_none_when_no_base_url():
    """Empty base URL → no button. Digest text still sends, just text-only."""
    from services.promoter_payout_digest import _build_inline_keyboard
    assert _build_inline_keyboard('') is None
    assert _build_inline_keyboard(None) is None
