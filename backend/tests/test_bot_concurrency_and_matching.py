"""Regression tests for the two bugs reported on Feb 23, 2026:

  1. Race condition — five code paths (live loop, startup catchup, manual
     catchup, reply-all-awaiting, manual single send) could all pick the
     same IG thread concurrently and produce duplicate replies.

  2. `_pick_best_store` ignored every store field except `name` /
     `storeId`. Customers saying "Agra" never matched a store whose
     `city` field was "Agra" (with `name` being e.g. "Sanjay Place"),
     leading the bot to keep asking "Which city?" and then dumping a
     multi-store directory.

Tests below pin both fixes in place. Pattern follows existing tests in
this folder — sync test functions wrapping `asyncio.run()` for async
assertions; we share a single event loop per test to avoid Motor's
"attached to a different loop" errors.
"""
import asyncio
import sys
import pytest
from datetime import datetime, timezone, timedelta

from services import instagram_bot as bot
from services.bot_rule_engine import _pick_best_store, _extract_city_candidates


# ─── _pick_best_store: city / fuzzy / context tests ──────────────────────

_STORES_FIXTURE = [
    {'storeId': 'AGR1', 'name': 'Sanjay Place', 'city': 'Agra', 'state': 'Uttar Pradesh'},
    {'storeId': 'LKO1', 'name': 'GOMTI NAGAR', 'city': 'Lucknow', 'state': 'Uttar Pradesh'},
    {'storeId': 'LKO2', 'name': 'Hazratganj Showroom', 'city': 'Lucknow', 'state': 'Uttar Pradesh'},
    {'storeId': 'BRL1', 'name': 'Brl (DD Puram)', 'city': 'Bareilly', 'state': 'Uttar Pradesh'},
    {'storeId': 'JPR1', 'name': 'C Scheme', 'city': 'Jaipur', 'state': 'Rajasthan'},
    {'storeId': 'KOL1', 'name': 'New Town', 'city': 'Kolkata', 'state': 'West Bengal'},
    {'storeId': 'DDN1', 'name': 'Rajpur Road', 'city': 'Dehradun', 'state': 'Uttarakhand'},
]


def test_pick_store_city_only_input_capitalized():
    """The reported bug: customer types just 'Agra' → must match the
    Agra store even when 'Agra' is on the `city` field, not in `name`."""
    m = _pick_best_store(_STORES_FIXTURE, 'Agra')
    assert m is not None and m['city'] == 'Agra'


def test_pick_store_lowercase():
    m = _pick_best_store(_STORES_FIXTURE, 'agra')
    assert m is not None and m['city'] == 'Agra'


def test_pick_store_in_sentence():
    m = _pick_best_store(_STORES_FIXTURE, 'I am from Agra')
    assert m is not None and m['city'] == 'Agra'


def test_pick_store_typo_single_letter():
    """Fuzzy matching: 'Agraa' → 'Agra'."""
    m = _pick_best_store(_STORES_FIXTURE, 'Agraa')
    assert m is not None and m['city'] == 'Agra'


def test_pick_store_typo_prefix():
    """Fuzzy matching: 'bareli' (6 chars) → 'bareilly' (8 chars)."""
    m = _pick_best_store(_STORES_FIXTURE, 'bareli')
    assert m is not None and m['city'] == 'Bareilly'


def test_pick_store_multistore_city_picks_one():
    """Lucknow has 2 stores in fixture — must return ONE."""
    m = _pick_best_store(_STORES_FIXTURE, 'Lucknow')
    assert m is not None and m['city'] == 'Lucknow'


def test_pick_store_state_alias():
    """'UP' → any UP store (first one)."""
    m = _pick_best_store(_STORES_FIXTURE, 'UP')
    assert m is not None and 'Uttar Pradesh' in m['state']


def test_pick_store_state_full_name():
    m = _pick_best_store(_STORES_FIXTURE, 'Rajasthan')
    assert m is not None and m['state'] == 'Rajasthan'


def test_pick_store_area_match():
    """'hazratganj' is an `area`/name token, not a `city`. Must still match."""
    m = _pick_best_store(_STORES_FIXTURE, 'hazratganj')
    assert m is not None and 'Hazratganj' in m['name']


def test_pick_store_direct_name_substring():
    m = _pick_best_store(_STORES_FIXTURE, 'Sanjay Place')
    assert m is not None and m['name'] == 'Sanjay Place'


def test_pick_store_no_signal_returns_none():
    """Customer says only 'hi' / 'ok' — without history, return None so
    the bot asks the question. This is the desired behaviour."""
    assert _pick_best_store(_STORES_FIXTURE, 'hi') is None
    assert _pick_best_store(_STORES_FIXTURE, 'thanks') is None
    assert _pick_best_store(_STORES_FIXTURE, 'ok thanks bhai') is None


def test_pick_store_unrelated_city_returns_none():
    """No store in 'mumbai' → must NOT fuzz-match into Bareilly/etc."""
    assert _pick_best_store(_STORES_FIXTURE, 'mumbai') is None
    assert _pick_best_store(_STORES_FIXTURE, 'delhi') is None
    assert _pick_best_store(_STORES_FIXTURE, 'chennai') is None


def test_pick_store_uses_conversation_context():
    """The customer said 'agra' earlier in the thread; current msg is 'ok'.
    The matcher must scan back through `conversation_history` for context."""
    history = [
        {'role': 'user', 'text': 'i want store in agra'},
        {'role': 'bot', 'text': 'great — here it is...'},
        {'role': 'user', 'text': 'ok'},
    ]
    m = _pick_best_store(_STORES_FIXTURE, 'ok', conversation_history=history)
    assert m is not None and m['city'] == 'Agra'


