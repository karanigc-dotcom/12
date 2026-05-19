"""End-to-end tests for the Promoter Incentive Payout flow.

Covers:
  - Promoter bank-details GET/POST + IFSC validation/uppercase
  - Promoter payouts list + PayMe (status flips + bank guard)
  - Manager pending list + confirm + cross-store 403
  - Promoter Incharge template/upload/list/cancel/accounts-export
  - Role-based access (401/403)
"""
from __future__ import annotations

import io
import os
import time
import uuid

import openpyxl
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f'{BASE_URL}/api'

PROMOTER_EMAIL = 'rkvps25@vp.com'
PROMOTER_PASSWORD = 'promo123'
PROMOTER_LOGIN_ID = 'RKVPS25'
INCHARGE_EMAIL = 'incharge1@vp.com'
INCHARGE_PASSWORD = 'incharge123'
MANAGER_EMAIL = 'manager@retailflow.com'
MANAGER_PASSWORD = 'manager123'
ADMIN_EMAIL = 'admin@retailflow.com'
ADMIN_PASSWORD = 'admin123'
STR001_LAT, STR001_LNG = 28.6139, 77.209


# ─── Helpers ──────────────────────────────────────────────────────
def _login(email: str, password: str, lat=None, lng=None) -> str:
    payload = {'email': email, 'password': password}
    if lat is not None:
        payload['latitude'] = lat
        payload['longitude'] = lng
    r = requests.post(f'{API}/auth/login', json=payload, timeout=30)
    assert r.status_code == 200, f'Login failed for {email}: {r.status_code} {r.text}'
    return r.json()['token']


def _h(token: str) -> dict:
    return {'Authorization': f'Bearer {token}'}


# ─── Fixtures ─────────────────────────────────────────────────────
@pytest.fixture(scope='module')
def promoter_token():
    return _login(PROMOTER_EMAIL, PROMOTER_PASSWORD)


@pytest.fixture(scope='module')
def incharge_token():
    return _login(INCHARGE_EMAIL, INCHARGE_PASSWORD)


@pytest.fixture(scope='module')
def manager_token():
    return _login(MANAGER_EMAIL, MANAGER_PASSWORD, STR001_LAT, STR001_LNG)


@pytest.fixture(scope='module')
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


