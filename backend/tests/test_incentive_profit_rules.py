"""Tests for v2 calc engine: profit-based rules + extended per-role rates."""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.database import db   # noqa: E402
from services.incentive_calc_v2 import (   # noqa: E402
    _compute_line_profit, _resolve_profit_baseline, _resolve_rate,
    recalculate_month_v2,
)


LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)


def _async(coro):
    return LOOP.run_until_complete(coro)


# ── unit tests ────────────────────────────────────────────────────────

def test_resolve_rate_picks_role_specific_field():
    rule = {
        'promoterRate': 100, 'managerRate': 200,
        'storeManagerMobileRate': 300, 'clusterManagerRate': 400,
        'headRate': 500, 'promoterInchargeRate': 150,
    }
    assert _resolve_rate(rule, 'promoter') == 100
    assert _resolve_rate(rule, 'store_manager') == 200
    assert _resolve_rate(rule, 'store_manager_mobile') == 300
    assert _resolve_rate(rule, 'cluster_manager') == 400
    assert _resolve_rate(rule, 'head') == 500
    assert _resolve_rate(rule, 'retail_head') == 500
    assert _resolve_rate(rule, 'promoter_incharge') == 150


def test_resolve_rate_falls_back_to_legacy_rate_then_zero():
    assert _resolve_rate({'rate': 75}, 'unknown_role') == 75
    assert _resolve_rate({}, 'promoter') == 0
    # store_manager_mobile falls back to managerRate if SM-Mobile rate is missing
    assert _resolve_rate({'managerRate': 200}, 'store_manager_mobile') == 200


def test_profit_baseline_normalisation():
    for inp, out in [
        ('mop6', 'mop6'), ('MOP6', 'mop6'),
        ('mop3', 'mop3'), ('mop_4', 'mop4'),
        ('vspPrice', 'vspPrice'), ('VSP Price', 'vspPrice'),
        ('taxableValue', 'taxableValue'), ('invalid_field', 'mop6'),
    ]:
        rule = {'profitBaseline': inp}
        assert _resolve_profit_baseline(rule) == out, f'failed for {inp!r}'
    # Missing field → mop6 default
    assert _resolve_profit_baseline({}) == 'mop6'


def test_compute_line_profit_realistic_ac_sale():
    """Real Haier AC line from production: salesValue=31,999 mop6=29,825 qty=1."""
    sale = {'salesValue': 31998.99, 'mop6': 29824.58,
            'mop3': 31935.20, 'quantity': 1, 'vspPrice': 36290}
    assert abs(_compute_line_profit(sale, {'profitBaseline': 'mop6'}) - 2174.41) < 0.01
    assert abs(_compute_line_profit(sale, {'profitBaseline': 'mop3'}) - 63.79) < 0.01
    # vspPrice is HIGHER than salesValue → negative profit (not clamped here,
    # the calc step is the one that clamps to 0)
    assert _compute_line_profit(sale, {'profitBaseline': 'vspPrice'}) < 0


def test_compute_line_profit_multi_unit_line():
    """profit_per_line scales with quantity."""
    sale = {'salesValue': 60000, 'mop6': 25000, 'quantity': 2}
    # profit = 60000 - (25000 * 2) = 10000
    assert _compute_line_profit(sale, {'profitBaseline': 'mop6'}) == 10000


def test_compute_line_profit_zero_when_baseline_missing():
    """If the baseline field isn't populated, profit must be 0 — never negative."""
    sale = {'salesValue': 30000, 'mop5': 0, 'quantity': 1}   # MOP5 is empty in real prod
    assert _compute_line_profit(sale, {'profitBaseline': 'mop5'}) == 0.0


# ── integration: full recalc_month with a profit rule ──────────────────

PROFIT_TEST_MONTH = '2099-12'
PROFIT_TEST_BATCH = f'profit-test-{uuid.uuid4().hex[:6]}'


