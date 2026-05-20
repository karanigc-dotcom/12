"""Tests for the v2 incentive calculator — all 12 PPT-derived rule patterns.

Each test class targets ONE pattern. Tests are direct-DB (no HTTP) so we
can seed minimal fixtures and call `recalculate_month_v2` directly.

Patterns:
  1.  per-unit flat (role-aware)
  2.  per-unit + brand-list + price-band slab
  3.  per-unit + capacity gate
  4.  per-unit + multi-brand OR list
  5.  per-unit + price condition (at_vsp)
  6.  per-unit + role-target gate
  7.  cumulative monthly unit slab
  8.  percent of sales value
  9.  EOL penalty modifier
 10.  minimum monthly units qualifier
 11.  mixed slab (flat lo, per-unit hi)
 12.  discount disqualifier
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timezone

import pytest
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv('/app/backend/.env')

import sys
sys.path.insert(0, '/app/backend')

from services.incentive_calc_v2 import recalculate_month_v2  # noqa: E402


# Module-level loop so Motor binds correctly across tests
LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)


@pytest.fixture(scope='module')
def db():
    client = AsyncIOMotorClient(os.environ['MONGO_URL'])
    return client[os.environ['DB_NAME']]


# ─── Test fixtures ────────────────────────────────────────────────
TEST_MONTH = '2026-09'  # use a clean month to avoid colliding with other tests
TEST_DATE = '2026-09-15'
TEST_STORE = 'STR001'
TEST_PROMOTER_ID = None  # set by setup
TEST_MANAGER_ID = None


def _async(coro):
    return LOOP.run_until_complete(coro)


@pytest.fixture(scope='module', autouse=True)
def setup_data(db):
    """Wipe + seed minimal data for the test month."""
    global TEST_PROMOTER_ID, TEST_MANAGER_ID

    async def _setup():
        # Wipe test data for this month
        await db.sales_transactions.delete_many({'month': TEST_MONTH})
        await db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}})
        await db.promoter_monthly_incentives.delete_many({'month': TEST_MONTH})
        await db.store_category_targets.delete_many({'month': TEST_MONTH})

        # Ensure manager exists at STR001 (seeded by seed_test_users.py already)
        mgr = await db.users.find_one({'role': 'manager', 'storeId': TEST_STORE})
        if not mgr:
            mid = str(uuid.uuid4())
            await db.users.insert_one({
                'id': mid, 'email': 'manager@retailflow.com', 'role': 'manager',
                'storeId': TEST_STORE, 'storeName': 'Downtown Store',
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            mgr = {'id': mid}

        # Ensure promoter doc exists
        promo = await db.promoters.find_one({'storeId': TEST_STORE})
        if not promo:
            pid = str(uuid.uuid4())
            uid = str(uuid.uuid4())
            await db.users.insert_one({
                'id': uid, 'email': 'rkvps25@vp.com', 'role': 'promoter',
                'storeId': TEST_STORE, 'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            await db.promoters.insert_one({
                'id': pid, 'userId': uid, 'name': 'TestPromo',
                'storeId': TEST_STORE, 'storeName': 'Downtown Store',
                'status': 'active', 'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            promo = {'id': pid}

        global TEST_PROMOTER_ID, TEST_MANAGER_ID
        TEST_PROMOTER_ID = promo['id']
        TEST_MANAGER_ID = mgr['id']

    _async(_setup())
    yield
    # tear down
    async def _teardown():
        await db.sales_transactions.delete_many({'month': TEST_MONTH})
        await db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}})
        await db.promoter_monthly_incentives.delete_many({'month': TEST_MONTH})
        await db.store_category_targets.delete_many({'month': TEST_MONTH})
    _async(_teardown())


def _seed_sale(db, **overrides):
    base = {
        'lineId': f'TEST_{uuid.uuid4().hex[:8]}',
        'billNo': f'BILL_{uuid.uuid4().hex[:6]}',
        'billDate': TEST_DATE, 'month': TEST_MONTH,
        'storeId': TEST_STORE, 'storeName': 'Downtown Store',
        'promoterId': TEST_PROMOTER_ID, 'promoterLoginCode': 'RKVPS25',
        'sku': 'VP0001', 'brand': 'HAIER', 'category': 'COOLING PRODUCTS',
        'productDesc': 'AIR CONDITIONER', 'capacity': '1.5T',
        'quantity': 1, 'salesValue': 35000.0, 'taxableValue': 30000.0,
        'vspPrice': 38000.0, 'mop2': 36000.0, 'mop3': 35000.0,
        'mop4': 34000.0, 'mop6': 32000.0, 'eol': 'N',
        'customerGroup': 'Customers', 'billStatus': 'Active',
        'updatedAt': datetime.now(timezone.utc).isoformat(),
    }
    base.update(overrides)
    return _async(db.sales_transactions.insert_one(base))


def _seed_rule(db, **kwargs):
    base = {
        'id': str(uuid.uuid4()), 'name': f'TEST_{uuid.uuid4().hex[:6]}',
        'active': True, 'validFrom': TEST_MONTH + '-01', 'validTo': TEST_MONTH + '-30',
        'applicableTo': 'promoter', 'incentiveType': 'per_unit', 'rateType': 'flat',
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }
    base.update(kwargs)
    _async(db.incentive_rules.insert_one(base))
    return base


def _get_incentive(db, role_type='promoter'):
    person_id = TEST_PROMOTER_ID if role_type == 'promoter' else TEST_MANAGER_ID
    return _async(db.promoter_monthly_incentives.find_one(
        {'promoterId': person_id, 'month': TEST_MONTH, 'roleType': role_type},
        {'_id': 0},
    ))


# ─── PATTERN 1: per-unit flat (role-aware) ────────────────────────
class TestPattern1_PerUnitFlat:
    def test_promoter_gets_promoter_rate(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='HAIER', promoterRate=250, managerRate=100)
        _seed_sale(db, quantity=4)

        _async(recalculate_month_v2(TEST_MONTH))

        inc = _get_incentive(db, 'promoter')
        assert inc is not None
        assert inc['totalIncentive'] == pytest.approx(1000.0)  # 4 × 250


# ─── PATTERN 2: brand-list + price-band slab ──────────────────────
class TestPattern2_BrandListPriceBand:
    def test_eureka_ro_10k_15k_band(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        # Rule: Eureka or Aquaguard RO 10k-15k → ₹250/unit
        _seed_rule(db, brands=['EUREKA', 'AQUAGUARD'],
                   categories=['HOME APPLIANCES'],
                   minVspPrice=10000, maxVspPrice=15000,
                   promoterRate=250)
        # 1 qualifying sale (Eureka, ₹12k)
        _seed_sale(db, brand='EUREKA', category='HOME APPLIANCES',
                   quantity=2, salesValue=24000, vspPrice=12000)
        # 1 non-qualifying (Eureka, ₹20k → out of band)
        _seed_sale(db, brand='EUREKA', category='HOME APPLIANCES',
                   quantity=1, salesValue=20000, vspPrice=20000)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        # Only 2 units of qualifying sale → 2 × 250
        assert inc['totalIncentive'] == pytest.approx(500.0)


# ─── PATTERN 3: capacity gate ─────────────────────────────────────
class TestPattern3_CapacityGate:
    def test_capacity_1p5T_and_above(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        # Rule: AC ≥1.5T only → ₹400/unit
        _seed_rule(db, categories=['COOLING PRODUCTS'],
                   productDescs=['AIR CONDITIONER'], capacityMinTons=1.5,
                   promoterRate=400)
        _seed_sale(db, capacity='1.5T', quantity=2)       # qualifies
        _seed_sale(db, capacity='1.0T', quantity=3)       # below gate
        _seed_sale(db, capacity='1.3T TO 1.7T', quantity=1)  # upper-bound qualifies

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        # 2 + 1 = 3 qualifying units × 400
        assert inc['totalIncentive'] == pytest.approx(1200.0)


# ─── PATTERN 5: VSP price condition ───────────────────────────────
class TestPattern5_PriceConditionAtVSP:
    def test_at_vsp_only(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='HAIER', promoterRate=400,
                   priceCondition='at_vsp')
        _seed_sale(db, quantity=1, salesValue=38000, vspPrice=38000)  # at VSP ✓
        _seed_sale(db, quantity=1, salesValue=35000, vspPrice=38000)  # below VSP ✗

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        # Only the VSP-priced unit qualifies → 1 × 400
        assert inc['totalIncentive'] == pytest.approx(400.0)


# ─── PATTERN 6: role-target gate ──────────────────────────────────
class TestPattern6_TargetGate:
    def test_manager_target_gate(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _async(db.store_category_targets.delete_many({'month': TEST_MONTH}))

        # Rule: ₹400 SM, target-gated
        _seed_rule(db, applicableTo='store_manager', categories=['COOLING PRODUCTS'],
                   managerRate=400, requiresMonthlyTargetMet=True,
                   requiresMonthlyTargetMetAppliesTo='manager')
        # Target 100 units, store only sold 5 → SM should get 0
        _async(db.store_category_targets.insert_one({
            'id': str(uuid.uuid4()), 'storeId': TEST_STORE,
            'category': 'COOLING PRODUCTS', 'month': TEST_MONTH,
            'targetQty': 100, 'targetValue': 3500000,
        }))
        _seed_sale(db, quantity=5)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'store_manager')
        assert inc is not None
        assert inc['totalIncentive'] == pytest.approx(0.0)
        # The disqualifier reason is stored on the breakdown
        assert any('target' in (c.get('disqualifierReason') or '').lower()
                   for c in inc['categoryBreakdown'])


# ─── PATTERN 7: cumulative monthly slab ───────────────────────────
class TestPattern7_CumulativeSlab:
    def test_cooler_slab_payout(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='AISEN', categories=['COOLING PRODUCTS'],
                   incentiveType='slab_units',
                   slabs=[
                       {'minUnits': 100, 'payoutFlat': 15000},
                       {'minUnits': 150, 'payoutFlat': 20000},
                       {'minUnits': 200, 'payoutFlat': 27500},
                   ])
        # 175 units sold → hits 150-slab (₹20k flat), not 200
        _seed_sale(db, brand='AISEN', quantity=175)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        assert inc['totalIncentive'] == pytest.approx(20000.0)
        # Verify next-slab info present
        cat = inc['categoryBreakdown'][0]
        assert cat['achievedSlab']['minUnits'] == 150
        assert cat['nextSlab']['minUnits'] == 200
        assert cat['unitsToNext'] == 25


# ─── PATTERN 8: percent of sales value ────────────────────────────
class TestPattern8_PercentOfSales:
    def test_half_percent_of_sales(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='HAIER', incentiveType='percent_sales',
                   promoterRate=0.5)  # 0.5% of sales
        _seed_sale(db, quantity=2, salesValue=100000)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        assert inc['totalIncentive'] == pytest.approx(500.0)  # 0.5% × 100,000


# ─── PATTERN 9: EOL penalty modifier ──────────────────────────────
class TestPattern9_EolPenalty:
    def test_eol_below_threshold_halves(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        # Rule with EOL ≥5% requirement; below → halve
        _seed_rule(db, brand='HAIER', promoterRate=1000,
                   penaltyReductionIfEolBelow=5.0,
                   penaltyReductionFactor=0.5)
        # 1 unit only — 0% EOL contribution → penalty triggers
        _seed_sale(db, quantity=1, eol='N')

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        assert inc['totalIncentive'] == pytest.approx(500.0)
        cat = inc['categoryBreakdown'][0]
        assert 'EOL' in (cat.get('appliedPenalty') or '')


# ─── PATTERN 10: minimum monthly units ────────────────────────────
class TestPattern10_MinMonthlyUnits:
    def test_below_min_disqualifies(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='HAIER', promoterRate=250,
                   minMonthlyUnits=3, minMonthlyUnitsAppliesTo='promoter')
        _seed_sale(db, quantity=2)  # below min

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        assert inc['totalIncentive'] == pytest.approx(0.0)
        cat = inc['categoryBreakdown'][0]
        assert 'min' in (cat.get('disqualifierReason') or '').lower()

    def test_at_min_qualifies(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='HAIER', promoterRate=250,
                   minMonthlyUnits=3, minMonthlyUnitsAppliesTo='promoter')
        _seed_sale(db, quantity=3)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        assert inc['totalIncentive'] == pytest.approx(750.0)


# ─── PATTERN 11: mixed slab (flat + per-unit) ─────────────────────
class TestPattern11_MixedSlab:
    def test_solar_mixed_slab(self, db):
        """2 cases → ₹5k total (flat); 5+ cases → ₹3.5k/case (per-unit)."""
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, categories=['SOLAR'], incentiveType='slab_mixed',
                   slabs=[
                       {'minUnits': 2, 'payoutFlat': 5000},
                       {'minUnits': 3, 'payoutPerUnit': 3000},
                       {'minUnits': 5, 'payoutPerUnit': 3500},
                   ])
        # Sell 6 solar units → 6 × 3500 = 21000
        _seed_sale(db, category='SOLAR', quantity=6)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        assert inc['totalIncentive'] == pytest.approx(21000.0)


# ─── PATTERN 12: discount disqualifier ────────────────────────────
class TestPattern12_DiscountDisqualifier:
    def test_high_discount_disqualifies(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        _seed_rule(db, brand='HAIER', promoterRate=500,
                   maxDiscountPercent=5.0)
        # VSP 38k, sold at 30k → discount = 21% → disqualified
        _seed_sale(db, quantity=1, salesValue=30000, vspPrice=38000)
        # VSP 38k, sold at 37k → discount = 2.6% → qualifies
        _seed_sale(db, quantity=1, salesValue=37000, vspPrice=38000)

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'promoter')
        # Only the low-discount unit qualifies → 1 × 500
        assert inc['totalIncentive'] == pytest.approx(500.0)


# ─── PATTERN 4: multi-brand OR list ───────────────────────────────
class TestPattern4_MultiBrandOR:
    def test_water_heater_brand_list(self, db):
        _async(db.sales_transactions.delete_many({'month': TEST_MONTH}))
        _async(db.incentive_rules.delete_many({'name': {'$regex': '^TEST_'}}))
        # Rule: water heater across 5 brands → ₹200 SM
        _seed_rule(db, applicableTo='store_manager',
                   brands=['RACOLD', 'HINDWARE', 'AISEN', 'USHA', 'V-GUARD'],
                   categories=['HOME APPLIANCES'], managerRate=200)
        _seed_sale(db, brand='RACOLD', category='HOME APPLIANCES', quantity=1)
        _seed_sale(db, brand='HINDWARE', category='HOME APPLIANCES', quantity=2)
        _seed_sale(db, brand='SAMSUNG', category='HOME APPLIANCES', quantity=10)  # not in brand list

        _async(recalculate_month_v2(TEST_MONTH))
        inc = _get_incentive(db, 'store_manager')
        # 1 + 2 = 3 qualifying units × 200
        assert inc is not None
        assert inc['totalIncentive'] == pytest.approx(600.0)
