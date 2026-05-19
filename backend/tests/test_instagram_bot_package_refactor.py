"""Regression test for the Feb 26, 2026 refactor that split the
monolithic `services/instagram_bot.py` (~2.8k lines) into a package
with 11 focused submodules.

These tests pin the public API surface in place so a future
restructure can't silently break route handlers, tests, or server
lifespan that depend on `from services import instagram_bot as bot`.
"""
from __future__ import annotations

import asyncio
import inspect

from services import instagram_bot as bot


# ─── Package structure ──────────────────────────────────────────────────

def test_package_is_a_package_not_a_module():
    """`services.instagram_bot` must be a PACKAGE (directory with
    __init__.py), not a single .py file. The refactor moved everything
    into submodules — if someone reverts to a flat .py the import
    path stays the same but we lose the modular structure."""
    assert hasattr(bot, '__path__'), 'instagram_bot should be a package (has __path__)'


def test_all_expected_submodules_present():
    """The 11 submodules created by the refactor must all be importable
    directly. If one disappears we lose a logical boundary and the
    refactor's purpose is undone."""
    expected_modules = [
        '_state', '_helpers', '_session', '_messages', '_locks',
        '_reader', '_sender', '_recovery', '_snapshot',
        '_core', '_lifecycle',
    ]
    for sub in expected_modules:
        mod = __import__(f'services.instagram_bot.{sub}', fromlist=[sub])
        assert mod is not None, f'{sub} module not importable'


# ─── Public API surface — every name routes/tests/server depend on ──────

def test_lifecycle_functions_present():
    """The six lifecycle entry points must remain top-level on the
    package. Routes call these via `bot.<name>` — renaming any of them
    breaks deployment."""
    for name in ('start_bot', 'stop_bot', 'get_status',
                 'autoresume_on_startup',
                 'run_catchup_now', 'manual_send_to_thread'):
        fn = getattr(bot, name, None)
        assert fn is not None, f'lifecycle function {name!r} missing'
        assert inspect.iscoroutinefunction(fn), f'{name} must be async'


def test_snapshot_functions_present():
    """get_inbox_snapshot / reply_all_awaiting / backfill_missing_conversations
    are referenced from `routes/bot_automation.py`."""
    for name in ('get_inbox_snapshot', 'reply_all_awaiting', 'backfill_missing_conversations'):
        fn = getattr(bot, name, None)
        assert fn is not None, f'snapshot function {name!r} missing'
        assert inspect.iscoroutinefunction(fn)


def test_session_functions_present():
    """save_cookies / load_session is used by route handlers."""
    assert inspect.iscoroutinefunction(bot.save_cookies)
    assert inspect.iscoroutinefunction(bot.load_session)


def test_classes_present():
    """InstagramBot, InboxReader, MessageSender are used by tests +
    routes (`from services.instagram_bot import MessageSender`)."""
    assert inspect.isclass(bot.InstagramBot)
    assert inspect.isclass(bot.InboxReader)
    assert inspect.isclass(bot.MessageSender)


def test_private_helpers_re_exported_for_tests():
    """Existing pytest suite imports these — pin them."""
    for name in ('_reply_is_closing', '_customer_gave_useful_info',
                 '_classify_recovery', '_thread_send_guard',
                 'find_unreplied_customer_message',
                 '_log_activity', '_send_reply_with_msgs'):
        assert hasattr(bot, name), f'{name!r} not re-exported from instagram_bot'


def test_db_re_exported():
    """Tests do `bot.db.ig_thread_replies.find_one(...)`. The `db`
    handle must remain accessible at the package level."""
    assert bot.db is not None
    assert hasattr(bot.db, 'ig_thread_replies')
    assert hasattr(bot.db, 'ig_config')


def test_state_module_holds_singletons():
    """The `_state` submodule must hold the mutable singletons (`_bot`,
    `_task`, `_thread_send_locks`). Lifecycle functions mutate
    `_state._bot` directly; the dict-ref must be shared (not copied)
    so other modules observe the change."""
    assert hasattr(bot._state, '_bot')
    assert hasattr(bot._state, '_task')
    assert hasattr(bot._state, '_thread_send_locks')
    assert hasattr(bot._state, '_thread_locks_mutex')
    # Dict identity sharing — package-level access must return the
    # same dict object as the _state module attribute.
    assert bot._thread_send_locks is bot._state._thread_send_locks


def test_thread_send_guard_is_context_manager():
    """`bot._thread_send_guard(tid, src)` returns an async ctx manager.
    The 5 race-prone paths use this — pin the contract."""
    g = bot._thread_send_guard('refactor_smoke_test', 'pytest')
    assert hasattr(g, '__aenter__')
    assert hasattr(g, '__aexit__')


def test_constants_re_exported():
    """Constants used by route handlers / tests."""
    assert isinstance(bot.IST, type(bot.IST))   # zoneinfo
    assert isinstance(bot.DEFAULT_SETTINGS, dict)
    assert 'startHour' in bot.DEFAULT_SETTINGS
    assert isinstance(bot.HIGH_PRIORITY, list)
    assert isinstance(bot.MEDIUM_PRIORITY, list)
    assert isinstance(bot._INFLIGHT_STALE_SECONDS, int)


# ─── Wiring smoke test — module routes call this on every request ──────

def test_get_status_runs_against_real_db():
    """`get_status()` is called by `routes/bot_automation.py` on every
    /status hit. Must run without exceptions even with no prior bot
    state. Returns a dict with at minimum `running`, `sessionExists`,
    and `status` keys."""
    async def run():
        return await bot.get_status()
    s = asyncio.get_event_loop().run_until_complete(run()) if asyncio.get_event_loop().is_closed() is False else asyncio.run(run())
    assert isinstance(s, dict)
    assert 'running' in s
    assert 'sessionExists' in s
    assert 'status' in s