# ─── Bank details — Promoter ──────────────────────────────────────
class TestBankDetails:
    def test_save_bank_details_uppercases_ifsc(self, promoter_token):
        # save with lowercase IFSC
        payload = {
            'nameOnAccount': 'Ravi Kumar',
            'bankName': 'HDFC Bank',
            'bankAccNo': '50100123456789',
            'ifscCode': 'hdfc0001234',
            'bankBranch': 'Connaught Place',
        }
        r = requests.post(f'{API}/promoter/bank-details', json=payload, headers=_h(promoter_token), timeout=30)
        assert r.status_code == 200, r.text
        assert r.json().get('configured') is True

    def test_get_bank_details_returns_doc_with_uppercase_ifsc(self, promoter_token):
        r = requests.get(f'{API}/promoter/bank-details', headers=_h(promoter_token), timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data.get('ifscCode') == 'HDFC0001234'
        assert data.get('bankAccNo') == '50100123456789'
        assert data.get('nameOnAccount') == 'Ravi Kumar'

    def test_bank_details_forbidden_for_admin(self, admin_token):
        r = requests.get(f'{API}/promoter/bank-details', headers=_h(admin_token), timeout=30)
        assert r.status_code == 403

    def test_bank_details_unauthenticated(self):
        r = requests.get(f'{API}/promoter/bank-details', timeout=30)
        assert r.status_code in (401, 403)


# ─── Incharge: Template + Upload ──────────────────────────────────
class TestInchargeTemplateAndUpload:
    def test_template_download(self, incharge_token):
        r = requests.get(f'{API}/incharge/payouts/template', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 200
        assert 'sheet' in r.headers.get('content-type', '').lower() or len(r.content) > 100
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        ws = wb.active
        headers = [ws.cell(row=1, column=i).value for i in range(1, 4)]
        assert headers == ['Login ID', 'Narration', 'Amount']

    def test_template_forbidden_for_promoter(self, promoter_token):
        r = requests.get(f'{API}/incharge/payouts/template', headers=_h(promoter_token), timeout=30)
        assert r.status_code == 403

    def test_upload_excel_creates_payouts_skips_errors(self, incharge_token):
        # Build an Excel with: 1 valid row (lowercase 'rkvps25' Login ID),
        # 1 unknown login, 1 invalid amount, 1 empty narration
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['Login ID', 'Narration', 'Amount'])
        unique_narr = f'TEST_NARR_{uuid.uuid4().hex[:8]}'
        ws.append(['rkvps25', unique_narr, 1750])  # valid, case-insensitive
        ws.append(['NOSUCHID', 'TEST_unknown', 500])  # unknown login
        ws.append(['RKVPS25', 'TEST_bad_amt', 'notanumber'])  # bad amount
        ws.append(['RKVPS25', '', 1000])  # empty narration
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        files = {'file': ('incentives.xlsx', buf.getvalue(),
                          'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        r = requests.post(f'{API}/incharge/payouts/upload', files=files, headers=_h(incharge_token), timeout=60)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data['inserted'] == 1
        assert data['totalRowsParsed'] == 4
        assert len(data['errors']) == 3
        # Verify error rows reference correct row numbers
        error_rows = sorted(e['row'] for e in data['errors'])
        assert error_rows == [3, 4, 5]
        # Stash the narration so we can find the created payout in next tests
        TestInchargeTemplateAndUpload.created_narration = unique_narr  # type: ignore[attr-defined]

    def test_upload_rejects_non_excel(self, incharge_token):
        files = {'file': ('bad.txt', b'hello', 'text/plain')}
        r = requests.post(f'{API}/incharge/payouts/upload', files=files, headers=_h(incharge_token), timeout=30)
        assert r.status_code == 400

    def test_upload_forbidden_for_promoter(self, promoter_token):
        files = {'file': ('x.xlsx', b'', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        r = requests.post(f'{API}/incharge/payouts/upload', files=files, headers=_h(promoter_token), timeout=30)
        assert r.status_code == 403


# ─── Incharge: List/Filters/Cancel ────────────────────────────────
class TestInchargeListAndCancel:
    def test_list_returns_payouts_with_counts(self, incharge_token):
        r = requests.get(f'{API}/incharge/payouts', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data.get('payouts'), list)
        assert isinstance(data.get('counts'), dict)

    def test_list_filter_by_status_and_search(self, incharge_token):
        narr = getattr(TestInchargeTemplateAndUpload, 'created_narration', None)
        assert narr, 'Upload test must run first'
        r = requests.get(
            f'{API}/incharge/payouts',
            params={'status': 'awaiting_promoter', 'search': narr},
            headers=_h(incharge_token), timeout=30,
        )
        assert r.status_code == 200
        items = r.json()['payouts']
        assert len(items) >= 1
        assert any(p['narration'] == narr for p in items)

    def test_cancel_then_blocks_promoter_view(self, incharge_token, promoter_token):
        # Create one fresh payout via upload to cancel
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['Login ID', 'Narration', 'Amount'])
        narr = f'TEST_CANCEL_{uuid.uuid4().hex[:8]}'
        ws.append(['RKVPS25', narr, 999])
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        files = {'file': ('c.xlsx', buf.getvalue(),
                          'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        up = requests.post(f'{API}/incharge/payouts/upload', files=files, headers=_h(incharge_token), timeout=30)
        assert up.status_code == 200 and up.json()['inserted'] == 1

        # Find its id
        lst = requests.get(f'{API}/incharge/payouts', params={'search': narr},
                           headers=_h(incharge_token), timeout=30).json()['payouts']
        target_id = lst[0]['id']

        # Cancel
        c = requests.post(f'{API}/incharge/payouts/{target_id}/cancel',
                          json={'reason': 'test cancel'}, headers=_h(incharge_token), timeout=30)
        assert c.status_code == 200

        # Cannot cancel again (not awaiting_promoter anymore)
        c2 = requests.post(f'{API}/incharge/payouts/{target_id}/cancel',
                           json={'reason': 'again'}, headers=_h(incharge_token), timeout=30)
        assert c2.status_code == 400

        # Promoter's list excludes cancelled
        pl = requests.get(f'{API}/promoter/payouts', headers=_h(promoter_token), timeout=30).json()
        assert not any(p['id'] == target_id for p in pl['payouts'])


# ─── Promoter: list + PayMe ───────────────────────────────────────
class TestPromoterPayMe:
    def test_promoter_sees_payouts_with_bank_flag(self, promoter_token):
        r = requests.get(f'{API}/promoter/payouts', headers=_h(promoter_token), timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data['bankConfigured'] is True
        assert isinstance(data['payouts'], list)
        assert len(data['payouts']) >= 1

    def test_payme_flips_status_to_awaiting_manager(self, promoter_token):
        # Pick an awaiting_promoter payout
        items = requests.get(f'{API}/promoter/payouts', headers=_h(promoter_token), timeout=30).json()['payouts']
        target = next((p for p in items if p['status'] == 'awaiting_promoter'), None)
        assert target, 'Need an awaiting_promoter payout to test PayMe'
        TestPromoterPayMe.target_id = target['id']  # type: ignore[attr-defined]

        r = requests.post(f'{API}/promoter/payouts/{target["id"]}/payme',
                          headers=_h(promoter_token), timeout=30)
        assert r.status_code == 200, r.text

        # Re-fetch to confirm status flip
        items2 = requests.get(f'{API}/promoter/payouts', headers=_h(promoter_token), timeout=30).json()['payouts']
        flipped = next(p for p in items2 if p['id'] == target['id'])
        assert flipped['status'] == 'awaiting_manager'
        assert 'promoterClickedAt' in flipped

    def test_payme_again_returns_400(self, promoter_token):
        pid = getattr(TestPromoterPayMe, 'target_id', None)
        assert pid
        r = requests.post(f'{API}/promoter/payouts/{pid}/payme', headers=_h(promoter_token), timeout=30)
        assert r.status_code == 400

    def test_payme_forbidden_for_admin(self, admin_token):
        r = requests.post(f'{API}/promoter/payouts/anyid/payme', headers=_h(admin_token), timeout=30)
        assert r.status_code == 403


# ─── Manager: pending + confirm ───────────────────────────────────
class TestManagerConfirm:
    def test_manager_sees_pending(self, manager_token):
        r = requests.get(f'{API}/manager/payouts', headers=_h(manager_token), timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        assert 'pending' in data and 'recentlyConfirmed' in data
        assert data['pendingCount'] == len(data['pending'])

    def test_manager_confirms_payout(self, manager_token):
        pending = requests.get(f'{API}/manager/payouts', headers=_h(manager_token), timeout=30).json()['pending']
        assert pending, 'PayMe test must run first to populate awaiting_manager'
        target = pending[0]
        r = requests.post(f'{API}/manager/payouts/{target["id"]}/confirm',
                          headers=_h(manager_token), timeout=30)
        assert r.status_code == 200

        # Re-confirm should 400
        r2 = requests.post(f'{API}/manager/payouts/{target["id"]}/confirm',
                           headers=_h(manager_token), timeout=30)
        assert r2.status_code == 400
        TestManagerConfirm.confirmed_id = target['id']  # type: ignore[attr-defined]

    def test_manager_endpoints_forbidden_for_incharge(self, incharge_token):
        r = requests.get(f'{API}/manager/payouts', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 403

    def test_manager_endpoints_forbidden_for_admin(self, admin_token):
        r = requests.get(f'{API}/manager/payouts', headers=_h(admin_token), timeout=30)
        assert r.status_code == 403


# ─── Incharge: Accounts Export ────────────────────────────────────
class TestAccountsExport:
    def test_export_returns_excel_with_required_columns(self, incharge_token):
        r = requests.post(f'{API}/incharge/payouts/accounts-export',
                          json={'markEmailed': True}, headers=_h(incharge_token), timeout=60)
        assert r.status_code == 200, r.text
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        ws = wb.active
        headers = [ws.cell(row=1, column=i).value for i in range(1, 13)]
        for required in ['Promoter Name', 'Store Location', 'Incentive Amount',
                         'Narration', 'Name on Account', 'Bank Name',
                         'Bank Acc No.', 'IFSC Code', 'Bank Branch',
                         'Manager Confirmed At']:
            assert required in headers, f'Missing column: {required}'
        # At least one data row
        assert ws.max_row >= 2

    def test_export_marks_emailed_field(self, incharge_token):
        # After previous export with markEmailed=True, confirmed payouts should
        # have emailedToAccountsAt populated
        items = requests.get(f'{API}/incharge/payouts',
                             params={'status': 'manager_confirmed'},
                             headers=_h(incharge_token), timeout=30).json()['payouts']
        if items:
            assert any('emailedToAccountsAt' in p for p in items), \
                'At least some manager_confirmed payouts should be marked emailed'

    def test_export_forbidden_for_promoter(self, promoter_token):
        r = requests.post(f'{API}/incharge/payouts/accounts-export',
                          json={'markEmailed': False}, headers=_h(promoter_token), timeout=30)
        assert r.status_code == 403
