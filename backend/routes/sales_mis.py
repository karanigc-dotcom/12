"""Daily MIS Sales Dashboards — read-only aggregations.

Powered live by the `sales_transactions` collection (no separate cache).
The collection has indexes on (promoterId, billDate), (storeId, billDate),
and (month, billStatus) so all aggregations stay fast even with months
of data.

Audience and visibility:
  - Promoter  → /api/promoter/my-sales      (MTD per category, NO target)
  - Manager   → /api/manager/store-sales    (store totals + per-promoter)
  - Head      → /api/head/cluster-sales     (all their stores)
  - Admin     → /api/admin/all-sales        (everything, optionally filtered)

Period semantics:
  - `month` query param = YYYY-MM (default: current IST month)
  - Returns both DAY-level (today) and MONTH-TO-DATE figures so the
    frontend can show "Today: ₹X · MTD: ₹Y" cards.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from core.database import db
from core.security import (
    User,
    get_current_user,
    require_admin,
    require_head,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=['Sales MIS Dashboards'])


IST_OFFSET = timedelta(hours=5, minutes=30)


def _ist_today() -> str:
    """YYYY-MM-DD in IST."""
    return (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m-%d')


def _ist_month() -> str:
    """YYYY-MM in IST."""
    return (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m')


def _valid_month(month: str) -> str:
    if not re.match(r'^\d{4}-\d{2}$', month):
        raise HTTPException(status_code=400, detail='month must be YYYY-MM')
    return month


# ────────────────────────────────────────────────────────────────────────
# Aggregation primitives
# ────────────────────────────────────────────────────────────────────────

async def _category_aggregate(
    base_match: Dict[str, Any],
    today_str: str,
) -> List[Dict[str, Any]]:
    """Per-category breakdown — returns dayQty/Value + mtdQty/Value/billCount."""
    pipe = [
        {'$match': base_match},
        {'$group': {
            '_id': '$category',
            'mtdQty': {'$sum': '$quantity'},
            'mtdSalesValue': {'$sum': '$salesValue'},
            'mtdTaxableValue': {'$sum': '$taxableValue'},
            'mtdBills': {'$addToSet': '$billNo'},
            'dayQty': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$quantity', 0]}},
            'daySalesValue': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$salesValue', 0]}},
        }},
        {'$project': {
            'category': '$_id',
            '_id': 0,
            'mtdQty': 1, 'mtdSalesValue': 1, 'mtdTaxableValue': 1,
            'mtdBillCount': {'$size': '$mtdBills'},
            'dayQty': 1, 'daySalesValue': 1,
        }},
        {'$sort': {'mtdSalesValue': -1}},
    ]
    return await db.sales_transactions.aggregate(pipe).to_list(length=50)


async def _totals(base_match: Dict[str, Any], today_str: str) -> Dict[str, Any]:
    """Single-row roll-up — month + today."""
    pipe = [
        {'$match': base_match},
        {'$group': {
            '_id': None,
            'mtdQty': {'$sum': '$quantity'},
            'mtdSalesValue': {'$sum': '$salesValue'},
            'mtdTaxableValue': {'$sum': '$taxableValue'},
            'dayQty': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$quantity', 0]}},
            'daySalesValue': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$salesValue', 0]}},
            'mtdBills': {'$addToSet': '$billNo'},
        }},
    ]
    docs = await db.sales_transactions.aggregate(pipe).to_list(length=1)
    if not docs:
        return {'mtdQty': 0, 'mtdSalesValue': 0, 'mtdTaxableValue': 0,
                'dayQty': 0, 'daySalesValue': 0, 'mtdBillCount': 0}
    d = docs[0]
    return {
        'mtdQty': d.get('mtdQty', 0),
        'mtdSalesValue': d.get('mtdSalesValue', 0),
        'mtdTaxableValue': d.get('mtdTaxableValue', 0),
        'dayQty': d.get('dayQty', 0),
        'daySalesValue': d.get('daySalesValue', 0),
        'mtdBillCount': len(d.get('mtdBills', [])),
    }


async def _by_promoter_in_store(
    base_match: Dict[str, Any],
    today_str: str,
) -> List[Dict[str, Any]]:
    """Per-promoter breakdown within a store. Includes promoter name lookup."""
    pipe = [
        {'$match': base_match},
        {'$group': {
            '_id': {
                'promoterId': '$promoterId',
                'promoterLoginCode': '$promoterLoginCode',
                'salespersonName': '$salespersonName',
            },
            'mtdQty': {'$sum': '$quantity'},
            'mtdSalesValue': {'$sum': '$salesValue'},
            'dayQty': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$quantity', 0]}},
            'daySalesValue': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$salesValue', 0]}},
        }},
        {'$project': {
            'promoterId': '$_id.promoterId',
            'promoterLoginCode': '$_id.promoterLoginCode',
            'salespersonName': '$_id.salespersonName',
            '_id': 0,
            'mtdQty': 1, 'mtdSalesValue': 1, 'dayQty': 1, 'daySalesValue': 1,
        }},
        {'$sort': {'mtdSalesValue': -1}},
    ]
    return await db.sales_transactions.aggregate(pipe).to_list(length=200)


async def _by_store(
    base_match: Dict[str, Any],
    today_str: str,
) -> List[Dict[str, Any]]:
    """Per-store breakdown."""
    pipe = [
        {'$match': base_match},
        {'$group': {
            '_id': {'storeId': '$storeId', 'storeName': '$storeName'},
            'mtdQty': {'$sum': '$quantity'},
            'mtdSalesValue': {'$sum': '$salesValue'},
            'dayQty': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$quantity', 0]}},
            'daySalesValue': {'$sum': {'$cond': [{'$eq': ['$billDate', today_str]}, '$salesValue', 0]}},
        }},
        {'$project': {
            'storeId': '$_id.storeId',
            'storeName': '$_id.storeName',
            '_id': 0,
            'mtdQty': 1, 'mtdSalesValue': 1, 'dayQty': 1, 'daySalesValue': 1,
        }},
        {'$sort': {'mtdSalesValue': -1}},
    ]
    return await db.sales_transactions.aggregate(pipe).to_list(length=500)


# ────────────────────────────────────────────────────────────────────────
# PROMOTER — /api/promoter/my-sales
# ────────────────────────────────────────────────────────────────────────

@router.get('/promoter/my-sales')
async def promoter_my_sales(
    month: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Promoter MIS — MTD sales per category. NO target comparison per
    product spec — promoters only see raw figures."""
    if current_user.role != 'promoter':
        raise HTTPException(status_code=403, detail='Promoter access required')

    target_month = _valid_month(month or _ist_month())
    today = _ist_today()
    base = {
        'promoterId': current_user.id,
        'month': target_month,
        'billStatus': 'Active',
    }

    totals = await _totals(base, today)
    categories = await _category_aggregate(base, today)

    return {
        'month': target_month,
        'today': today,
        'totals': totals,
        'byCategory': categories,
    }


