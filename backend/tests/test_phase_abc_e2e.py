"""End-to-end HTTP tests for:
  - /api/admin/targets/* (template, upload, list, single upsert, delete)
  - /api/admin/incentives/publish-to-payouts (manual bridge)
  - /api/admin/incentive/rule-sessions (AI sessions list — no live GPT)
  - /api/admin/incentive/save-rules (commit parsed AI rules)
"""
from __future__ import annotations

import io
import os
import uuid
from datetime import datetime, timezone

import openpyxl
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f'{BASE_URL}/api'

ADMIN_EMAIL = 'admin@retailflow.com'
ADMIN_PASSWORD = 'admin123'
INCHARGE_EMAIL = 'incharge1@vp.com'
INCHARGE_PASSWORD = 'incharge123'


def _login(email, password):
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()['token']


def _h(token):
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture(scope='module')
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope='module')
def incharge_token():
    return _login(INCHARGE_EMAIL, INCHARGE_PASSWORD)


# ─── 1. Targets ───────────────────────────────────────────────────
class TestTargetsTemplate:
    def test_download_template_admin(self, admin_token):
        r = requests.get(f'{API}/admin/targets/template', headers=_h(admin_token), timeout=30)
        assert r.status_code == 200
        # Must return a workbook
        wb = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True)
        ws = wb.active
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        assert 'StoreId' in headers and 'Category' in headers and 'Month' in headers
        assert 'TargetQty' in headers and 'TargetValue' in headers

    def test_template_blocked_for_incharge(self, incharge_token):
        r = requests.get(f'{API}/admin/targets/template', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 403


class TestTargetsUpload:
    def test_upload_targets(self, admin_token):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['StoreId', 'Category', 'Month', 'TargetQty', 'TargetValue'])
        ws.append(['STR001', 'COOLING PRODUCTS', '2026-07', 80, 2400000])
        ws.append(['STR001', 'HOME APPLIANCES', '2026-07', 40, 1200000])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        r = requests.post(
            f'{API}/admin/targets/upload',
            files={'file': ('t.xlsx', buf.read())},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['ingested'] == 2
        assert body['errorRows'] == 0
        assert '2026-07' in body['months']

    def test_rejects_bad_month_format(self, admin_token):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['StoreId', 'Category', 'Month', 'TargetQty', 'TargetValue'])
        ws.append(['STR001', 'COOLING PRODUCTS', '2026-7', 50, 1500000])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        r = requests.post(
            f'{API}/admin/targets/upload',
            files={'file': ('t.xlsx', buf.read())},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['ingested'] == 0
        assert body['errorRows'] == 1

    def test_rejects_non_xlsx(self, admin_token):
        r = requests.post(
            f'{API}/admin/targets/upload',
            files={'file': ('t.csv', b'a,b,c')},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400


class TestTargetsListAndUpsert:
    def test_list_targets(self, admin_token):
        r = requests.get(f'{API}/admin/targets?month=2026-07', headers=_h(admin_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert 'targets' in body
        # At least the 2 from the upload test
        assert body['count'] >= 2

    def test_single_upsert(self, admin_token):
        payload = {'storeId': 'STR001', 'category': 'COOLING PRODUCTS',
                   'month': '2026-08', 'targetQty': 60, 'targetValue': 1800000}
        r = requests.post(
            f'{API}/admin/targets', json=payload,
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['success'] is True

        # Second call → update path
        payload['targetQty'] = 75
        r = requests.post(
            f'{API}/admin/targets', json=payload,
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200

    def test_delete(self, admin_token):
        # First create
        payload = {'storeId': 'STR001', 'category': 'DELETE-TEST',
                   'month': '2026-12', 'targetQty': 1, 'targetValue': 100}
        requests.post(f'{API}/admin/targets', json=payload,
                      headers=_h(admin_token), timeout=30)
        r = requests.delete(
            f'{API}/admin/targets/STR001/DELETE-TEST/2026-12',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        assert r.json()['deleted'] == 1

    def test_list_blocked_for_incharge(self, incharge_token):
        r = requests.get(f'{API}/admin/targets', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 403


# ─── 2. Bridge — manual publish ───────────────────────────────────
class TestPublishBridge:
    def _seed_incentive(self, admin_token, month='2026-11', amount=2500.0):
        """Create a synthetic locked incentive row via direct DB access via
        the existing /admin/sap/push-sales? No — that creates sales not
        incentives. Use the recalc trigger or create a row by hand."""
        # We can call the publish endpoint without seeding — it will simply
        # return zero rows. Below we directly use the publish endpoint.
        pass

    def test_publish_to_payouts_admin_only(self, incharge_token):
        r = requests.post(
            f'{API}/admin/incentives/publish-to-payouts?month=2026-09',
            headers=_h(incharge_token), timeout=30,
        )
        assert r.status_code == 403

    def test_publish_empty_month_succeeds(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentives/publish-to-payouts?month=2099-01',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        # No incentive data for 2099-01 → should return zero counts
        assert body['published'] == 0
        assert body['updated'] == 0
        assert body['skipped'] == 0

    def test_publish_role_validation(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentives/publish-to-payouts?month=2026-09&role=manager',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_publish_with_include_projected(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentives/publish-to-payouts?month=2099-02&include_projected=true',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['month'] == '2099-02'
        # batchId present
        assert 'batchId' in body


# ─── 3. AI Rule Engine — endpoint surface (no live GPT call) ──────
class TestAIEndpointsSurface:
    def test_list_sessions_admin_only(self, incharge_token):
        r = requests.get(f'{API}/admin/incentive/rule-sessions', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 403

    def test_list_sessions_initial_empty(self, admin_token):
        r = requests.get(f'{API}/admin/incentive/rule-sessions', headers=_h(admin_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert 'sessions' in body
        assert isinstance(body['sessions'], list)

    def test_get_unknown_session(self, admin_token):
        r = requests.get(
            f'{API}/admin/incentive/rule-sessions/does-not-exist',
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 404

    def test_save_rules_admin_only(self, incharge_token):
        r = requests.post(
            f'{API}/admin/incentive/save-rules',
            json={'sessionId': 'x', 'rules': [{'name': 'X'}]},
            headers=_h(incharge_token), timeout=30,
        )
        assert r.status_code == 403

    def test_save_rules_empty_list_400(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentive/save-rules',
            json={'sessionId': 'x', 'rules': []},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_save_rules_persists_v2_fields(self, admin_token):
        session_id = f'manual-test-{uuid.uuid4().hex[:8]}'
        payload = {
            'sessionId': session_id,
            'rules': [
                {
                    'name': f'AI-TEST-{uuid.uuid4().hex[:6]}',
                    'applicableTo': 'promoter',
                    'incentiveType': 'per_unit',
                    'brands': ['EUREKA', 'AQUAGUARD'],
                    'categories': ['HOME APPLIANCES'],
                    'minVspPrice': 10000, 'maxVspPrice': 15000,
                    'promoterRate': 250, 'managerRate': 100,
                    'priceCondition': 'at_vsp',
                    'minMonthlyUnits': 3,
                    'minMonthlyUnitsAppliesTo': 'store_manager',
                    'validFrom': '2026-09-01',
                    'validTo': '2027-08-31',
                    'active': True,
                    '_aiNotes': 'Test rule covering brand-list + price-band + min-units'
                }
            ]
        }
        r = requests.post(
            f'{API}/admin/incentive/save-rules',
            json=payload, headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['inserted'] == 1
        assert body['errors'] == []

    def test_rules_chat_unknown_session_404(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentive/rules-chat',
            json={'sessionId': 'nope', 'message': 'change AC rate to 600'},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 404

    def test_text_parser_empty_400(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentive/rules-from-text',
            json={'text': ''}, headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400
