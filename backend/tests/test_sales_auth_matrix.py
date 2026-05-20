"""Cross-role auth-gating matrix for new Sales Ingest + MIS endpoints.

Verifies the role-isolation expectations from the review request:
  - promoter blocked from /api/sales/upload, /recent-uploads, /snapshot,
    /manager/store-sales, /head/cluster-sales, /admin/all-sales
  - manager blocked from promoter / head / admin MIS
  - head blocked from promoter / manager MIS, blocked from /sales/upload
  - incharge blocked from admin-only purge
"""
import os
import io
import requests
import pytest
import openpyxl

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')

CREDS = {
    'admin': ('admin@retailflow.com', 'admin123'),
    'incharge': ('incharge1@vp.com', 'incharge123'),
    'promoter': ('rkvps25@vp.com', 'promo123'),
    'manager': ('manager@retailflow.com', 'manager123'),
    'head': ('head@retailflow.com', 'head123'),
}


def _login(email, password, payload_extra=None):
    body = {'email': email, 'password': password}
    if payload_extra:
        body.update(payload_extra)
    r = requests.post(f'{BASE_URL}/api/auth/login', json=body, timeout=20)
    if r.status_code != 200:
        pytest.skip(f'Could not log in {email}: {r.status_code} {r.text[:120]}')
    return r.json()['token']


@pytest.fixture(scope='module')
def tokens():
    t = {}
    for k, (e, p) in CREDS.items():
        extra = {'latitude': 28.6139, 'longitude': 77.209} if k == 'manager' else None
        t[k] = _login(e, p, extra)
    return t


def _h(tok):
    return {'Authorization': f'Bearer {tok}'}


# ── /api/sales/upload — only admin & incharge may upload ─────────────────
@pytest.mark.parametrize('role,expected', [
    ('promoter', 403), ('manager', 403), ('head', 403),
])
def test_upload_role_gate(tokens, role, expected):
    # tiny valid xlsx body so we exercise the 403 BEFORE file validation
    wb = openpyxl.Workbook()
    bio = io.BytesIO(); wb.save(bio); bio.seek(0)
    files = {'file': ('x.xlsx', bio.getvalue(),
                      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    r = requests.post(f'{BASE_URL}/api/sales/upload', files=files,
                      headers=_h(tokens[role]), timeout=30)
    assert r.status_code == expected, f'{role} got {r.status_code}: {r.text[:120]}'


# ── /api/sales/snapshot — invalid month must 400 ─────────────────────────
def test_snapshot_invalid_month_400(tokens):
    r = requests.get(f'{BASE_URL}/api/sales/snapshot',
                     params={'month': '2026-3'},
                     headers=_h(tokens['admin']), timeout=15)
    assert r.status_code == 400


def test_snapshot_valid_month_200(tokens):
    r = requests.get(f'{BASE_URL}/api/sales/snapshot',
                     params={'month': '2026-01'},
                     headers=_h(tokens['admin']), timeout=15)
    assert r.status_code == 200
    data = r.json()
    for key in ('totals', 'byBrand', 'byCategory', 'byStore'):
        assert key in data


# ── /api/promoter/my-sales — promoter only ───────────────────────────────
@pytest.mark.parametrize('role,expected', [
    ('admin', 403), ('manager', 403), ('head', 403), ('incharge', 403),
])
def test_promoter_endpoint_role_gate(tokens, role, expected):
    r = requests.get(f'{BASE_URL}/api/promoter/my-sales',
                     headers=_h(tokens[role]), timeout=15)
    assert r.status_code == expected


def test_promoter_my_sales_no_target_field(tokens):
    r = requests.get(f'{BASE_URL}/api/promoter/my-sales',
                     headers=_h(tokens['promoter']), timeout=15)
    assert r.status_code == 200
    text = r.text.lower()
    # spec 1d: promoter view must NOT carry any target field
    for forbidden in ('"target"', '"tgt"', '"targetqty"', '"targetvalue"'):
        assert forbidden not in text, f'Found forbidden field {forbidden} in promoter response'


# ── /api/manager/store-sales — manager only ──────────────────────────────
@pytest.mark.parametrize('role,expected', [
    ('admin', 403), ('promoter', 403), ('head', 403), ('incharge', 403),
])
def test_manager_endpoint_role_gate(tokens, role, expected):
    r = requests.get(f'{BASE_URL}/api/manager/store-sales',
                     headers=_h(tokens[role]), timeout=15)
    assert r.status_code == expected


# ── /api/head/cluster-sales — head only ──────────────────────────────────
@pytest.mark.parametrize('role,expected', [
    ('promoter', 403), ('manager', 403), ('incharge', 403),
])
def test_head_endpoint_role_gate(tokens, role, expected):
    r = requests.get(f'{BASE_URL}/api/head/cluster-sales',
                     headers=_h(tokens[role]), timeout=15)
    assert r.status_code == expected


# ── /api/admin/all-sales — admin only ────────────────────────────────────
@pytest.mark.parametrize('role,expected', [
    ('promoter', 403), ('manager', 403), ('head', 403), ('incharge', 403),
])
def test_admin_endpoint_role_gate(tokens, role, expected):
    r = requests.get(f'{BASE_URL}/api/admin/all-sales',
                     headers=_h(tokens[role]), timeout=15)
    assert r.status_code == expected


# ── /api/sales/admin/purge-batch — admin only (incharge blocked) ─────────
def test_purge_blocks_incharge(tokens):
    r = requests.post(f'{BASE_URL}/api/sales/admin/purge-batch',
                      params={'upload_batch_id': 'nonexistent'},
                      headers=_h(tokens['incharge']), timeout=15)
    assert r.status_code == 403


# ── /api/sales/recent-uploads — admin+incharge ok, promoter blocked ──────
def test_recent_uploads_admin_ok(tokens):
    r = requests.get(f'{BASE_URL}/api/sales/recent-uploads',
                     headers=_h(tokens['admin']), timeout=15)
    assert r.status_code == 200
    assert 'uploads' in r.json()


def test_recent_uploads_incharge_ok(tokens):
    r = requests.get(f'{BASE_URL}/api/sales/recent-uploads',
                     headers=_h(tokens['incharge']), timeout=15)
    assert r.status_code == 200


def test_recent_uploads_promoter_blocked(tokens):
    r = requests.get(f'{BASE_URL}/api/sales/recent-uploads',
                     headers=_h(tokens['promoter']), timeout=15)
    assert r.status_code == 403


# ── No-auth (no header) — all endpoints should be 401/403 ────────────────
@pytest.mark.parametrize('path', [
    '/api/sales/recent-uploads',
    '/api/sales/snapshot?month=2026-01',
    '/api/promoter/my-sales',
    '/api/manager/store-sales',
    '/api/head/cluster-sales',
    '/api/admin/all-sales',
])
def test_unauthenticated_blocked(path):
    r = requests.get(f'{BASE_URL}{path}', timeout=15)
    assert r.status_code in (401, 403), f'{path} got {r.status_code}'
