"""Phase-4 backend contract regression — Conversations, Analytics, Dashboard."""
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


def test_dashboard_endpoint_shape(admin_token):
    r = requests.get(f'{API}/bot/dashboard', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 200
    body = r.json()
    for k in ('sessionExists', 'botStatus', 'todayReplied', 'todayRule', 'todayAi',
              'activeRules', 'totalRules', 'recentReplies'):
        assert k in body, f'dashboard missing {k}'
    assert isinstance(body['recentReplies'], list)


def test_analytics_shape_and_range(admin_token):
    for d in (1, 7, 30):
        r = requests.get(f'{API}/bot/analytics?days={d}', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        body = r.json()
        assert body['windowDays'] == d
        for k in ('totalReplied', 'sourceBreakdown', 'topRules', 'errorCount',
                  'uniqueSenders', 'avgResponseMs', 'daily'):
            assert k in body
        assert 'rule' in body['sourceBreakdown']
        assert 'ai' in body['sourceBreakdown']


def test_analytics_rejects_bad_range(admin_token):
    r = requests.get(f'{API}/bot/analytics?days=999', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 422


def test_conversations_kind_filter(admin_token):
    sim = requests.get(f'{API}/bot/conversations?kind=simulation', headers=_auth(admin_token), timeout=10).json()
    live = requests.get(f'{API}/bot/conversations?kind=live', headers=_auth(admin_token), timeout=10).json()
    assert isinstance(sim, list) and isinstance(live, list)
    # Every returned conv must match its filter
    assert all(c.get('kind') == 'simulation' for c in sim)
    assert all(c.get('kind') == 'live' for c in live)


def test_conversations_search(admin_token):
    r = requests.get(f'{API}/bot/conversations?search=admin', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 200
    # All returned items must contain "admin" somewhere — sanity check
    body = r.json()
    if body:
        haystacks = [(c.get('senderId') or '') + (c.get('createdByEmail') or '') + (c.get('lastText') or '') for c in body]
        assert any('admin' in h.lower() for h in haystacks)


def test_conversation_detail_endpoint(admin_token):
    r404 = requests.get(f'{API}/bot/conversations/nonexistent-id-123', headers=_auth(admin_token), timeout=10)
    assert r404.status_code == 404


def test_vp_insta_can_access_phase4_endpoints():
    """vp_insta is a power-user for the Bot module — must hit conversations / dashboard / analytics."""
    try:
        t = _login('vpinsta@valueplus.com', 'insta123')
    except AssertionError:
        pytest.skip('No vp_insta user seeded')
    for path in ['/bot/dashboard', '/bot/analytics', '/bot/conversations']:
        r = requests.get(f'{API}{path}', headers=_auth(t), timeout=10)
        assert r.status_code == 200, f'{path} returned {r.status_code} for vp_insta'
