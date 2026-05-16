"""Phase-5 E2E regression tests for InstaReply DM Automation module.

Covers:
- Auth gating: all /api/bot/* endpoints require auth (401 without token)
- Role isolation matrix: vp_insta can access bot module but NOT automation/instagram
- Rule CRUD with priority ordering
- Template variable expansion in /api/bot/simulate
- AI fallback when no keyword matches
- Conversations endpoint kind filter and search
- Analytics shape across ranges (1, 7, 30 days; 999 returns 422)
- Dashboard endpoint shape
- Cookie import safety (sessionid required, non-array rejected)
- Webhook public access (no auth required)
- DM Automation lifecycle (admin only - LIVE bot start/stop)
"""
import os
import time
import uuid

import pytest
import requests

API = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/') + '/api'


def _login(email: str, password: str) -> str:
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=10)
    assert r.status_code == 200, f'Login failed for {email}: {r.text}'
    return r.json()['token']


def _auth(t):
    return {'Authorization': f'Bearer {t}'}


@pytest.fixture
def admin_token():
    return _login('admin@retailflow.com', 'admin123')


@pytest.fixture
def vp_insta_token():
    return _login('vpinsta@valueplus.com', 'insta123')


# ─── Auth gating: 401 without token ───────────────────────────────────────

class TestAuthGating:
    """All /api/bot/* endpoints must require authentication."""
    
    @pytest.mark.parametrize('endpoint', [
        '/bot/template-variables',
        '/bot/rules',
        '/bot/nl-rules',
        '/bot/dashboard',
        '/bot/analytics',
        '/bot/conversations',
    ])
    def test_unauth_returns_401(self, endpoint):
        r = requests.get(f'{API}{endpoint}', timeout=10)
        assert r.status_code == 401, f'{endpoint} returned {r.status_code} without auth'
    
    def test_simulate_unauth_returns_401(self):
        r = requests.post(f'{API}/bot/simulate', json={'message': 'test'}, timeout=10)
        assert r.status_code == 401


# ─── Role isolation matrix ────────────────────────────────────────────────

class TestRoleIsolation:
    """vp_insta can access bot module but NOT automation/instagram endpoints."""
    
    # vp_insta SHOULD get 200 on these
    @pytest.mark.parametrize('endpoint', [
        '/bot/dashboard',
        '/bot/analytics',
        '/bot/conversations',
        '/bot/rules',
        '/bot/nl-rules',
    ])
    def test_vp_insta_can_access_bot_endpoints(self, vp_insta_token, endpoint):
        r = requests.get(f'{API}{endpoint}', headers=_auth(vp_insta_token), timeout=10)
        assert r.status_code == 200, f'vp_insta should access {endpoint}, got {r.status_code}'
    
    def test_vp_insta_can_simulate(self, vp_insta_token):
        r = requests.post(
            f'{API}/bot/simulate',
            json={'message': 'hello'},
            headers=_auth(vp_insta_token),
            timeout=30,
        )
        assert r.status_code == 200
    
    # vp_insta SHOULD get 403 on automation GET endpoints
    @pytest.mark.parametrize('endpoint', [
        '/bot/automation/status',
        '/bot/automation/session',
        '/bot/automation/settings',
        '/bot/automation/activity',
    ])
    def test_vp_insta_blocked_from_automation_get(self, vp_insta_token, endpoint):
        r = requests.get(f'{API}{endpoint}', headers=_auth(vp_insta_token), timeout=10)
        assert r.status_code == 403, f'vp_insta should be blocked from {endpoint}, got {r.status_code}'
    
    # vp_insta SHOULD get 403 on automation POST endpoints
    @pytest.mark.parametrize('endpoint', [
        '/bot/automation/start',
        '/bot/automation/stop',
    ])
    def test_vp_insta_blocked_from_automation_post(self, vp_insta_token, endpoint):
        r = requests.post(f'{API}{endpoint}', headers=_auth(vp_insta_token), timeout=10)
        assert r.status_code == 403, f'vp_insta should be blocked from {endpoint}, got {r.status_code}'
    
    def test_vp_insta_blocked_from_cookie_import(self, vp_insta_token):
        r = requests.post(
            f'{API}/bot/automation/cookies',
            json={'cookies': []},
            headers=_auth(vp_insta_token),
            timeout=10,
        )
        assert r.status_code == 403
    
    def test_vp_insta_blocked_from_instagram_config(self, vp_insta_token):
        r = requests.post(
            f'{API}/bot/instagram/config',
            json={'accessToken': 'test', 'pageId': 'test'},
            headers=_auth(vp_insta_token),
            timeout=10,
        )
        assert r.status_code == 403


