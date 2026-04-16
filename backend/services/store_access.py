"""Centralized store access resolution for role-based filtering.

Eliminates the duplicated pattern where admin/power/head endpoints each
independently resolve store IDs from their role.
"""
from core.security import User
from core.database import db
from core.config import MAX_PAGE_SIZE


async def get_store_ids_for_user(user: User) -> list | None:
    """Return list of storeIds the user can access, or None for unrestricted (admin).

    - admin: None (all stores)
    - power_user: stores of their assigned retail heads
    - head types: their assignedStores
    - manager types: [their storeId]
    - promoter_incharge: None (all stores)
    """
    if user.role == 'admin' or user.role == 'promoter_incharge':
        return None

    if user.role == 'power_user':
        head_ids = user.assignedRetailHeads or []
        if not head_ids:
            return []
        stores = await db.stores.find(
            {'retailHeadId': {'$in': head_ids}}, {'_id': 0, 'storeId': 1}
        ).to_list(MAX_PAGE_SIZE)
        return [s['storeId'] for s in stores]

    if user.role in ('head', 'head_mobile', 'head_marketing', 'head_accounts'):
        return user.assignedStores or []

    if user.role in ('manager', 'manager_mobile', 'manager_accounts'):
        return [user.storeId] if user.storeId else []

    return []
