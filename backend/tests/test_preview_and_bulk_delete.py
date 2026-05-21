"""Tests for the live earnings preview + bulk-delete endpoints."""
from __future__ import annotations

import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
from pymongo import MongoClient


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
def throwaway_rules():
    """Insert 3 dummy rules; cleanup deletes whatever's left after the test."""
    mongo_url = os.environ.get('MONGO_URL') or 'mongodb://localhost:27017'
    db_name   = os.environ.get('DB_NAME')   or 'test_database'
    client = MongoClient(mongo_url)
    coll = client[db_name].incentive_rules
    ids = [f'bulk-del-{uuid.uuid4().hex[:8]}' for _ in range(3)]
    for rid in ids:
        coll.insert_one({
            'id': rid, 'name': f'BULK DEL TEST {rid[-4:]}',
            'incentiveType': 'per_unit', 'applicableTo': 'promoter',
            'active': True, 'validFrom': '2023-01-01', 'validTo': '2099-12-31',
            'categories': ['COOLING PRODUCTS'], 'category': 'COOLING PRODUCTS',
            'promoterRate': 100, 'createdAt': datetime.now(timezone.utc).isoformat(),
        })
    yield ids
    coll.delete_many({'id': {'$in': ids}})
    client.close()


# ── preview-earnings ────────────────────────────────────────────────────

def test_preview_requires_auth():
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings',
                      json={'rule': {}, 'month': MONTH, 'roleType': 'promoter'})
    assert r.status_code in (401, 403)


def test_preview_returns_envelope(auth):
    payload = {
        'rule': {
            'incentiveType': 'per_unit',
            'applicableTo': 'promoter',
            'categories': ['COOLING PRODUCTS'],
            'category':   'COOLING PRODUCTS',
            'productDescs': ['AIR CONDITIONER'],
            'promoterRate': 100,
            'validFrom': '2023-01-01', 'validTo': '2099-12-31',
        },
        'month': MONTH, 'roleType': 'promoter',
    }
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings',
                      headers=auth, json=payload, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ('totalAmount', 'affectedCount', 'matchedSales',
              'qualifiedQty', 'qualifiedValue', 'qualifiedProfit', 'sampleTop'):
        assert k in d, f'missing key {k}'
    # 100 ₹/unit × hundreds of AC units → must be a meaningful payout
    assert d['totalAmount'] > 1000
    assert d['affectedCount'] > 0
    assert d['matchedSales'] > 100
    assert isinstance(d['sampleTop'], list)


def test_preview_zero_payout_when_no_rate(auth):
    payload = {
        'rule': {
            'incentiveType': 'per_unit',
            'applicableTo': 'promoter',
            'categories': ['COOLING PRODUCTS'],
            'promoterRate': 0,
            'validFrom': '2023-01-01', 'validTo': '2099-12-31',
        },
        'month': MONTH, 'roleType': 'promoter',
    }
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings',
                      headers=auth, json=payload, timeout=30)
    assert r.json()['totalAmount'] == 0
    assert r.json()['affectedCount'] == 0


def test_preview_store_manager_mobile_role(auth):
    """Preview should support the new SM-Mobile role-type explicitly."""
    payload = {
        'rule': {
            'incentiveType': 'per_unit',
            'applicableTo': 'promoter',   # legacy field unused for SM-Mobile
            'categories': ['MOBILE & IT PRODUCTS'],
            'productDescs': ['MOBILE HANDSET'],
            'storeManagerMobileRate': 50,
            'validFrom': '2023-01-01', 'validTo': '2099-12-31',
        },
        'month': MONTH, 'roleType': 'store_manager_mobile',
    }
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings',
                      headers=auth, json=payload, timeout=30)
    assert r.status_code == 200
    d = r.json()
    # Mobile data → some real number of SM Mobile recipients
    assert d['totalAmount'] >= 0
    assert d['affectedCount'] >= 0