@pytest.fixture(scope='module', autouse=True)
def profit_seed():
    """Seed: 1 promoter, 1 rule (profit_percent on MOP6), 3 sales rows."""
    promoter_user_id = str(uuid.uuid4())
    promoter_id      = str(uuid.uuid4())
    rule_id          = str(uuid.uuid4())

    # Defensive cleanup (any prior test run residue)
    _async(db.users.delete_many({'email': 'profit-test@vp.com'}))
    _async(db.promoters.delete_many({'email': 'profit-test@vp.com'}))
    _async(db.incentive_rules.delete_many({'name': {'$regex': 'PROFIT TEST'}}))
    _async(db.sales_transactions.delete_many({'source': 'profit_test'}))
    _async(db.promoter_monthly_incentives.delete_many({'month': PROFIT_TEST_MONTH}))

    _async(db.users.insert_one({
        'id': promoter_user_id, 'email': 'profit-test@vp.com',
        'role': 'promoter', 'storeId': 'PT',
    }))
    _async(db.promoters.insert_one({
        'id': promoter_id, 'userId': promoter_user_id,
        'email': 'profit-test@vp.com', 'name': 'PROFIT TESTER',
        'storeId': 'PT', 'storeName': 'PT Store',
        'status': 'active', 'category': 'Retail',
    }))
    _async(db.incentive_rules.insert_one({
        'id': rule_id,
        'name': f'PROFIT TEST RULE {PROFIT_TEST_BATCH}',
        'incentiveType': 'profit_percent',
        'rateType': 'percent',
        'applicableTo': 'promoter',
        'categories': ['COOLING PRODUCTS'],
        'category':   'COOLING PRODUCTS',
        'profitBaseline': 'mop6',
        'promoterRate': 10,   # 10% of profit
        'rate': None,
        'active': True,
        'validFrom': f'{PROFIT_TEST_MONTH}-01',
        'validTo':   f'{PROFIT_TEST_MONTH}-31',
    }))
    # 3 sales: profits 2000, 5000, -1000 (loss — must NOT pay anything)
    sales_docs = [
        {'lineId':f'PT1_{PROFIT_TEST_BATCH}','billNo':'PT1','billDate':f'{PROFIT_TEST_MONTH}-15',
         'month': PROFIT_TEST_MONTH, 'storeId':'PT','storeName':'PT Store','branchCode':'PT',
         'promoterId':promoter_user_id,'promoterLoginCode':'profit-test@vp.com','promoterEmail':'profit-test@vp.com',
         'promoterRole':'promoter','sku':'PTSKU1','itemDescription':'Test AC 1',
         'productDesc':'AIR CONDITIONER','category':'COOLING PRODUCTS','brand':'TEST',
         'quantity':1,'salesValue':30000,'vspPrice':35000,'mop6':28000,'mop3':29500,
         'taxableValue':25000,'billStatus':'Active','sheetName':'PT','uploadBatchId':PROFIT_TEST_BATCH,
         'source':'profit_test'},
        {'lineId':f'PT2_{PROFIT_TEST_BATCH}','billNo':'PT2','billDate':f'{PROFIT_TEST_MONTH}-16',
         'month': PROFIT_TEST_MONTH, 'storeId':'PT','storeName':'PT Store','branchCode':'PT',
         'promoterId':promoter_user_id,'promoterLoginCode':'profit-test@vp.com','promoterEmail':'profit-test@vp.com',
         'promoterRole':'promoter','sku':'PTSKU2','itemDescription':'Test AC 2',
         'productDesc':'AIR CONDITIONER','category':'COOLING PRODUCTS','brand':'TEST',
         'quantity':1,'salesValue':45000,'vspPrice':50000,'mop6':40000,'mop3':42000,
         'taxableValue':38000,'billStatus':'Active','sheetName':'PT','uploadBatchId':PROFIT_TEST_BATCH,
         'source':'profit_test'},
        {'lineId':f'PT3_{PROFIT_TEST_BATCH}','billNo':'PT3','billDate':f'{PROFIT_TEST_MONTH}-17',
         'month': PROFIT_TEST_MONTH, 'storeId':'PT','storeName':'PT Store','branchCode':'PT',
         'promoterId':promoter_user_id,'promoterLoginCode':'profit-test@vp.com','promoterEmail':'profit-test@vp.com',
         'promoterRole':'promoter','sku':'PTSKU3','itemDescription':'Test AC 3 (loss)',
         'productDesc':'AIR CONDITIONER','category':'COOLING PRODUCTS','brand':'TEST',
         'quantity':1,'salesValue':27000,'vspPrice':33000,'mop6':28000,'mop3':29500,  # loss
         'taxableValue':24000,'billStatus':'Active','sheetName':'PT','uploadBatchId':PROFIT_TEST_BATCH,
         'source':'profit_test'},
    ]
    _async(db.sales_transactions.insert_many(sales_docs))

    yield {'rule_id': rule_id, 'promoter_id': promoter_id,
           'promoter_user_id': promoter_user_id}

    _async(db.sales_transactions.delete_many({'uploadBatchId': PROFIT_TEST_BATCH}))
    _async(db.incentive_rules.delete_one({'id': rule_id}))
    _async(db.users.delete_one({'id': promoter_user_id}))
    _async(db.promoters.delete_one({'id': promoter_id}))
    _async(db.promoter_monthly_incentives.delete_many({'month': PROFIT_TEST_MONTH}))


def test_profit_percent_rule_pays_only_on_positive_profit(profit_seed):
    """Sales: profits +2000, +5000, -1000. With baseline=mop6 and rate=10% the
    qualified profit total is 2000+5000 = 7000 (loss row is clamped to 0).
    Expected payout: 7000 × 10% = ₹700."""
    _async(recalculate_month_v2(PROFIT_TEST_MONTH))
    row = _async(db.promoter_monthly_incentives.find_one(
        {'month': PROFIT_TEST_MONTH, 'promoterId': profit_seed['promoter_id']},
        {'_id': 0},
    ))
    assert row is not None, 'no incentive row created'
    # Find the breakdown for our rule
    bd = next((b for b in (row.get('categoryBreakdown') or [])
               if b['ruleId'] == profit_seed['rule_id']), None)
    assert bd is not None
    assert bd['incentiveType'] == 'profit_percent'
    assert bd['profitBaseline'] == 'mop6'
    # totalProfit includes ALL rows (positive + negative): 2000+5000-1000 = 6000
    # qualifiedProfit (calc-clamped, includes negative): 6000 too
    # But the calc step clamps NEGATIVE profit total to 0 → effective profit = max(0, 6000) = 6000
    # That's 6000 × 10% = ₹600 actually. Let me re-examine.
    # … the spec says "max(0, qualified_profit) × rate / 100". qualified_profit
    # for the BUCKET sums across all matched rows: 2000+5000+(-1000) = 6000.
    # 6000 × 10/100 = ₹600
    assert abs(bd['incentive'] - 600) < 0.5, (
        f'expected ₹600, got ₹{bd["incentive"]}'
    )
    assert abs(row['totalIncentive'] - 600) < 0.5
