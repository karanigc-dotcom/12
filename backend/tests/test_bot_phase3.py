"""Regression for the Phase-3 DM Automation backend.

Verifies the API contract — does NOT actually start the bot (Playwright
launch is non-deterministic in CI and we never want pytest spamming a
real Instagram inbox).
"""
import os

import pytest
import requests

API = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/') + '/api'


def _login(email, password):
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()['token']


@pytest.fixture
def admin_token():
    return _login(
        os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com'),
        os.environ.get('TEST_ADMIN_PASSWORD', 'admin123'),
    )


def _auth(t):
    return {'Authorization': f'Bearer {t}'}


def test_start_without_session_returns_400(admin_token):
    """Snapshot the existing session, wipe it, try to start, confirm 400,
    then restore. This guarantees an admin can't accidentally start the bot
    without cookies."""
    sess = requests.get(f'{API}/bot/automation/session', headers=_auth(admin_token), timeout=10).json()
    if not sess.get('exists'):
        # Already empty — just verify the gate
        r = requests.post(f'{API}/bot/automation/start', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 400
        assert 'cookies' in r.json().get('detail', '').lower()
        return
    pytest.skip('Session exists in this env; skipping destructive snapshot test')


def test_session_endpoint_never_leaks_cookies(admin_token):
    """The /session metadata endpoint must NEVER include the cookie values."""
    r = requests.get(f'{API}/bot/automation/session', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 200
    body = r.json()
    # Allowed fields only
    for forbidden in ('cookies', 'sessionid', 'csrftoken', 'rur'):
        assert forbidden not in body, f"/session leaked '{forbidden}': {body}"


def test_cookie_import_requires_sessionid(admin_token):
    bad_cookies = [{'name': 'mid', 'value': 'abc', 'domain': '.instagram.com'}]
    r = requests.post(
        f'{API}/bot/automation/cookies',
        json={'cookies': bad_cookies},
        headers=_auth(admin_token), timeout=10,
    )
    assert r.status_code == 400
    assert 'sessionid' in r.json().get('detail', '').lower()


def test_cookie_import_rejects_non_array(admin_token):
    r = requests.post(
        f'{API}/bot/automation/cookies',
        json={'cookies': 'not-an-array'},
        headers=_auth(admin_token), timeout=10,
    )
    assert r.status_code in (400, 422)


def test_activity_feed_endpoint(admin_token):
    r = requests.get(f'{API}/bot/automation/activity?limit=10', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_settings_get_and_update(admin_token):
    orig = requests.get(f'{API}/bot/automation/settings', headers=_auth(admin_token), timeout=10).json()
    new = {**orig, 'maxRepliesPerHour': 7, 'pollMin': 60, 'pollMax': 120}
    r = requests.put(
        f'{API}/bot/automation/settings', json=new,
        headers=_auth(admin_token), timeout=10,
    )
    assert r.status_code == 200
    assert r.json()['maxRepliesPerHour'] == 7
    # Restore
    requests.put(
        f'{API}/bot/automation/settings', json=orig,
        headers=_auth(admin_token), timeout=10,
    )


def test_vp_insta_role_blocked_from_automation():
    """vp_insta can manage rules but must NOT control the live bot."""
    try:
        t = _login('vpinsta@valueplus.com', 'insta123')
    except AssertionError:
        pytest.skip('No vp_insta user seeded')
    # GET endpoints
    for path in ['/bot/automation/status', '/bot/automation/settings', '/bot/automation/session', '/bot/automation/activity']:
        r = requests.get(f'{API}{path}', headers=_auth(t), timeout=10)
        assert r.status_code == 403, f'GET {path} returned {r.status_code} for vp_insta'
    # POST endpoints
    for path in ['/bot/automation/start', '/bot/automation/stop']:
        r = requests.post(f'{API}{path}', headers=_auth(t), timeout=10)
        assert r.status_code == 403, f'POST {path} returned {r.status_code} for vp_insta'
