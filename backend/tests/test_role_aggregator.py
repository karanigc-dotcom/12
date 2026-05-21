"""Tests for the cross-role aggregator (role_aggregator.py)."""
import os
import uuid
import asyncio
import pytest
import requests

API = f"{os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001')}/api"


@pytest.fixture(scope='module')
def admin_token():
    r = requests.post(
        f'{API}/auth/login',
        json={'email': 'admin@retailflow.com', 'password': 'admin123'},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    return r.json()['token']


def H(token):
    return {'Authorization': f'Bearer {token}'}


# ────────────────────────────────────────────────────────────────────────
# 1. Config endpoints
# ────────────────────────────────────────────────────────────────────────
def test_default_config_returns_known_pools(admin_token):
    r = requests.get(f'{API}/admin/aggregator-rules', headers=H(admin_token), timeout=15)
    assert r.status_code == 200, r.text
    body = r.json()
    # Defaults present
    for key in ('smPool', 'billingExecPool', 'mobileSmPool', 'mobileDmPool',
                'dmPayout', 'growthBonus', 'solarPool'):
        assert key in body, f'missing pool: {key}'
    # SM defaults to 90% enabled, BE to 10% enabled
    assert body['smPool']['percentOfPool'] == 90.0
    assert body['smPool']['enabled'] is True
    assert body['billingExecPool']['percentOfPool'] == 10.0
    # Growth/Solar/DM must default OFF
    assert body['dmPayout']['enabled'] is False
    assert body['growthBonus']['enabled'] is False
    assert body['solarPool']['enabled'] is False


def test_put_config_persists_and_versions(admin_token):
    # Get current
    cur = requests.get(f'{API}/admin/aggregator-rules', headers=H(admin_token), timeout=15).json()
    v0 = cur.get('version', 0)
    # Patch SM to 88 / BE to 12
    body = {
        'smPool': {'percentOfPool': 88.0},
        'billingExecPool': {'percentOfPool': 12.0},
    }
    r = requests.put(f'{API}/admin/aggregator-rules', headers=H(admin_token), json=body, timeout=15)
    assert r.status_code == 200, r.text
    after = r.json()
    assert after['smPool']['percentOfPool'] == 88.0
    assert after['billingExecPool']['percentOfPool'] == 12.0
    assert after.get('version', 0) == v0 + 1
    # Restore defaults so other tests stay deterministic
    requests.put(
        f'{API}/admin/aggregator-rules',
        headers=H(admin_token),
        json={'smPool': {'percentOfPool': 90.0}, 'billingExecPool': {'percentOfPool': 10.0}},
        timeout=15,
    )


def test_put_config_rejects_non_admin():
    # Login as promoter (rkvps25 is a known test promoter)
    pr = requests.post(
        f'{API}/auth/login',
        json={'email': 'rkvps25@retailflow.com', 'password': 'rkvps25'},
        timeout=15,
    )
    # If credentials aren't seeded skip gracefully
    if pr.status_code != 200:
        pytest.skip('rkvps25 promoter not seeded — skipping non-admin gate test')
    tok = pr.json()['token']
    r = requests.put(
        f'{API}/admin/aggregator-rules',
        headers={'Authorization': f'Bearer {tok}'},
        json={'smPool': {'percentOfPool': 50.0}},
        timeout=15,
    )
    assert r.status_code == 403, r.text


# ────────────────────────────────────────────────────────────────────────
# 2. Recalc + payout endpoints
# ────────────────────────────────────────────────────────────────────────
def test_recalc_role_payouts_runs(admin_token):
    r = requests.post(
        f'{API}/admin/recalculate-role-payouts?month=2026-03',
        headers=H(admin_token), timeout=60,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['success'] is True
    assert body['month'] == '2026-03'
    assert body['storesProcessed'] >= 0  # may be 0 if no promoter rows yet
    assert isinstance(body['grandTotal'], (int, float))


def test_fetch_store_payouts_after_recalc(admin_token):
    # First make sure a recalc has run
    requests.post(
        f'{API}/admin/recalculate-role-payouts?month=2026-03',
        headers=H(admin_token), timeout=60,
    )
    r = requests.get(
        f'{API}/admin/role-payouts/stores?month=2026-03',
        headers=H(admin_token), timeout=20,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['month'] == '2026-03'
    assert isinstance(body['rows'], list)
    if body['rows']:
        first = body['rows'][0]
        assert 'shares' in first and 'beneficiaries' in first and 'pools' in first
        s = first['shares']
        # Math sanity — total = sum of shares
        computed = s['smShare'] + s['billingExecShare'] + s['mobileSmShare']
        assert abs(first['total'] - computed) < 0.01, first


def test_fetch_dm_payouts(admin_token):
    r = requests.get(
        f'{API}/admin/role-payouts/dms?month=2026-03',
        headers=H(admin_token), timeout=20,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['month'] == '2026-03'
    assert isinstance(body['rows'], list)


# ────────────────────────────────────────────────────────────────────────
# 3. 90/10 math correctness
# ────────────────────────────────────────────────────────────────────────
def test_90_10_split_math_is_exact(admin_token):
    """For any store with non-mobile promoter payout > 0, SM share + BE share
    must equal exactly 100% of the non-mobile pool (within rounding)."""
    r = requests.get(
        f'{API}/admin/role-payouts/stores?month=2026-03',
        headers=H(admin_token), timeout=20,
    )
    rows = r.json().get('rows', [])
    samples = [row for row in rows if row.get('pools', {}).get('nonMobilePromoterPool', 0) > 1000]
    if not samples:
        pytest.skip('No store with non-mobile pool > 1000 — skipping math check')
    for row in samples[:5]:
        pool = row['pools']['nonMobilePromoterPool']
        sm = row['shares']['smShare']
        be = row['shares']['billingExecShare']
        # Should be 90/10 exactly (default config)
        assert abs(sm - pool * 0.9) < 1.0, f'SM share off: {row}'
        assert abs(be - pool * 0.1) < 1.0, f'BE share off: {row}'


def test_mobile_50_50_split(admin_token):
    """Mobile SM + Mobile DM together must equal 100% of mobile pool (default 50/50)."""
    r = requests.get(
        f'{API}/admin/role-payouts/stores?month=2026-03',
        headers=H(admin_token), timeout=20,
    )
    rows = r.json().get('rows', [])
    samples = [row for row in rows if row.get('pools', {}).get('mobilePromoterPool', 0) > 100]
    if not samples:
        pytest.skip('No store with mobile pool > 100 — skipping mobile math check')
    for row in samples[:3]:
        pool = row['pools']['mobilePromoterPool']
        msm = row['shares']['mobileSmShare']
        mdm = row['shares']['mobileDmShare']
        assert abs(msm + mdm - pool) < 1.0, f'Mobile pool not fully allocated: {row}'


def test_disabled_pool_pays_zero(admin_token):
    """When a pool is disabled, its share field must be 0 even if the pool money exists."""
    # Disable BE pool
    requests.put(
        f'{API}/admin/aggregator-rules',
        headers=H(admin_token),
        json={'billingExecPool': {'enabled': False}},
        timeout=15,
    )
    requests.post(
        f'{API}/admin/recalculate-role-payouts?month=2026-03',
        headers=H(admin_token), timeout=60,
    )
    r = requests.get(
        f'{API}/admin/role-payouts/stores?month=2026-03',
        headers=H(admin_token), timeout=20,
    )
    rows = r.json().get('rows', [])
    if rows:
        for row in rows[:5]:
            assert row['shares']['billingExecShare'] == 0, row
    # Restore
    requests.put(
        f'{API}/admin/aggregator-rules',
        headers=H(admin_token),
        json={'billingExecPool': {'enabled': True, 'percentOfPool': 10.0}},
        timeout=15,
    )
    requests.post(
        f'{API}/admin/recalculate-role-payouts?month=2026-03',
        headers=H(admin_token), timeout=60,
    )


# ────────────────────────────────────────────────────────────────────────
# 4. Master-data gap badge endpoint (Part 1 sibling)
# ────────────────────────────────────────────────────────────────────────
def test_data_gap_summary(admin_token):
    r = requests.get(
        f'{API}/admin/sales/data-gap-summary?months=3',
        headers=H(admin_token), timeout=20,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert 'hasGap' in body and 'months' in body
    assert isinstance(body['months'], list)
    assert body['thresholdPct'] == 5.0
    # Every month entry has the expected fields
    for m in body['months']:
        for key in ('month', 'totalRows', 'ingestedWithUnknownPromoter',
                    'gapPct', 'uniqueUnknownCodes', 'overThreshold'):
            assert key in m, m