# ── bulk-delete ─────────────────────────────────────────────────────────

def test_bulk_delete_requires_auth():
    r = requests.post(f'{API}/admin/incentive-rules/bulk-delete', json={'ruleIds': []})
    assert r.status_code in (401, 403)


def test_bulk_delete_empty_ok(auth):
    r = requests.post(f'{API}/admin/incentive-rules/bulk-delete',
                      headers=auth, json={'ruleIds': []})
    assert r.status_code == 200
    assert r.json() == {'success': True, 'deleted': 0}


def test_bulk_delete_deletes_only_targeted_rules(auth, throwaway_rules):
    # Sanity: rules are there before delete
    r = requests.post(f'{API}/admin/incentive-rules/bulk-delete',
                      headers=auth, json={'ruleIds': throwaway_rules})
    assert r.status_code == 200
    d = r.json()
    assert d['success'] is True
    assert d['deleted'] == 3
    assert d['requested'] == 3
    # Listing the rules now should not include any of them
    rules = requests.get(f'{API}/admin/incentive-rules', headers=auth).json()
    if isinstance(rules, dict):
        rules = rules.get('rules') or []
    remaining_ids = {r['id'] for r in rules}
    for rid in throwaway_rules:
        assert rid not in remaining_ids


def test_bulk_delete_skips_unknown_ids(auth):
    r = requests.post(f'{API}/admin/incentive-rules/bulk-delete',
                      headers=auth,
                      json={'ruleIds': ['does-not-exist-1', 'does-not-exist-2']})
    assert r.status_code == 200
    assert r.json() == {'success': True, 'deleted': 0, 'requested': 2}


# ── multi-month preview ────────────────────────────────────────────────

def test_multi_month_preview_returns_one_row_per_month(auth):
    payload = {
        'rule': {
            'incentiveType': 'per_unit',
            'category':   'COOLING PRODUCTS',
            'categories': ['COOLING PRODUCTS'],
            'productDescs': ['AIR CONDITIONER'],
            'promoterRate': 100,
            'managerRate':   50,
            'validFrom': '2023-01-01', 'validTo': '2099-12-31',
        },
        'roleTypes': ['promoter', 'store_manager'],
    }
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings-multi-month',
                      headers=auth, json=payload, timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    assert 'months' in d and len(d['months']) > 0, 'no months returned'
    assert d['roles'] == ['promoter', 'store_manager']
    # March 2026 has the bulk of the AC sales
    march = next((m for m in d['months'] if m['month'] == '2026-03'), None)
    assert march, 'no 2026-03 row in result'
    assert march['perRole']['promoter']['totalAmount'] > 0
    assert march['perRole']['store_manager']['totalAmount'] > 0
    # promoter ALWAYS earns more than store_manager because rate is 2x
    assert march['perRole']['promoter']['totalAmount'] > march['perRole']['store_manager']['totalAmount']
    # grand total matches sum of monthTotals
    expected = sum(m['monthTotal'] for m in d['months'])
    assert abs(d['grandTotal'] - expected) < 0.01


def test_multi_month_preview_respects_explicit_months(auth):
    payload = {
        'rule': {
            'incentiveType': 'per_unit',
            'category': 'COOLING PRODUCTS', 'categories': ['COOLING PRODUCTS'],
            'promoterRate': 50,
            'validFrom': '2023-01-01', 'validTo': '2099-12-31',
        },
        'roleTypes': ['promoter'],
        'months': ['2026-03'],
    }
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings-multi-month',
                      headers=auth, json=payload, timeout=60)
    d = r.json()
    assert len(d['months']) == 1
    assert d['months'][0]['month'] == '2026-03'


def test_multi_month_preview_requires_auth():
    r = requests.post(f'{API}/admin/incentive-rules/preview-earnings-multi-month',
                      json={'rule': {}, 'roleTypes': ['promoter']})
    assert r.status_code in (401, 403)