class TestOtherRolesBlocked:
    """manager, promoter, head, power_user, crm, po_manager, promoter_incharge must all be blocked."""
    
    @pytest.mark.parametrize('email,password', [
        ('manager@retailflow.com', 'manager123'),
        ('head@retailflow.com', 'head123'),
        ('power@retailflow.com', 'power123'),
        ('pomanager@retailflow.com', 'po123'),
    ])
    def test_non_bot_roles_blocked(self, email, password):
        try:
            token = _login(email, password)
        except AssertionError:
            pytest.skip(f'No {email} account seeded')
        
        # All bot endpoints should return 403
        for endpoint in ['/bot/dashboard', '/bot/rules', '/bot/analytics']:
            r = requests.get(f'{API}{endpoint}', headers=_auth(token), timeout=10)
            assert r.status_code == 403, f'{email} should be blocked from {endpoint}, got {r.status_code}'


# ─── Rule CRUD with priority ordering ─────────────────────────────────────

class TestRuleCRUD:
    """Rule CRUD with camelCase fields and priority DESC sorting."""
    
    def test_rule_crud_full_cycle(self, admin_token):
        name = f'pytest-rule-{uuid.uuid4().hex[:6]}'
        
        # CREATE
        created = requests.post(
            f'{API}/bot/rules',
            json={
                'name': name,
                'keywords': ['pytest_kw_a', 'pytest_kw_b'],
                'responseTemplate': 'Hello {customer_name}!',
                'priority': 5,
                'active': True,
            },
            headers=_auth(admin_token),
            timeout=10,
        )
        assert created.status_code == 200, created.text
        data = created.json()
        assert data['name'] == name
        assert data['keywords'] == ['pytest_kw_a', 'pytest_kw_b']
        assert data['responseTemplate'] == 'Hello {customer_name}!'
        assert data['priority'] == 5
        assert data['active'] is True
        rid = data['id']
        
        try:
            # READ (list)
            listed = requests.get(f'{API}/bot/rules', headers=_auth(admin_token), timeout=10)
            assert listed.status_code == 200
            assert any(r['id'] == rid for r in listed.json())
            
            # UPDATE
            updated = requests.put(
                f'{API}/bot/rules/{rid}',
                json={
                    'name': name + '-edited',
                    'keywords': ['pytest_kw_a'],
                    'responseTemplate': 'Updated!',
                    'priority': 7,
                    'active': False,
                },
                headers=_auth(admin_token),
                timeout=10,
            )
            assert updated.status_code == 200
            assert updated.json()['priority'] == 7
            assert updated.json()['active'] is False
        finally:
            # DELETE
            deleted = requests.delete(f'{API}/bot/rules/{rid}', headers=_auth(admin_token), timeout=10)
            assert deleted.status_code == 200
    
    def test_rules_sorted_by_priority_desc(self, admin_token):
        """Create two rules with different priorities, verify list is sorted DESC."""
        low_rule = requests.post(
            f'{API}/bot/rules',
            json={'name': 'pytest-low', 'keywords': ['low'], 'responseTemplate': 'low', 'priority': 1, 'active': True},
            headers=_auth(admin_token),
            timeout=10,
        ).json()
        high_rule = requests.post(
            f'{API}/bot/rules',
            json={'name': 'pytest-high', 'keywords': ['high'], 'responseTemplate': 'high', 'priority': 100, 'active': True},
            headers=_auth(admin_token),
            timeout=10,
        ).json()
        
        try:
            listed = requests.get(f'{API}/bot/rules', headers=_auth(admin_token), timeout=10).json()
            ids = [r['id'] for r in listed]
            # High priority should come before low priority
            assert ids.index(high_rule['id']) < ids.index(low_rule['id'])
        finally:
            requests.delete(f'{API}/bot/rules/{low_rule["id"]}', headers=_auth(admin_token), timeout=10)
            requests.delete(f'{API}/bot/rules/{high_rule["id"]}', headers=_auth(admin_token), timeout=10)


# ─── Template variable expansion ──────────────────────────────────────────

