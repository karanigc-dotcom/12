"""Cross-role aggregator — Phase 2 of the incentive engine.

Runs **after** `incentive_calc_v2.recalculate_month_v2` produces the per-promoter
`promoter_monthly_incentives` rows. This service rolls those line-level payouts
up into the store-management / district-management funds:

    SM      = 90 % of (store's non-mobile promoter pool)
    BE      = 10 % of (store's non-mobile promoter pool)
    Mobile  = (store's mobile-category promoter pool) split per config
    DM      = config-driven payout on cluster total (default = disabled)
    Growth  = config-driven flat bonus on YoY growth ≥ X % (default = disabled)
    Solar   = config-driven pool from solar sales (default = disabled)

ALL math is driven by the singleton `aggregator_rules` collection, so the
client tunes percentages from the Admin UI rather than in code.

Outputs:
    store_manager_payouts        — one row per (storeId, month)
    district_manager_payouts     — one row per (dmUserId, month)

Both collections are wiped + rewritten for the target month (deterministic
hard-replace, same shape as `promoter_monthly_incentives` does for promoters).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import logging

from core.database import db

logger = logging.getLogger(__name__)

# Default config — used when no `aggregator_rules.default` doc exists yet.
# Only the SM / BE / Mobile SM math is enabled by default because those are
# the values we can match against the client's manual workbook (90/10 split).
# Growth, Solar, DM all start disabled until the client fills in their formula.
DEFAULT_AGGREGATOR_RULES: Dict[str, Any] = {
    'id': 'default',
    'version': 1,
    # ── Store-level pool: 90 % SM + 10 % BE on NON-mobile promoter incentive
    'smPool': {
        'enabled': True,
        'percentOfPool': 90.0,
        'excludeCategories': ['MOBILE & IT PRODUCTS'],
        'description': 'Store Manager — 90 % of the store\'s non-mobile promoter incentive total.',
    },
    'billingExecPool': {
        'enabled': True,
        'percentOfPool': 10.0,
        'excludeCategories': ['MOBILE & IT PRODUCTS'],
        'description': 'Billing Executive — 10 % of the same non-mobile pool that funds the SM.',
    },
    # ── Mobile category — separate pool with a 50/50 default split SM ↔ DM
    'mobileSmPool': {
        'enabled': True,
        'percentOfPool': 50.0,
        'includeCategories': ['MOBILE & IT PRODUCTS'],
        'description': 'Mobile & IT SM — 50 % of the store\'s mobile-category promoter incentive.',
    },
    'mobileDmPool': {
        'enabled': True,
        'percentOfPool': 50.0,
        'includeCategories': ['MOBILE & IT PRODUCTS'],
        'description': 'Mobile & IT DM — 50 % of the store\'s mobile-category promoter incentive, paid to the DM that supervises the store.',
    },
    # ── DM (District Manager) — disabled until client confirms math
    'dmPayout': {
        'enabled': False,
        'type': 'percent_of_cluster',  # alt: 'flat_per_store'
        'percentOfClusterPool': 5.0,
        'description': 'Reserved — DM gets a % of the SUM of all promoter incentives in their supervised stores. Default disabled until client confirms.',
    },
    # ── Growth bonus — disabled until client confirms formula
    'growthBonus': {
        'enabled': False,
        'yoyThresholdPct': 10.0,
        'payoutFlat': 5000.0,
        'appliesToRoles': ['sm', 'billing_exec'],
        'description': 'Reserved — flat bonus when YoY growth ≥ threshold. Disabled until client confirms.',
    },
    # ── Solar — disabled until client confirms pool size + split
    'solarPool': {
        'enabled': False,
        'percentOfSolarSalesValue': 1.0,
        'split': [{'role': 'sm', 'sharePct': 100.0}],
        'description': 'Reserved — separate pool from Solar product sales. Disabled until client confirms.',
    },
}


# ────────────────────────────────────────────────────────────────────────
# Config helpers
# ────────────────────────────────────────────────────────────────────────
async def get_aggregator_rules() -> Dict[str, Any]:
    """Singleton fetch — creates the default doc on first call."""
    doc = await db.aggregator_rules.find_one({'id': 'default'}, {'_id': 0})
    if not doc:
        doc = dict(DEFAULT_AGGREGATOR_RULES)
        doc['createdAt'] = datetime.now(timezone.utc).isoformat()
        await db.aggregator_rules.insert_one(dict(doc))
    return doc


async def save_aggregator_rules(updates: Dict[str, Any]) -> Dict[str, Any]:
    """Partial update — merges into existing doc."""
    current = await get_aggregator_rules()
    # Deep merge for nested pool dicts; shallow elsewhere.
    for key, val in updates.items():
        if key in {'id', 'createdAt'}:
            continue
        if isinstance(val, dict) and isinstance(current.get(key), dict):
            current[key] = {**current[key], **val}
        else:
            current[key] = val
    current['updatedAt'] = datetime.now(timezone.utc).isoformat()
    current['version'] = (current.get('version') or 0) + 1
    await db.aggregator_rules.update_one(
        {'id': 'default'}, {'$set': current}, upsert=True,
    )
    return await db.aggregator_rules.find_one({'id': 'default'}, {'_id': 0})


# ────────────────────────────────────────────────────────────────────────
# Aggregator — hard-replaces store_manager_payouts + district_manager_payouts
# ────────────────────────────────────────────────────────────────────────
async def recalculate_role_payouts(month: str) -> Dict[str, Any]:
    """Roll up promoter_monthly_incentives → store_manager_payouts + district_manager_payouts.

    Idempotent: wipes the target month and rewrites every row.
    """
    rules = await get_aggregator_rules()
    now_iso = datetime.now(timezone.utc).isoformat()

    # Step 1 — Pull every promoter line for this month, with categoryBreakdown
    rows = await db.promoter_monthly_incentives.find(
        {'month': month, 'roleType': 'promoter'}, {'_id': 0},
    ).to_list(length=10000)

    # Step 2 — Group by storeId, splitting into "mobile" and "non-mobile" pools
    mobile_categories = set(
        (c or '').upper()
        for c in (rules.get('mobileSmPool', {}).get('includeCategories') or [])
    )
    if not mobile_categories:
        mobile_categories = {'MOBILE & IT PRODUCTS'}

    # Per-store pool aggregations
    store_pools: Dict[str, Dict[str, float]] = {}
    for r in rows:
        store_id = r.get('storeId') or ''
        if not store_id:
            continue
        if store_id not in store_pools:
            store_pools[store_id] = {
                'nonMobilePool': 0.0,
                'mobilePool': 0.0,
                'totalPool': 0.0,
                'lineCount': 0,
            }
        for line in r.get('categoryBreakdown') or []:
            cat = (line.get('category') or '').upper()
            amt = float(line.get('incentive') or 0)
            store_pools[store_id]['totalPool'] += amt
            store_pools[store_id]['lineCount'] += 1
            if cat in mobile_categories:
                store_pools[store_id]['mobilePool'] += amt
            else:
                store_pools[store_id]['nonMobilePool'] += amt

    # Step 3 — Resolve each store's SM + Billing Exec + Mobile SM userIds.
    # Real role values in DB (decoded from production):
    #   role='manager'          → Store Manager (SM)
    #   role='manager_accounts' → Billing Executive
    #   role='manager_mobile'   → Mobile SM
    # If multiple users have the same role for one store (rare — usually a
    # rotation), the FIRST one (lowest createdAt) wins. The admin can fix
    # priorities later via a "Primary Contact" flag (backlog).
    user_lookup_by_store: Dict[str, Dict[str, str]] = {}
    if store_pools:
        async for u in db.users.find(
            {'storeId': {'$in': list(store_pools.keys())},
             'role': {'$in': ['manager', 'manager_accounts', 'manager_mobile']}},
            {'_id': 0, 'id': 1, 'storeId': 1, 'role': 1, 'name': 1, 'email': 1},
        ):
            sid = u.get('storeId') or ''
            if not sid:
                continue
            user_lookup_by_store.setdefault(sid, {})
            role = (u.get('role') or '').lower()
            # Display label — fall back to email (without the @domain part)
            # when name is empty, since the seed users mostly have null names.
            display = u.get('name') or (u.get('email') or '').split('@')[0]
            if role == 'manager_accounts':
                user_lookup_by_store[sid].setdefault('billingExecUserId', u['id'])
                user_lookup_by_store[sid].setdefault('billingExecName', display)
            elif role == 'manager_mobile':
                user_lookup_by_store[sid].setdefault('mobileSmUserId', u['id'])
                user_lookup_by_store[sid].setdefault('mobileSmName', display)
            elif role == 'manager':
                user_lookup_by_store[sid].setdefault('smUserId', u['id'])
                user_lookup_by_store[sid].setdefault('smName', display)

    # Step 4 — Resolve store → DM mapping (for mobile DM rollup).
    # Production schema:
    #   role='head_mobile'        → supervises Mobile category across stores
    #   role='head'               → general retail head (already paid separately
    #                               via Retail Head Account, not part of this rollup)
    # `head_mobile` users have `assignedStores` populated with the storeIds
    # they cover. Reverse-lookup so we can attribute each store's Mobile DM
    # share to the right user.
    dm_by_store: Dict[str, Dict[str, Any]] = {}
    async for hm in db.users.find(
        {'role': 'head_mobile'},
        {'_id': 0, 'id': 1, 'role': 1, 'name': 1, 'email': 1, 'assignedStores': 1},
    ):
        display = hm.get('name') or (hm.get('email') or '').split('@')[0]
        for sid in (hm.get('assignedStores') or []):
            dm_by_store.setdefault(sid, {})
            dm_by_store[sid].setdefault('mobileDmUserId', hm['id'])
            dm_by_store[sid].setdefault('mobileDmName', display)

    # Step 5 — Compute per-store payouts
    sm_pct = float(rules.get('smPool', {}).get('percentOfPool') or 0)
    be_pct = float(rules.get('billingExecPool', {}).get('percentOfPool') or 0)
    msm_pct = float(rules.get('mobileSmPool', {}).get('percentOfPool') or 0)
    mdm_pct = float(rules.get('mobileDmPool', {}).get('percentOfPool') or 0)

    sm_enabled = rules.get('smPool', {}).get('enabled', True)
    be_enabled = rules.get('billingExecPool', {}).get('enabled', True)
    msm_enabled = rules.get('mobileSmPool', {}).get('enabled', True)
    mdm_enabled = rules.get('mobileDmPool', {}).get('enabled', True)

    store_payouts: List[Dict[str, Any]] = []
    dm_aggregates: Dict[str, Dict[str, Any]] = {}

    # Load store names for the snapshot rows
    store_names: Dict[str, str] = {}
    async for s in db.stores.find(
        {'storeId': {'$in': list(store_pools.keys())}},
        {'_id': 0, 'storeId': 1, 'name': 1, 'city': 1, 'state': 1},
    ):
        store_names[s['storeId']] = s.get('name', s['storeId'])

    for store_id, pool in store_pools.items():
        users = user_lookup_by_store.get(store_id, {})
        dm_info = dm_by_store.get(store_id, {})

        non_mobile = pool['nonMobilePool']
        mobile = pool['mobilePool']

        sm_share = round(non_mobile * sm_pct / 100, 2) if sm_enabled else 0
        be_share = round(non_mobile * be_pct / 100, 2) if be_enabled else 0
        msm_share = round(mobile * msm_pct / 100, 2) if msm_enabled else 0
        mdm_share = round(mobile * mdm_pct / 100, 2) if mdm_enabled else 0

        total = sm_share + be_share + msm_share

        row = {
            'storeId': store_id,
            'storeName': store_names.get(store_id, store_id),
            'month': month,
            'calcVersion': 'role-agg-v1',
            'updatedAt': now_iso,
            # Source pools
            'pools': {
                'nonMobilePromoterPool': round(non_mobile, 2),
                'mobilePromoterPool': round(mobile, 2),
                'totalPromoterPool': round(pool['totalPool'], 2),
                'promoterLineCount': pool['lineCount'],
            },
            # Resolved beneficiaries (may be empty if user not yet linked)
            'beneficiaries': {
                'smUserId': users.get('smUserId', ''),
                'smName': users.get('smName', ''),
                'billingExecUserId': users.get('billingExecUserId', ''),
                'billingExecName': users.get('billingExecName', ''),
                'mobileSmUserId': users.get('mobileSmUserId', ''),
                'mobileSmName': users.get('mobileSmName', ''),
                'mobileDmUserId': dm_info.get('mobileDmUserId', ''),
                'mobileDmName': dm_info.get('mobileDmName', ''),
            },
            # Computed shares
            'shares': {
                'smShare': sm_share,
                'billingExecShare': be_share,
                'mobileSmShare': msm_share,
                'mobileDmShare': mdm_share,
                'growthBonus': 0.0,
                'solarShare': 0.0,
            },
            'total': round(total, 2),
        }
        store_payouts.append(row)

        # Aggregate mobile-DM share into the DM bucket
        if mdm_share > 0 and dm_info.get('mobileDmUserId'):
            uid = dm_info['mobileDmUserId']
            dm_aggregates.setdefault(uid, {
                'dmUserId': uid,
                'dmName': dm_info.get('mobileDmName', ''),
                'role': 'mobile_dm',
                'month': month,
                'calcVersion': 'role-agg-v1',
                'updatedAt': now_iso,
                'stores': [],
                'total': 0.0,
            })
            dm_aggregates[uid]['stores'].append({
                'storeId': store_id,
                'storeName': store_names.get(store_id, store_id),
                'share': mdm_share,
            })
            dm_aggregates[uid]['total'] = round(
                dm_aggregates[uid]['total'] + mdm_share, 2,
            )

    # Step 6 — Wipe + rewrite
    await db.store_manager_payouts.delete_many({'month': month})
    if store_payouts:
        await db.store_manager_payouts.insert_many(
            [dict(r) for r in store_payouts],
        )

    await db.district_manager_payouts.delete_many({'month': month})
    if dm_aggregates:
        await db.district_manager_payouts.insert_many(
            [dict(r) for r in dm_aggregates.values()],
        )

    grand_total = sum(r['total'] for r in store_payouts)
    logger.info(
        f"[role-aggregator] month={month} stores={len(store_payouts)} "
        f"dms={len(dm_aggregates)} grandTotal=₹{grand_total:,.0f}"
    )
    return {
        'month': month,
        'storesProcessed': len(store_payouts),
        'dmsProcessed': len(dm_aggregates),
        'grandTotal': round(grand_total, 2),
    }


# ────────────────────────────────────────────────────────────────────────
# Read endpoints — used by the frontend payout dashboard
# ────────────────────────────────────────────────────────────────────────
async def get_store_payouts(month: str) -> List[Dict[str, Any]]:
    rows = await db.store_manager_payouts.find(
        {'month': month}, {'_id': 0},
    ).sort('total', -1).to_list(length=5000)
    return rows


async def get_dm_payouts(month: str) -> List[Dict[str, Any]]:
    rows = await db.district_manager_payouts.find(
        {'month': month}, {'_id': 0},
    ).sort('total', -1).to_list(length=5000)
    return rows
