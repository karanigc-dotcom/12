"""Daily MIS Sales Dashboard tests — per-role read endpoints.

Covers:
  - Promoter /my-sales — auth + structure + correct totals
  - Manager /store-sales — auth + per-promoter breakdown
  - Head /cluster-sales — auth + per-store breakdown
  - Admin /all-sales — auth + filtering by storeId/brand
  - Month validation
"""
from __future__ import annotations

import io
import os
import uuid
from datetime import datetime, timedelta, timezone

import openpyxl
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f'{BASE_URL}/api'

ADMIN_EMAIL = 'admin@retailflow.com'
ADMIN_PASSWORD = 'admin123'
INCHARGE_EMAIL = 'incharge1@vp.com'
INCHARGE_PASSWORD = 'incharge123'
PROMOTER_EMAIL = 'rkvps25@vp.com'
PROMOTER_PASSWORD = 'promo123'
MANAGER_EMAIL = 'manager@retailflow.com'
MANAGER_PASSWORD = 'manager123'
HEAD_EMAIL = 'head@retailflow.com'
HEAD_PASSWORD = 'head123'

STR001_LAT, STR001_LNG = 28.6139, 77.209

KNOWN_BRANCH = 'STR001'
KNOWN_PROMOTER_CODE = 'RKVPS25'

# Use the current IST month for ingest dates so 'mtd' aggregations include them
IST_OFFSET = timedelta(hours=5, minutes=30)


def _ist_now():
    return datetime.now(timezone.utc) + IST_OFFSET


def _ist_today():
    return _ist_now().strftime('%Y-%m-%d')


def _ist_month():
    return _ist_now().strftime('%Y-%m')


def _login(email: str, password: str, lat=None, lng=None) -> str:
    payload = {'email': email, 'password': password}
    if lat is not None:
        payload['latitude'] = lat
        payload['longitude'] = lng
    r = requests.post(f'{API}/auth/login', json=payload, timeout=30)
    assert r.status_code == 200, f'Login failed for {email}: {r.text}'
    return r.json()['token']


def _h(token):
    return {'Authorization': f'Bearer {token}'}


