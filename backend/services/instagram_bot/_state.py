"""Module-level singleton state shared across the instagram_bot package.

Kept in a dedicated module so submodules can mutate the references and
have every other submodule observe the change (Python's normal import
semantics give each importer a snapshot of names, but attributes accessed
via the imported module object always reflect the latest binding).

Tests that need to override these (e.g. set `_bot = None` to force the
"not running" path of get_status()) should mutate
`services.instagram_bot._state._bot` directly.
"""
from __future__ import annotations

import asyncio
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ._core import InstagramBot  # noqa: F401


# ── Bot singleton + asyncio task (mutated by _lifecycle.start_bot/stop_bot)
_bot: Optional['InstagramBot'] = None
_task: Optional[asyncio.Task] = None


# ── Per-thread send guards (used by _locks._thread_send_guard) ──────────
_thread_send_locks: dict[str, asyncio.Lock] = {}
_thread_locks_mutex = asyncio.Lock()


# ── One-time index creation flag for ig_thread_replies.threadId ─────────
_inflight_index_ensured: bool = False
