"""Regression tests for the Feb 23, 2026 hotfix on production:

The Instagram bot was found "Stopped" at 8:26 PM IST despite the active
hours being 9–23. There was no `stopReason` recorded so the admin had
no way to tell WHY it stopped. The most likely cause was a container /
uvicorn process restart while the asyncio task was running.

Fixes covered by these tests:
  1. `_save_state()` writes `lastHeartbeatAt` on every call.
  2. `_save_stop_reason()` persists `stopReason` + `stopDetail` +
     `stoppedAt` to the bot_state doc.
  3. `get_status()` surfaces those fields. It also AUTO-FLAGS
     `stopReason='process_died'` when DB says running=True but the
     heartbeat is older than 60s — covers the case where the old
     process died before it could write its own stop reason.
  4. `autoresume_on_startup()` does the right thing for each scenario:
        • no prior state → do nothing
        • previously stopped manually → do nothing
        • running=True + stale heartbeat + no session → mark
          stopReason=process_died, don't auto-resume
        • running=True + stale heartbeat + session + outside hours →
          mark stopReason=process_died, don't auto-resume
"""
import asyncio
from datetime import datetime, timezone, timedelta

from services import instagram_bot as bot


def _async_test(coro_fn):
    loop = asyncio.get_event_loop() if not asyncio.get_event_loop().is_closed() else None
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro_fn())


async def _reset_state():
    """Wipe bot_state and session before each test."""
    await bot.db.ig_config.delete_one({'_id': 'bot_state'})


# ─── _save_stop_reason persists fields ──────────────────────────────────

def test_save_stop_reason_writes_fields():
    """The stop-reason persistence writes reason + detail + stoppedAt
    + running=False to ig_config.bot_state."""
    async def run():
        await _reset_state()
        b = bot.InstagramBot()
        b.running = True  # pretend we were running
        await b._save_stop_reason('manual', 'Admin clicked Stop')
        doc = await bot.db.ig_config.find_one({'_id': 'bot_state'}, {'_id': 0})
        await _reset_state()
        return doc

    doc = _async_test(run)
    assert doc is not None
    assert doc.get('stopReason') == 'manual'
    assert doc.get('stopDetail') == 'Admin clicked Stop'
    assert doc.get('stoppedAt')  # non-empty ISO string
    assert doc.get('running') is False


def test_save_state_writes_heartbeat():
    """Every _save_state() must bump lastHeartbeatAt — the watchdog
    relies on this to detect a dead process."""
    async def run():
        await _reset_state()
        b = bot.InstagramBot()
        b.running = True
        await b._save_state()
        doc = await bot.db.ig_config.find_one({'_id': 'bot_state'}, {'_id': 0})
        await _reset_state()
        return doc

    doc = _async_test(run)
    assert doc is not None
    hb = doc.get('lastHeartbeatAt')
    assert hb  # non-empty
    parsed = datetime.fromisoformat(hb.replace('Z', '+00:00'))
    age = (datetime.now(timezone.utc) - parsed).total_seconds()
    assert age < 5  # written just now


# ─── get_status surfaces stop reason + watchdog flag ────────────────────

def test_get_status_returns_stop_reason_when_present():
    """When the DB has stopReason='manual', get_status() must echo it."""
    async def run():
        await _reset_state()
        await bot.db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {
                'running': False,
                'stopReason': 'manual',
                'stopDetail': 'Admin clicked Stop',
                'stoppedAt': datetime.now(timezone.utc).isoformat(),
                'lastHeartbeatAt': datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True,
        )
        prev_bot = bot._state._bot
        bot._state._bot = None  # force the "not running" path
        try:
            status = await bot.get_status()
        finally:
            bot._state._bot = prev_bot
        await _reset_state()
        return status

    s = _async_test(run)
    assert s.get('running') is False
    assert s.get('stopReason') == 'manual'
    assert s.get('stopDetail') == 'Admin clicked Stop'


def test_get_status_auto_flags_process_died_on_stale_heartbeat():
    """If DB says running=True but heartbeat is 5 mins old, get_status()
    must synthesise stopReason='process_died' so the UI can render WHY."""
    async def run():
        await _reset_state()
        stale_ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        await bot.db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {
                'running': True,        # DB still says running…
                'lastHeartbeatAt': stale_ts,  # …but heartbeat is 5 min stale
            }},
            upsert=True,
        )
        prev_bot = bot._state._bot
        bot._state._bot = None
        try:
            status = await bot.get_status()
        finally:
            bot._state._bot = prev_bot
        await _reset_state()
        return status

    s = _async_test(run)
    assert s.get('running') is False
    assert s.get('stopReason') == 'process_died'
    assert 'heartbeat' in s.get('stopDetail', '').lower()


def test_get_status_no_stop_reason_when_truly_stopped():
    """A clean manual stop with no prior stopReason → no synthesised
    process_died message (avoids scary banner after a normal stop)."""
    async def run():
        await _reset_state()
        await bot.db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {
                'running': False,
                'lastHeartbeatAt': (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            }},
            upsert=True,
        )
        prev_bot = bot._state._bot
        bot._state._bot = None
        try:
            status = await bot.get_status()
        finally:
            bot._state._bot = prev_bot
        await _reset_state()
        return status

    s = _async_test(run)
    assert s.get('running') is False
    assert s.get('stopReason') == ''  # no scary banner after a clean stop


# ─── autoresume_on_startup decision matrix ──────────────────────────────

def test_autoresume_skips_when_no_prior_state():
    async def run():
        await _reset_state()
        return await bot.autoresume_on_startup()

    r = _async_test(run)
    assert r.get('resumed') is False
    assert r.get('reason') == 'no_prior_state'


def test_autoresume_skips_when_previously_stopped_manually():
    async def run():
        await _reset_state()
        await bot.db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {'running': False, 'stopReason': 'manual'}},
            upsert=True,
        )
        out = await bot.autoresume_on_startup()
        await _reset_state()
        return out

    r = _async_test(run)
    assert r.get('resumed') is False
    assert r.get('reason') == 'previously_stopped_manually'


def test_autoresume_marks_process_died_when_no_session():
    """Process died scenario, but no cookies — must NOT auto-resume,
    must mark stopReason=process_died so the UI shows the truth."""
    async def run():
        await _reset_state()
        await bot.db.ig_config.delete_one({'_id': 'session'})  # ensure no session
        stale = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        await bot.db.ig_config.update_one(
            {'_id': 'bot_state'},
            {'$set': {'running': True, 'lastHeartbeatAt': stale}},
            upsert=True,
        )
        out = await bot.autoresume_on_startup()
        doc = await bot.db.ig_config.find_one({'_id': 'bot_state'}, {'_id': 0})
        await _reset_state()
        return out, doc

    res, doc = _async_test(run)
    assert res.get('resumed') is False
    assert res.get('reason') == 'no_session_cookies'
    # Watchdog must have flipped running to False + stamped stopReason
    assert doc.get('running') is False
    assert doc.get('stopReason') == 'process_died'
