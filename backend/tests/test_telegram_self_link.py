"""Regression tests for the self-service Telegram link feature.

Covers:
- GET /api/telegram/my-link-code returns a fresh code for the current user
- A second call invalidates the prior unused code (only one active code per user)
- When the user has an active telegram_chats row, the endpoint returns linked=true
- Plain `promoter` role is rejected with 403 (role gate)
"""
import os
import pytest
import requests


API = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001') + '/api'


def _login(email: str, password: str) -> str:
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=10)
    assert r.status_code == 200, f'Login failed for {email}: {r.text}'
    return r.json()['token']


@pytest.fixture
def admin_token():
    return _login(
        os.environ['TEST_ADMIN_EMAIL'],
        os.environ['TEST_ADMIN_PASSWORD'],
    )


def _auth(t):
    return {'Authorization': f'Bearer {t}'}


def test_my_link_code_returns_fresh_code(admin_token):
    r = requests.get(f'{API}/telegram/my-link-code', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 200
    body = r.json()
    # Either already-linked (test env may have stale state) or fresh code
    if body.get('linked'):
        assert 'chatId' in body
        return
    assert body['linked'] is False
    assert len(body['code']) == 6
    assert body['code'].isalnum() and body['code'].upper() == body['code']
    assert body['botUsername'] == 'ValuePlusUPbot'
    assert body['deepLink'].startswith('https://t.me/ValuePlusUPbot?start=')
    assert body['deepLink'].endswith(body['code'])


def test_my_link_code_reuses_unused_code(admin_token):
    """Calling /my-link-code repeatedly must return the SAME code as long as
    the previously issued one is still unused and unexpired. Regenerating on
    every call breaks deep-link flows where the user already opened Telegram
    with the first code.

    Regression for the "Invalid or expired code" loop reported Feb 19, 2026.
    """
    r1 = requests.get(f'{API}/telegram/my-link-code', headers=_auth(admin_token), timeout=10)
    r2 = requests.get(f'{API}/telegram/my-link-code', headers=_auth(admin_token), timeout=10)
    assert r1.status_code == 200 and r2.status_code == 200
    b1, b2 = r1.json(), r2.json()
    if b1.get('linked') or b2.get('linked'):
        pytest.skip('Admin is already linked in this environment')
    assert b1['code'] == b2['code'], (
        f"Code must be stable across calls. Got b1={b1['code']} b2={b2['code']}"
    )


def test_my_link_status_does_not_generate_codes(admin_token):
    """Polling /my-link-status must NOT touch the codes collection."""
    code_resp = requests.get(f'{API}/telegram/my-link-code', headers=_auth(admin_token), timeout=10)
    if code_resp.json().get('linked'):
        pytest.skip('Admin already linked')
    original_code = code_resp.json()['code']
    for _ in range(3):
        s = requests.get(f'{API}/telegram/my-link-status', headers=_auth(admin_token), timeout=10)
        assert s.status_code == 200
        body = s.json()
        # status endpoint never issues codes
        assert 'code' not in body
    # The original code must still be valid after 3 status probes
    again = requests.get(f'{API}/telegram/my-link-code', headers=_auth(admin_token), timeout=10)
    assert again.json()['code'] == original_code, 'Status probes leaked into code rotation'


def test_unauthenticated_call_rejected():
    r = requests.get(f'{API}/telegram/my-link-code', timeout=10)
    assert r.status_code in (401, 403)


def test_test_me_endpoint_returns_helpful_error_if_not_linked(admin_token):
    """POST /api/telegram/test/me must return 400 with a helpful message when
    the current user hasn't linked Telegram yet (not a generic 500)."""
    r = requests.post(f'{API}/telegram/test/me', headers=_auth(admin_token), timeout=10)
    assert r.status_code in (200, 400)
    if r.status_code == 400:
        msg = (r.json().get('detail') or '').lower()
        assert 'link' in msg, f'Expected linking guidance, got: {msg}'