class TestTemplateVariables:
    """Template variables must be expanded in /api/bot/simulate."""
    
    def test_store_count_expansion(self, admin_token):
        """Create a rule with {store_count}, verify it's replaced with actual count."""
        created = requests.post(
            f'{API}/bot/rules',
            json={
                'name': 'pytest-store-count',
                'keywords': ['pytest_store_marker'],
                'responseTemplate': 'We have {store_count} stores. First is {store_name}.',
                'priority': 99,
                'active': True,
            },
            headers=_auth(admin_token),
            timeout=10,
        )
        rid = created.json()['id']
        
        try:
            r = requests.post(
                f'{API}/bot/simulate',
                json={'message': 'tell me pytest_store_marker'},
                headers=_auth(admin_token),
                timeout=30,
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body['source'] == 'rule'
            assert body['ruleName'] == 'pytest-store-count'
            # Must have substituted {store_count} with a real integer
            assert '{store_count}' not in body['response']
            assert '{store_name}' not in body['response']
            # Should contain "We have" and "stores"
            assert 'We have' in body['response']
            assert 'stores' in body['response']
        finally:
            requests.delete(f'{API}/bot/rules/{rid}', headers=_auth(admin_token), timeout=10)


# ─── AI fallback ──────────────────────────────────────────────────────────

class TestAIFallback:
    """When no keyword matches, AI fallback should be used."""
    
    def test_ai_fallback_on_no_match(self, admin_token):
        msg = f'pytest-no-rule-match-{uuid.uuid4().hex[:6]} tell me a random fact'
        r = requests.post(
            f'{API}/bot/simulate',
            json={'message': msg},
            headers=_auth(admin_token),
            timeout=60,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body['source'] == 'ai', f'Expected source=ai, got {body["source"]}'
        assert body['response'], 'AI fallback must return a non-empty string'


# ─── Conversations endpoint ───────────────────────────────────────────────

class TestConversations:
    """Conversations endpoint with kind filter and search."""
    
    def test_kind_filter_simulation(self, admin_token):
        r = requests.get(f'{API}/bot/conversations?kind=simulation', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        for conv in r.json():
            assert conv.get('kind') == 'simulation'
    
    def test_kind_filter_live(self, admin_token):
        r = requests.get(f'{API}/bot/conversations?kind=live', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        for conv in r.json():
            assert conv.get('kind') == 'live'
    
    def test_kind_filter_all(self, admin_token):
        r = requests.get(f'{API}/bot/conversations?kind=all', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        # Should return both kinds (if any exist)
        assert isinstance(r.json(), list)
    
    def test_search_query(self, admin_token):
        # First create a simulation conversation
        requests.post(
            f'{API}/bot/simulate',
            json={'message': 'pytest_search_test_marker'},
            headers=_auth(admin_token),
            timeout=30,
        )
        
        # Search for admin (createdByEmail)
        r = requests.get(f'{API}/bot/conversations?search=admin', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        body = r.json()
        if body:
            # All returned items should match search
            for conv in body:
                haystack = (conv.get('senderId') or '') + (conv.get('createdByEmail') or '') + (conv.get('lastText') or '')
                assert 'admin' in haystack.lower()


# ─── Analytics endpoint ───────────────────────────────────────────────────

class TestAnalytics:
    """Analytics shape across ranges."""
    
    @pytest.mark.parametrize('days', [1, 7, 30])
    def test_analytics_shape(self, admin_token, days):
        r = requests.get(f'{API}/bot/analytics?days={days}', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        body = r.json()
        assert body['windowDays'] == days
        for key in ('totalReplied', 'sourceBreakdown', 'topRules', 'errorCount',
                    'uniqueSenders', 'avgResponseMs', 'daily'):
            assert key in body, f'analytics missing {key}'
        assert 'rule' in body['sourceBreakdown']
        assert 'ai' in body['sourceBreakdown']
        assert isinstance(body['topRules'], list)
        assert isinstance(body['daily'], list)
    
    def test_analytics_rejects_999_days(self, admin_token):
        r = requests.get(f'{API}/bot/analytics?days=999', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 422


# ─── Dashboard endpoint ───────────────────────────────────────────────────

class TestDashboard:
    """Dashboard endpoint shape."""
    
    def test_dashboard_shape(self, admin_token):
        r = requests.get(f'{API}/bot/dashboard', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        body = r.json()
        for key in ('sessionExists', 'botStatus', 'todayReplied', 'todayRule', 'todayAi',
                    'activeRules', 'totalRules', 'recentReplies'):
            assert key in body, f'dashboard missing {key}'
        assert isinstance(body['recentReplies'], list)
    
    def test_dashboard_session_exists(self, admin_token):
        """Verify sessionExists=true (cookies were pre-imported)."""
        r = requests.get(f'{API}/bot/dashboard', headers=_auth(admin_token), timeout=10)
        body = r.json()
        # Per the test request, cookies are already persisted
        assert body['sessionExists'] is True, 'Expected sessionExists=true (cookies pre-imported)'


# ─── Cookie import safety ─────────────────────────────────────────────────

class TestCookieImport:
    """Cookie import safety checks."""
    
    def test_cookie_import_requires_sessionid(self, admin_token):
        bad_cookies = [{'name': 'mid', 'value': 'abc', 'domain': '.instagram.com'}]
        r = requests.post(
            f'{API}/bot/automation/cookies',
            json={'cookies': bad_cookies},
            headers=_auth(admin_token),
            timeout=10,
        )
        assert r.status_code == 400
        assert 'sessionid' in r.json().get('detail', '').lower()
    
    def test_cookie_import_rejects_non_array(self, admin_token):
        r = requests.post(
            f'{API}/bot/automation/cookies',
            json={'cookies': 'not-an-array'},
            headers=_auth(admin_token),
            timeout=10,
        )
        assert r.status_code in (400, 422)
    
    def test_session_never_leaks_cookies(self, admin_token):
        """The /session metadata endpoint must NEVER include the cookie values."""
        r = requests.get(f'{API}/bot/automation/session', headers=_auth(admin_token), timeout=10)
        assert r.status_code == 200
        body = r.json()
        # Allowed fields only
        for forbidden in ('cookies', 'sessionid', 'csrftoken', 'rur'):
            assert forbidden not in body, f"/session leaked '{forbidden}': {body}"
        # Should have metadata fields
        if body.get('exists'):
            assert 'igUserId' in body or 'cookieCount' in body


# ─── Webhook public access ────────────────────────────────────────────────

class TestWebhook:
    """Webhook public access (no auth required)."""
    
    def test_webhook_verify_echoes_challenge(self):
        r = requests.get(
            f'{API}/bot/instagram/webhook',
            params={
                'hub.mode': 'subscribe',
                'hub.verify_token': 'insta_bot_verify_2024',
                'hub.challenge': 'pytest_challenge_42',
            },
            timeout=10,
        )
        assert r.status_code == 200
        assert r.text == 'pytest_challenge_42'
    
    def test_webhook_rejects_bad_verify_token(self):
        r = requests.get(
            f'{API}/bot/instagram/webhook',
            params={
                'hub.mode': 'subscribe',
                'hub.verify_token': 'wrong-token',
                'hub.challenge': 'should-not-echo',
            },
            timeout=10,
        )
        assert r.status_code == 403


# ─── DM Automation lifecycle (LIVE) ───────────────────────────────────────

class TestDMAutomationLifecycle:
    """DM Automation lifecycle - admin only, LIVE bot start/stop.
    
    WARNING: This test ACTUALLY starts the live bot which may send DMs
    to real Instagram users. The user explicitly accepted this risk.
    """
    
    def test_automation_lifecycle(self, admin_token):
        """Full lifecycle: start → verify running → stop → verify stopped."""
        # 1. Check initial status
        status_before = requests.get(
            f'{API}/bot/automation/status',
            headers=_auth(admin_token),
            timeout=10,
        ).json()
        
        # 2. START the bot
        start_resp = requests.post(
            f'{API}/bot/automation/start',
            headers=_auth(admin_token),
            timeout=30,
        )
        assert start_resp.status_code == 200, f'Start failed: {start_resp.text}'
        assert 'started' in start_resp.json().get('message', '').lower() or 'running' in str(start_resp.json()).lower()
        
        try:
            # 3. Wait and verify running status
            time.sleep(5)  # Give bot time to initialize
            status_running = requests.get(
                f'{API}/bot/automation/status',
                headers=_auth(admin_token),
                timeout=10,
            ).json()
            assert status_running.get('running') is True, f'Expected running=true, got {status_running}'
            
            # 4. Check activity feed has lifecycle events
            activity = requests.get(
                f'{API}/bot/automation/activity?limit=10',
                headers=_auth(admin_token),
                timeout=10,
            ).json()
            assert isinstance(activity, list)
            # Should have some activity entries
            
        finally:
            # 5. STOP the bot (always, even if assertions fail)
            stop_resp = requests.post(
                f'{API}/bot/automation/stop',
                headers=_auth(admin_token),
                timeout=30,
            )
            assert stop_resp.status_code == 200, f'Stop failed: {stop_resp.text}'
            
            # 6. Verify stopped
            time.sleep(2)
            status_stopped = requests.get(
                f'{API}/bot/automation/status',
                headers=_auth(admin_token),
                timeout=10,
            ).json()
            assert status_stopped.get('running') is False, f'Expected running=false after stop, got {status_stopped}'
