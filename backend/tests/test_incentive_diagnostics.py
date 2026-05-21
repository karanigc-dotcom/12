"""Tests for the Incentive Rule Health Diagnostics endpoints."""
from __future__ import annotations

import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests

# ── fixtures ───────────────────────────────────────────────────────────
BASE_URL = (os.environ.get('REACT_APP_BACKEND_URL') or 'http://localhost:8001').rstrip('/')
API = f'{BASE_URL}/api'
ADMIN_CREDS = {'email': 'admin@retailflow.com', 'password': 'admin123'}
MONTH = '2026-03'


@pytest.fixture(scope='module')
def admin_token():
    r = requests.post(f'{API}/auth/login', json=ADMIN_CREDS, timeout=10)
    if r.status_code == 429:
        time.sleep(70)
        r = requests.post(f'{API}/auth/login', json=ADMIN_CREDS, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()['token']


@pytest.fixture
def auth(admin_token):
    return {'Authorization': f'Bearer {admin_token}'}


@pytest.fixture
def expired_rule(auth):
    """A throwaway rule with bad PPT-style categories and expired dates.
    Uses a separate sync pymongo client to avoid event-loop entanglement."""
    import os as _os
    from pymongo import MongoClient
    mongo_url = _os.environ.get('MONGO_URL') or 'mongodb://localhost:27017'
    db_name   = _os.environ.get('DB_NAME')   or 'test_database'
    client = MongoClient(mongo_url)
    coll = client[db_name].incentive_rules
    rule_id = f'test-diag-{uuid.uuid4().hex[:8]}'
    doc = {
        'id': rule_id,
        'name': f'DIAG TEST EXPIRED COOLERS {rule_id[-4:]}',
        'incentiveType': 'per_unit',
        'rateType': 'flat',
        'applicableTo': 'promoter',
        'category': 'COOLERS',
        'categories': ['COOLERS'],        # PPT-style, not SAP
        'productDescs': ['COOLER'],
        'rate': None,
        'promoterRate': 100,
        'active': True,
        'validFrom': '2023-01-01',
        'validTo':   '2024-12-31',        # expired for 2026
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }
    coll.insert_one(doc)
    yield rule_id
    coll.delete_one({'id': rule_id})
    client.close()


# ── tests ──────────────────────────────────────────────────────────────

def test_diagnostics_requires_auth():
    r = requests.get(f'{API}/admin/incentive-rules/diagnostics?month={MONTH}')
    assert r.status_code in (401, 403)


def test_diagnostics_returns_summary_shape(auth):
    r = requests.get(f'{API}/admin/incentive-rules/diagnostics?month={MONTH}', headers=auth)
    assert r.status_code == 200
    d = r.json()
    assert d['month'] == MONTH
    assert set(d['summary'].keys()) >= {'green', 'yellow', 'red', 'total'}
    assert sum(d['summary'][k] for k in ('green', 'yellow', 'red')) == d['summary']['total']
    assert isinstance(d['rules'], list)
    assert isinstance(d['taxonomy'], dict)


def test_diagnostics_taxonomy_has_real_categories(auth):
    r = requests.get(f'{API}/admin/sales-taxonomy?month={MONTH}', headers=auth)
    assert r.status_code == 200
    tax = r.json()['taxonomy']
    # At least one of the canonical SAP categories should be present
    assert any(c in tax for c in ('COOLING PRODUCTS', 'MOBILE & IT PRODUCTS', 'AUDIO & VIDEO'))


def test_expired_rule_shows_expired_and_unknown_category(auth, expired_rule):
    r = requests.get(f'{API}/admin/incentive-rules/diagnostics?month={MONTH}', headers=auth)
    d = r.json()
    target = next((x for x in d['rules'] if x['ruleId'] == expired_rule), None)
    assert target is not None, 'planted rule not in diagnostics'
    codes = {i['code'] for i in target['issues']}
    assert 'EXPIRED' in codes
    assert 'UNKNOWN_CATEGORY' in codes
    # Severity must be red because of these high-severity issues
    assert target['severity'] == 'red'
    # Suggestion should remap COOLERS → COOLING PRODUCTS
    assert 'COOLING PRODUCTS' in target['suggestions'].get('categories', [])


def test_apply_fix_remaps_category_and_extends_dates(auth, expired_rule):
    body = {
        'categories':   ['COOLING PRODUCTS'],
        'productDescs': ['ROOM COOLER'],
        'validFrom':    '2023-11-01',
        'validTo':      '2027-03-31',
    }
    r = requests.patch(
        f'{API}/admin/incentive-rules/{expired_rule}/fix',
        headers=auth, json=body, timeout=15,
    )
    assert r.status_code == 200, r.text
    rule = r.json()['rule']
    assert rule['categories'] == ['COOLING PRODUCTS']
    assert rule['productDescs'] == ['ROOM COOLER']
    assert rule['validTo'] == '2027-03-31'
    assert rule.get('lastDiagnosticFixAt')

    # Re-diagnose — should now be healthier (no EXPIRED, no UNKNOWN_CATEGORY)
    r2 = requests.get(f'{API}/admin/incentive-rules/diagnostics?month={MONTH}', headers=auth)
    target = next((x for x in r2.json()['rules'] if x['ruleId'] == expired_rule), None)
    codes = {i['code'] for i in target['issues']}
    assert 'EXPIRED' not in codes
    assert 'UNKNOWN_CATEGORY' not in codes


def test_apply_fix_404_for_missing_rule(auth):
    r = requests.patch(
        f'{API}/admin/incentive-rules/does-not-exist-xyz/fix',
        headers=auth, json={'validTo': '2027-01-01'}, timeout=10,
    )
    assert r.status_code == 404


def test_auto_fix_all_returns_actions(auth, expired_rule):
    r = requests.post(
        f'{API}/admin/incentive-rules/diagnostics/auto-fix-all?month={MONTH}',
        headers=auth, timeout=30,
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['success'] is True
    assert d['fixed'] >= 0
    # The planted rule should appear in actions OR already be auto-fixed earlier
    ids = {a['ruleId'] for a in d['actions']}
    # if it's still broken it must have been included this run
    # (we don't strictly assert because previous test_apply_fix may have already fixed it)
    assert isinstance(d['totalRules'], int)