def test_pick_store_empty_stores_returns_none():
    assert _pick_best_store([], 'agra') is None
    assert _pick_best_store(None, 'agra') is None


def test_extract_city_candidates_strips_stopwords():
    """Verify the helper drops noise tokens but keeps city names."""
    out = _extract_city_candidates('I want to visit the store at Sanjay Place in Agra')
    assert 'agra' in out
    assert 'sanjay' in out
    assert 'store' not in out  # in _STOP_WORDS — should NOT appear


# ─── _thread_send_guard: concurrency tests ────────────────────────────────

def _async_test(coro_fn):
    """Run an async test function on a SHARED event loop. Motor caches its
    loop on first use; switching loops mid-session crashes with
    'Event loop is closed'. The pattern other tests in this folder use
    is to share one loop across all assertions in the test module."""
    loop = asyncio.get_event_loop() if not asyncio.get_event_loop().is_closed() else None
    if loop is None or loop.is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro_fn())


async def _cleanup(tid_prefix: str = 'test_'):
    bot._thread_send_locks.clear()
    await bot.db.ig_thread_replies.delete_many({'threadId': {'$regex': f'^{tid_prefix}'}})


def test_guard_serialises_concurrent_callers():
    """Three coroutines try to enter the guard for the same thread
    simultaneously. Exactly ONE must succeed; the other two must skip."""
    async def run():
        await _cleanup()
        tid = 'test_concurrency_serialise_1'
        enter_results: list[bool] = []

        async def worker(idx: int):
            async with bot._thread_send_guard(tid, f'worker-{idx}') as g:
                enter_results.append(g.entered)
                if g.entered:
                    # Hold the lock long enough that any racing caller sees it locked
                    await asyncio.sleep(0.3)

        await asyncio.gather(worker(1), worker(2), worker(3))
        await _cleanup()
        return enter_results

    results = _async_test(run)
    assert sum(1 for x in results if x) == 1, f'Expected 1 winner, got results={results}'
    assert sum(1 for x in results if not x) == 2


def test_guard_releases_after_use():
    """After one caller exits the guard cleanly, the next caller must be
    able to enter (sequential, not concurrent)."""
    async def run():
        await _cleanup()
        tid = 'test_concurrency_release_1'
        async with bot._thread_send_guard(tid, 'first') as g1:
            entered_1 = g1.entered
        async with bot._thread_send_guard(tid, 'second') as g2:
            entered_2 = g2.entered
        await _cleanup()
        return entered_1, entered_2

    e1, e2 = _async_test(run)
    assert e1 is True
    assert e2 is True


def test_guard_releases_db_flag_on_exit():
    """The `ig_thread_replies.inFlight` flag must be cleared after the
    context manager exits."""
    async def run():
        await _cleanup()
        tid = 'test_concurrency_db_release_1'
        async with bot._thread_send_guard(tid, 'owner') as g:
            entered = g.entered
            doc_in = await bot.db.ig_thread_replies.find_one({'threadId': tid})
        doc_after = await bot.db.ig_thread_replies.find_one({'threadId': tid})
        await _cleanup()
        return entered, doc_in, doc_after

    entered, doc_in, doc_after = _async_test(run)
    assert entered is True
    assert doc_in is not None and doc_in.get('inFlight') is True
    assert doc_after is not None and doc_after.get('inFlight') is False


def test_guard_releases_on_exception():
    """If the wrapped block raises, the guard must still release the lock
    and clear the DB flag so the next caller can proceed."""
    async def run():
        await _cleanup()
        tid = 'test_concurrency_exception_1'
        raised = False
        try:
            async with bot._thread_send_guard(tid, 'crasher'):
                raise ValueError('simulated send failure')
        except ValueError:
            raised = True
        # And the next caller must be able to acquire
        async with bot._thread_send_guard(tid, 'next') as g:
            next_entered = g.entered
        await _cleanup()
        return raised, next_entered

    raised, next_entered = _async_test(run)
    assert raised is True
    assert next_entered is True


def test_guard_releases_stale_claims():
    """If the DB has a 120s-old inFlight claim, the next caller must be
    able to override it (assumes the original holder crashed)."""
    async def run():
        await _cleanup()
        tid = 'test_concurrency_stale_1'
        stale_ts = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
        await bot.db.ig_thread_replies.insert_one({
            'threadId': tid, 'replies': [],
            'inFlight': True, 'inFlightSince': stale_ts, 'inFlightOwner': 'crashed-worker',
        })
        async with bot._thread_send_guard(tid, 'recovery') as g:
            entered = g.entered
        await _cleanup()
        return entered

    assert _async_test(run) is True


def test_guard_blocks_active_non_stale_claim():
    """If the DB has an inFlight claim younger than 90s, a new caller
    must be locked out (entered=False)."""
    async def run():
        await _cleanup()
        tid = 'test_concurrency_active_claim_1'
        fresh_ts = datetime.now(timezone.utc).isoformat()
        await bot.db.ig_thread_replies.insert_one({
            'threadId': tid, 'replies': [],
            'inFlight': True, 'inFlightSince': fresh_ts, 'inFlightOwner': 'active-worker',
        })
        async with bot._thread_send_guard(tid, 'second-attempt') as g:
            entered = g.entered
        await _cleanup()
        return entered

    assert _async_test(run) is False


def test_guard_handles_empty_thread_id():
    """Empty thread_id must not crash the guard (degrades to no-op)."""
    async def run():
        async with bot._thread_send_guard('', 'noop') as g:
            return g.entered

    assert _async_test(run) is False