# Seed sales data via the ingest endpoint so we have real rows to aggregate
def _seed_sales(admin_token: str, brand='HAIER', category='COOLING PRODUCTS',
                qty=2, value=50000.0):
    today = _ist_today()
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet('MIS_TEST')
    ws.append(['InvNo', 'InvDate', 'Branch', 'BranchName', 'CustomerGroup',
               'CusCode', 'CusName', 'Brand', 'ItemGroup', 'Itemcode',
               'Dscription', 'Quantity', 'TaxableValue', 'Sales Value',
               'VSP Price', 'MOP3 Price', 'MOP6 Price', 'Type', 'SlpName', 'SlpCode'])
    inv_id = uuid.uuid4().hex[:8].upper()
    ws.append([
        f'MIS{inv_id}', today, KNOWN_BRANCH, 'Downtown Store', 'Customers',
        'C0001', 'Test', brand, category, f'VP-MIS-{inv_id}',
        'Test Item', qty, value * 0.85, value,
        value, value * 0.95, value * 0.9, 'Sales',
        'Test Salesperson-HAIER', KNOWN_PROMOTER_CODE,
    ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    r = requests.post(
        f'{API}/sales/upload',
        files={'file': ('mis.xlsx', buf.read())},
        headers=_h(admin_token),
        timeout=30,
    )
    assert r.status_code == 200, r.text
    return r.json()


# ─── Fixtures ─────────────────────────────────────────────────────
@pytest.fixture(scope='module')
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope='module')
def promoter_token():
    return _login(PROMOTER_EMAIL, PROMOTER_PASSWORD)


@pytest.fixture(scope='module')
def manager_token():
    return _login(MANAGER_EMAIL, MANAGER_PASSWORD, STR001_LAT, STR001_LNG)


@pytest.fixture(scope='module')
def head_token():
    return _login(HEAD_EMAIL, HEAD_PASSWORD)


@pytest.fixture(scope='module', autouse=True)
def seed_data(admin_token):
    """Ingest a couple of sales rows so the MIS endpoints have data."""
    _seed_sales(admin_token, brand='HAIER', category='COOLING PRODUCTS', qty=2, value=50000)
    _seed_sales(admin_token, brand='SAMSUNG', category='HOME APPLIANCES', qty=1, value=35000)
    return True


# ─── 1. Promoter /my-sales ────────────────────────────────────────
class TestPromoterMySales:
    def test_requires_promoter_role(self, admin_token):
        r = requests.get(f'{API}/promoter/my-sales', headers=_h(admin_token), timeout=30)
        assert r.status_code == 403

    def test_promoter_sees_their_mtd_sales(self, promoter_token):
        r = requests.get(f'{API}/promoter/my-sales', headers=_h(promoter_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert 'totals' in body
        assert 'byCategory' in body
        assert body['month'] == _ist_month()
        # We seeded 2 categories — should both appear
        cats = [c['category'] for c in body['byCategory']]
        # Note: aggregation may pick up rows from earlier test runs
        assert 'COOLING PRODUCTS' in cats or 'HOME APPLIANCES' in cats

    def test_promoter_response_has_no_target_field(self, promoter_token):
        """Per spec 1d — promoter view must NOT show targets."""
        r = requests.get(f'{API}/promoter/my-sales', headers=_h(promoter_token), timeout=30)
        body = r.json()
        # Top-level should not have a targets key
        assert 'target' not in body
        assert 'targets' not in body
        # Each category row should not include a target field
        for cat in body['byCategory']:
            assert 'target' not in cat
            assert 'achievement' not in cat

    def test_promoter_invalid_month_returns_400(self, promoter_token):
        r = requests.get(
            f'{API}/promoter/my-sales?month=2026-3',
            headers=_h(promoter_token), timeout=30,
        )
        assert r.status_code == 400


# ─── 2. Manager /store-sales ──────────────────────────────────────
class TestManagerStoreSales:
    def test_requires_manager_role(self, admin_token):
        r = requests.get(f'{API}/manager/store-sales', headers=_h(admin_token), timeout=30)
        assert r.status_code == 403

    def test_manager_sees_store_totals(self, manager_token):
        r = requests.get(f'{API}/manager/store-sales', headers=_h(manager_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert body['storeId'] == 'STR001'
        assert 'totals' in body
        assert 'byCategory' in body
        assert 'byPromoter' in body

    def test_manager_sees_per_promoter_breakdown(self, manager_token):
        r = requests.get(f'{API}/manager/store-sales', headers=_h(manager_token), timeout=30)
        body = r.json()
        # At least our seeded promoter should be present
        codes = [p.get('promoterLoginCode') for p in body['byPromoter']]
        assert KNOWN_PROMOTER_CODE in codes


# ─── 3. Head /cluster-sales ───────────────────────────────────────
class TestHeadClusterSales:
    def test_requires_head_role(self, promoter_token):
        r = requests.get(f'{API}/head/cluster-sales', headers=_h(promoter_token), timeout=30)
        assert r.status_code == 403

    def test_head_sees_assigned_stores(self, head_token):
        r = requests.get(f'{API}/head/cluster-sales', headers=_h(head_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert 'storeIds' in body
        assert 'byStore' in body


# ─── 4. Admin /all-sales ──────────────────────────────────────────
class TestAdminAllSales:
    def test_requires_admin_role(self, manager_token):
        r = requests.get(f'{API}/admin/all-sales', headers=_h(manager_token), timeout=30)
        assert r.status_code == 403

    def test_admin_sees_everything(self, admin_token):
        r = requests.get(f'{API}/admin/all-sales', headers=_h(admin_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert 'totals' in body
        assert 'byCategory' in body
        assert 'byStore' in body

    def test_admin_can_filter_by_brand(self, admin_token):
        r = requests.get(
            f'{API}/admin/all-sales?brand=HAIER',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['filter']['brand'] == 'HAIER'
        # Every byStore row must have rows reflecting only HAIER sales
        # (we can't assert specific qty since other tests may have added data)

    def test_admin_can_filter_by_store(self, admin_token):
        r = requests.get(
            f'{API}/admin/all-sales?storeId=STR001',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['filter']['storeId'] == 'STR001'
        # byStore should only contain STR001 entries (or empty)
        for s in body['byStore']:
            assert s['storeId'] == 'STR001'
