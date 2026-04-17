"""Centralized store access resolution for role-based filtering.

Eliminates the duplicated pattern where admin/power/head endpoints each
independently resolve store IDs from their role. Includes a TTL cache
to avoid redundant DB lookups within a short window.
"""
import time
from core.security import User
from core.database import db
from core.config import MAX_PAGE_SIZE

# Simple TTL cache: { cache_key: (timestamp, result) }
_store_cache: dict[str, tuple[float, list | None]] = {}
_CACHE_TTL = 60  # seconds


def _cache_key(user: User) -> str:
    return f"{user.id}:{user.role}"


async def get_store_ids_for_user(user: User) -> list | None:
    """Return list of storeIds the user can access, or None for unrestricted (admin).

    Results are cached for 60 seconds to avoid redundant DB hits when
    multiple endpoints resolve store access in the same request cycle.
    """
    if user.role == 'admin' or user.role == 'promoter_incharge':
        return None

    key = _cache_key(user)
    now = time.monotonic()
    cached = _store_cache.get(key)
    if cached and (now - cached[0]) < _CACHE_TTL:
        return cached[1]

    if user.role == 'power_user':
        head_ids = user.assignedRetailHeads or []
        if not head_ids:
            result = []
        else:
            stores = await db.stores.find(
                {'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}
            ).to_list(MAX_PAGE_SIZE)
            result = [s['storeId'] for s in stores]
    elif user.role in ('head', 'head_mobile', 'head_marketing', 'head_accounts'):
        result = user.assignedStores or []
    elif user.role in ('manager', 'manager_mobile', 'manager_accounts'):
        result = [user.storeId] if user.storeId else []
    else:
        result = []

    _store_cache[key] = (now, result)

    # Evict stale entries periodically (keep cache bounded)
    if len(_store_cache) > 500:
        cutoff = now - _CACHE_TTL
        stale = [k for k, (ts, _) in _store_cache.items() if ts < cutoff]
        for k in stale:
            del _store_cache[k]

    return result


async def get_visible_stores_for_user(user: User) -> list:
    """Return full store documents visible to the user. For power.py compatibility."""
    store_ids = await get_store_ids_for_user(user)
    if store_ids is None:
        return await db.stores.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    if not store_ids:
        return []
    return await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
