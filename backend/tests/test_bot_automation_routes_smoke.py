"""Smoke tests for bot automation HTTP endpoints after instagram_bot
package refactor (iteration 54).

These hit the live API surface to confirm:
- All 8 listed bot routes return sane responses (200/400/401/403, not 500)
- Response shapes match what the bot package returns
- Admin auth dependency chain is intact
- The `from services import instagram_bot as bot` and
  `from services.instagram_bot import MessageSender` imports still resolve
  to the refactored package.
"""
from __future__ import annotations

import os
import pytest
import requests

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')
ADMIN_EMAIL = 'admin@retailflow.com'
ADMIN_PASSWORD = 'admin123'


@pytest.fixture(scope='module')
def admin_token():
    r = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD},
        timeout=20,
    )
    if r.status_code != 200:
        pytest.skip(f"Admin login failed: {r.status_code} {r.text[:200]}")
    data = r.json()
    assert 'token' in data
    return data['token']


@pytest.fixture(scope='module')
def admin_headers(admin_token):
    return {'Authorization': f'Bearer {admin_token}'}


@pytest.fixture(scope='module')
def anon_session():
    return requests.Session()


# ─── Auth dependency chain intact ────────────────────────────────────────

class TestAuthGuards:
    """Unauthenticated calls must return 401 (not 500)."""

    def test_status_requires_auth(self, anon_session):
        r = anon_session.get(f"{BASE_URL}/api/bot/automation/status", timeout=15)
        assert r.status_code in (401, 403), f"got {r.status_code}: {r.text[:200]}"

    def test_inbox_snapshot_requires_auth(self, anon_session):
        r = anon_session.get(f"{BASE_URL}/api/bot/automation/inbox-snapshot", timeout=15)
        assert r.status_code in (401, 403)

    def test_start_requires_auth(self, anon_session):
        r = anon_session.post(f"{BASE_URL}/api/bot/automation/start", timeout=15)
        assert r.status_code in (401, 403)

    def test_install_browser_requires_auth(self, anon_session):
        r = anon_session.post(f"{BASE_URL}/api/bot/automation/install-browser", timeout=15)
        assert r.status_code in (401, 403)

    def test_settings_requires_auth(self, anon_session):
        r = anon_session.get(f"{BASE_URL}/api/bot/automation/settings", timeout=15)
        assert r.status_code in (401, 403)


# ─── _lifecycle.py — get_status / start_bot / stop_bot ────────────────────

class TestLifecycleEndpoints:
    def test_status_returns_expected_shape(self, admin_headers):
        """GET /status — powered by _lifecycle.get_status"""
        r = requests.get(
            f"{BASE_URL}/api/bot/automation/status",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        # Required keys per review request
        for key in ('running', 'sessionExists', 'status', 'stopReason', 'lastHeartbeatAt'):
            assert key in data, f"missing key {key!r} in status: {data}"
        assert isinstance(data['running'], bool)
        assert isinstance(data['sessionExists'], bool)

    def test_start_returns_400_without_cookies(self, admin_headers):
        """POST /start — _lifecycle.start_bot. No IG cookies pre-imported,
        so 400 is the expected sane response (NOT 500)."""
        r = requests.post(
            f"{BASE_URL}/api/bot/automation/start",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code != 500, f"unexpected 500: {r.text[:300]}"
        # 400 if no cookies imported, 409 if bot already running, 200 if started
        assert r.status_code in (200, 400, 409), f"got {r.status_code}: {r.text[:300]}"

    def test_stop_responds_gracefully(self, admin_headers):
        """POST /stop — _lifecycle.stop_bot. Should respond gracefully
        even when bot is not running."""
        r = requests.post(
            f"{BASE_URL}/api/bot/automation/stop",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        # stop_bot should return something JSON-serialisable (dict)
        assert isinstance(data, dict)


# ─── _snapshot.py — get_inbox_snapshot ────────────────────────────────────

class TestSnapshotEndpoint:
    def test_inbox_snapshot_no_500(self, admin_headers):
        """GET /inbox-snapshot — _snapshot.get_inbox_snapshot. No IG
        session, so result should be an error JSON, but NOT 500."""
        r = requests.get(
            f"{BASE_URL}/api/bot/automation/inbox-snapshot",
            headers=admin_headers, timeout=30,
        )
        assert r.status_code != 500, f"unexpected 500: {r.text[:300]}"
        assert r.status_code in (200, 400, 503), f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        assert isinstance(data, dict)


# ─── _sender.py — MessageSender import resolves correctly ─────────────────

class TestSenderImportRoute:
    def test_install_browser_resolves(self, admin_headers):
        """POST /install-browser — verifies `from services.instagram_bot
        import MessageSender` still resolves to the refactored class."""
        r = requests.post(
            f"{BASE_URL}/api/bot/automation/install-browser",
            headers=admin_headers, timeout=120,
        )
        assert r.status_code != 500, f"unexpected 500: {r.text[:300]}"
        assert r.status_code == 200
        data = r.json()
        assert 'ok' in data, f"missing 'ok' key: {data}"
        assert 'output' in data
        assert isinstance(data['ok'], bool)
        assert isinstance(data['output'], str)


# ─── install-log (db only) ───────────────────────────────────────────────

class TestInstallLog:
    def test_install_log_returns_list(self, admin_headers):
        r = requests.get(
            f"{BASE_URL}/api/bot/automation/install-log",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) <= 10


# ─── _helpers.py — get_settings ─────────────────────────────────────────

class TestSettings:
    def test_get_settings_returns_shape(self, admin_headers):
        """GET /settings — _helpers.get_settings()"""
        r = requests.get(
            f"{BASE_URL}/api/bot/automation/settings",
            headers=admin_headers, timeout=15,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text[:300]}"
        data = r.json()
        assert isinstance(data, dict)
        # DEFAULT_SETTINGS keys
        for key in ('startHour', 'endHour', 'maxRepliesPerHour', 'pollMin', 'pollMax'):
            assert key in data, f"missing key {key!r} in settings: {data}"
        assert isinstance(data['startHour'], int)
