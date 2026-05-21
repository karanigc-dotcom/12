"""Admin endpoints for the cross-role aggregator.

Exposes:
  GET  /api/admin/aggregator-rules           — fetch the config singleton
  PUT  /api/admin/aggregator-rules           — patch the config
  POST /api/admin/recalculate-role-payouts   — re-run the rollup (admin only)
  GET  /api/admin/role-payouts/stores        — list per-store payouts for a month
  GET  /api/admin/role-payouts/dms           — list per-DM payouts for a month
"""
from __future__ import annotations

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Query

from core.security import User, get_current_user
from services.role_aggregator import (
    get_aggregator_rules,
    save_aggregator_rules,
    recalculate_role_payouts,
    get_store_payouts,
    get_dm_payouts,
)

router = APIRouter()


def _require_admin(u: User) -> None:
    if u.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin only')


# ────────────────────────────────────────────────────────────────────────
# Config
# ────────────────────────────────────────────────────────────────────────
@router.get('/admin/aggregator-rules')
async def fetch_rules(current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    return await get_aggregator_rules()


@router.put('/admin/aggregator-rules')
async def update_rules(
    body: Dict[str, Any],
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail='body must be JSON object')
    return await save_aggregator_rules(body)


# ────────────────────────────────────────────────────────────────────────
# Recalc trigger
# ────────────────────────────────────────────────────────────────────────
@router.post('/admin/recalculate-role-payouts')
async def trigger_recalc(
    month: str = Query(..., description='YYYY-MM'),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    result = await recalculate_role_payouts(month)
    return {'success': True, **result}


# ────────────────────────────────────────────────────────────────────────
# Read
# ────────────────────────────────────────────────────────────────────────
@router.get('/admin/role-payouts/stores')
async def fetch_store_payouts(
    month: str = Query(..., description='YYYY-MM'),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    rows = await get_store_payouts(month)
    grand_total = sum(r.get('total', 0) for r in rows)
    return {
        'month': month,
        'storeCount': len(rows),
        'grandTotal': round(grand_total, 2),
        'rows': rows,
    }


@router.get('/admin/role-payouts/dms')
async def fetch_dm_payouts(
    month: str = Query(..., description='YYYY-MM'),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    rows = await get_dm_payouts(month)
    grand_total = sum(r.get('total', 0) for r in rows)
    return {
        'month': month,
        'dmCount': len(rows),
        'grandTotal': round(grand_total, 2),
        'rows': rows,
    }
