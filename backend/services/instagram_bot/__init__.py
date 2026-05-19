"""Instagram DM Automation Bot — port of the InstaReply hybrid worker.

This package was historically a single 2.8k-line module. It's now split
into focused submodules:

    _state.py       — module-level singletons (`_bot`, `_task`, lock dict)
    _helpers.py     — constants + pure helpers (settings/time/closing detection)
    _session.py     — cookie persistence (save/load IG session)
    _messages.py    — activity log, per-thread reply log, persist+dispatch
    _locks.py       — per-thread send guard (race-condition protection)
    _reader.py      — aiohttp inbox reader (private API)
    _sender.py      — Playwright sender (headless Chromium)
    _recovery.py    — auto-recovery (error classification + pause/notify)
    _snapshot.py    — get_inbox_snapshot, reply_all_awaiting, backfill
    _core.py        — InstagramBot orchestrator class
    _lifecycle.py   — start/stop/status/autoresume + manual one-shot APIs

All previously-public names from `services.instagram_bot` are re-exported
here so external callers (routes, tests, server.py lifespan) don't need
to change their imports.

Key adaptations from the source InstaReply app:
- All persistent state is in MongoDB (`ig_config`, `ig_bot_state`,
  `ig_activity`, `ig_thread_replies`).
- Reply generation calls `services.bot_rule_engine.generate_reply`
  in-process — no HTTP round trip.
- Session-cookie storage state is materialised to a tmp file just-in-time
  for Playwright.

The bot runs as a single asyncio task launched by
`/api/bot/automation/start`. A second `Start` call returns 409.
`Stop` cancels the task cleanly.
"""
from __future__ import annotations

# Underlying shared module ref — tests that monkey-patch `_bot` use
# `bot._state._bot = ...` (see test_bot_stop_reason_and_autoresume.py).
from . import _state

# Re-export the `db` handle so tests (and any legacy code) can do
# `services.instagram_bot.db.<collection>` without importing core.database.
from core.database import db  # noqa: F401

from ._helpers import (
    _MAPS_URL_RE,
    _USEFUL_CUSTOMER_HINTS,
    _WHATSAPP_URL_RE,
    _customer_gave_useful_info,
    _find_unreplied_customer_message_sync,
    _reply_is_closing,
    ACTIVITY_MAX,
    DEFAULT_SETTINGS,
    HIGH_PRIORITY,
    IST,
    MEDIUM_PRIORITY,
    THREAD_MAX_REPLIES,
    THREAD_MAX_THREADS,
    _INFLIGHT_STALE_SECONDS,
    classify_priority,
    find_unreplied_customer_message,
    get_settings,
    is_active,
    is_thread_closed,
    is_wind_down,
    now_ist,
    reply_delay,
    typing_delay,
    logger,
)

from ._session import (
    load_session,
    materialise_session_file,
    save_cookies,
)

from ._messages import (
    _log_activity,
    _log_thread_reply,
    _persist_message_and_conversation,
    _send_reply_with_msgs,
)

from ._locks import (
    _ThreadSendGuard,
    _claim_inflight_db,
    _ensure_inflight_index,
    _get_thread_lock,
    _release_inflight_db,
    _thread_send_guard,
)

from ._reader import InboxReader
from ._sender import MessageSender

from ._recovery import (
    _RECOVERY_BROWSER_THRESHOLD,
    _RECOVERY_SEND_THRESHOLD,
    _RECOVERY_WINDOW_MIN,
    _alert_admins,
    _auto_recovery_tick,
    _classify_recovery,
    _last_recovery_ts,
    _mark_recovery,
)

from ._snapshot import (
    backfill_missing_conversations,
    get_inbox_snapshot,
    reply_all_awaiting,
)

from ._core import InstagramBot

from ._lifecycle import (
    autoresume_on_startup,
    get_status,
    manual_send_to_thread,
    run_catchup_now,
    start_bot,
    stop_bot,
)


# ─── Module-level proxies for tests that mutate singletons ─────────────
#
# Tests historically did `bot._bot = None` to force the "bot not running"
# branch of `get_status()`. With the refactor those globals live in
# `_state`, so callers should use `bot._state._bot = None`. We expose a
# read-only proxy here via PEP 562 module-level `__getattr__` so existing
# read-only accesses (e.g. `bot._thread_send_locks.clear()`) keep working
# without changes — the dict identity is shared.
def __getattr__(name):
    if name in ('_bot', '_task', '_thread_send_locks', '_thread_locks_mutex',
                '_inflight_index_ensured'):
        return getattr(_state, name)
    raise AttributeError(f"module 'instagram_bot' has no attribute {name!r}")


__all__ = [
    # singletons (via __getattr__)
    '_state',
    # constants
    'IST', 'DEFAULT_SETTINGS', 'HIGH_PRIORITY', 'MEDIUM_PRIORITY',
    'ACTIVITY_MAX', 'THREAD_MAX_REPLIES', 'THREAD_MAX_THREADS',
    '_INFLIGHT_STALE_SECONDS', '_USEFUL_CUSTOMER_HINTS',
    '_MAPS_URL_RE', '_WHATSAPP_URL_RE',
    '_RECOVERY_WINDOW_MIN', '_RECOVERY_BROWSER_THRESHOLD', '_RECOVERY_SEND_THRESHOLD',
    # helpers
    'logger', 'db',
    '_reply_is_closing', 'is_thread_closed',
    '_customer_gave_useful_info', 'find_unreplied_customer_message',
    '_find_unreplied_customer_message_sync',
    'now_ist', 'classify_priority', 'reply_delay', 'typing_delay',
    'get_settings', 'is_active', 'is_wind_down',
    # session
    'save_cookies', 'load_session', 'materialise_session_file',
    # messages / persistence
    '_log_activity', '_log_thread_reply',
    '_persist_message_and_conversation', '_send_reply_with_msgs',
    # locks
    '_ThreadSendGuard', '_thread_send_guard',
    '_get_thread_lock', '_claim_inflight_db',
    '_ensure_inflight_index', '_release_inflight_db',
    # reader / sender
    'InboxReader', 'MessageSender',
    # recovery
    '_classify_recovery', '_last_recovery_ts', '_mark_recovery',
    '_alert_admins', '_auto_recovery_tick',
    # snapshot / bulk ops
    'get_inbox_snapshot', 'reply_all_awaiting', 'backfill_missing_conversations',
    # core
    'InstagramBot',
    # lifecycle
    'start_bot', 'stop_bot', 'get_status', 'autoresume_on_startup',
    'run_catchup_now', 'manual_send_to_thread',
]