# ────────────────────────────────────────────────────────────────────────
# MANAGER — /api/manager/store-sales
# ────────────────────────────────────────────────────────────────────────

@router.get('/manager/store-sales')
async def manager_store_sales(
    month: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Manager MIS — store totals + per-promoter + per-category. Targets
    come from a separate endpoint once the targets module is shipped."""
    if current_user.role not in ('manager', 'manager_mobile', 'manager_accounts'):
        raise HTTPException(status_code=403, detail='Manager access required')
    if not current_user.storeId:
        raise HTTPException(status_code=400, detail='No store assigned')

    target_month = _valid_month(month or _ist_month())
    today = _ist_today()
    base = {
        'storeId': current_user.storeId,
        'month': target_month,
        'billStatus': 'Active',
    }

    totals = await _totals(base, today)
    categories = await _category_aggregate(base, today)
    promoters = await _by_promoter_in_store(base, today)

    return {
        'month': target_month,
        'today': today,
        'storeId': current_user.storeId,
        'totals': totals,
        'byCategory': categories,
        'byPromoter': promoters,
    }


# ────────────────────────────────────────────────────────────────────────
# HEAD — /api/head/cluster-sales
# ────────────────────────────────────────────────────────────────────────

@router.get('/head/cluster-sales')
async def head_cluster_sales(
    month: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Head MIS — all assigned stores rolled up."""
    require_head(current_user)
    store_ids = current_user.assignedStores or []
    if not store_ids:
        return {'month': month or _ist_month(), 'today': _ist_today(),
                'totals': {}, 'byCategory': [], 'byStore': []}

    target_month = _valid_month(month or _ist_month())
    today = _ist_today()
    base = {
        'storeId': {'$in': store_ids},
        'month': target_month,
        'billStatus': 'Active',
    }

    totals = await _totals(base, today)
    categories = await _category_aggregate(base, today)
    stores = await _by_store(base, today)

    return {
        'month': target_month,
        'today': today,
        'storeIds': store_ids,
        'totals': totals,
        'byCategory': categories,
        'byStore': stores,
    }


# ────────────────────────────────────────────────────────────────────────
# ADMIN — /api/admin/all-sales
# ────────────────────────────────────────────────────────────────────────

@router.get('/admin/all-sales')
async def admin_all_sales(
    month: Optional[str] = None,
    storeId: Optional[str] = None,
    brand: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Admin MIS — everything, optionally filterable."""
    require_admin(current_user)

    target_month = _valid_month(month or _ist_month())
    today = _ist_today()
    base: Dict[str, Any] = {
        'month': target_month,
        'billStatus': 'Active',
    }
    if storeId:
        base['storeId'] = storeId
    if brand:
        base['brand'] = brand

    totals = await _totals(base, today)
    categories = await _category_aggregate(base, today)
    stores = await _by_store(base, today)

    return {
        'month': target_month,
        'today': today,
        'filter': {'storeId': storeId, 'brand': brand},
        'totals': totals,
        'byCategory': categories,
        'byStore': stores,
    }
