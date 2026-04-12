"""Voice Note Upload API Tests — Tests for POST /api/leads/voice-note-upload/{lead_id}

Tests validation paths:
- 400: Empty body / no audio data
- 404: Non-existent lead
- 403: Unauthorized roles (admin, head, crm)
- 200/accepts: Manager and promoter roles
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_config.py
MANAGER_EMAIL = os.environ.get('TEST_MANAGER_EMAIL', 'manager@retailflow.com')
MANAGER_PASSWORD = os.environ.get('TEST_MANAGER_PASSWORD', 'manager123')
ADMIN_EMAIL = os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com')
ADMIN_PASSWORD = os.environ.get('TEST_ADMIN_PASSWORD', 'admin123')
HEAD_EMAIL = os.environ.get('TEST_HEAD_EMAIL', 'head@retailflow.com')
HEAD_PASSWORD = os.environ.get('TEST_HEAD_PASSWORD', 'head123')
CRM_EMAIL = os.environ.get('TEST_CRM_EMAIL', 'crm@retailflow.com')
CRM_PASSWORD = os.environ.get('TEST_CRM_PASSWORD', 'crm123')
PROMOTER_EMAIL = os.environ.get('TEST_PROMOTER_EMAIL', 'promoter@test.com')
PROMOTER_PASSWORD = os.environ.get('TEST_PROMOTER_PASSWORD', '123')


def get_token(email: str, password: str) -> str:
    """Get auth token for a user."""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    if resp.status_code == 200:
        return resp.json().get("token", "")
    return ""


def get_manager_lead_id(token: str) -> str:
    """Get a lead ID that the manager has access to."""
    resp = requests.get(
        f"{BASE_URL}/api/leads/list?page_size=1",
        headers={"Authorization": f"Bearer {token}"}
    )
    if resp.status_code == 200:
        leads = resp.json().get("leads", [])
        if leads:
            return leads[0]["id"]
    return ""


class TestVoiceNoteUploadValidation:
    """Tests for voice-note-upload endpoint validation paths."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures."""
        self.manager_token = get_token(MANAGER_EMAIL, MANAGER_PASSWORD)
        self.admin_token = get_token(ADMIN_EMAIL, ADMIN_PASSWORD)
        self.head_token = get_token(HEAD_EMAIL, HEAD_PASSWORD)
        self.crm_token = get_token(CRM_EMAIL, CRM_PASSWORD)
        self.promoter_token = get_token(PROMOTER_EMAIL, PROMOTER_PASSWORD)
        
        # Get a valid lead ID for testing
        self.lead_id = get_manager_lead_id(self.manager_token)
        
        assert self.manager_token, "Manager login failed"
        assert self.lead_id, "No leads found for manager"

    def test_voice_note_upload_empty_body_returns_400(self):
        """POST /api/leads/voice-note-upload/{lead_id} returns 400 when no audio data sent."""
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.manager_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b""
        )
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
        assert "No audio data" in resp.json().get("detail", "")

    def test_voice_note_upload_small_data_returns_400(self):
        """POST /api/leads/voice-note-upload/{lead_id} returns 400 when audio data < 1000 bytes."""
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.manager_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"small audio data"
        )
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
        assert "No audio data" in resp.json().get("detail", "")

    def test_voice_note_upload_nonexistent_lead_returns_404(self):
        """POST /api/leads/voice-note-upload/{lead_id} returns 404 for non-existent lead."""
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/non-existent-lead-id-12345",
            headers={
                "Authorization": f"Bearer {self.manager_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"test"
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}"
        assert "Lead not found" in resp.json().get("detail", "")

    def test_voice_note_upload_admin_role_returns_403(self):
        """POST /api/leads/voice-note-upload/{lead_id} returns 403 for admin role."""
        if not self.admin_token:
            pytest.skip("Admin login failed")
        
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.admin_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"test"
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        assert "Only managers and promoters" in resp.json().get("detail", "")

    def test_voice_note_upload_head_role_returns_403(self):
        """POST /api/leads/voice-note-upload/{lead_id} returns 403 for head role."""
        if not self.head_token:
            pytest.skip("Head login failed")
        
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.head_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"test"
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        assert "Only managers and promoters" in resp.json().get("detail", "")

    def test_voice_note_upload_crm_role_returns_403(self):
        """POST /api/leads/voice-note-upload/{lead_id} returns 403 for CRM role."""
        if not self.crm_token:
            pytest.skip("CRM login failed")
        
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.crm_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"test"
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        assert "Only managers and promoters" in resp.json().get("detail", "")

    def test_voice_note_upload_manager_role_accepts_request(self):
        """POST /api/leads/voice-note-upload/{lead_id} accepts request from manager role.
        
        Note: With valid audio data, this would return 200. With small test data,
        it returns 400 for 'No audio data' which means role check passed.
        """
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.manager_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"test"
        )
        # Manager role should pass the role check (403 would mean role denied)
        # We expect 400 (audio validation) not 403 (role denied)
        assert resp.status_code != 403, f"Manager should be allowed, got 403"
        # Should be 400 for audio validation, not 403 for role
        assert resp.status_code == 400, f"Expected 400 (audio validation), got {resp.status_code}"

    def test_voice_note_upload_promoter_role_accepts_request(self):
        """POST /api/leads/voice-note-upload/{lead_id} accepts request from promoter role.
        
        Note: Promoter role should pass the role check. Even if promoter doesn't have
        access to this specific lead, the role check should pass first.
        """
        if not self.promoter_token:
            pytest.skip("Promoter login failed")
        
        resp = requests.post(
            f"{BASE_URL}/api/leads/voice-note-upload/{self.lead_id}",
            headers={
                "Authorization": f"Bearer {self.promoter_token}",
                "Content-Type": "application/octet-stream"
            },
            data=b"test"
        )
        # Promoter role should pass the role check (403 would mean role denied)
        # We expect either 400 (audio validation) or 404 (lead not assigned to promoter)
        # but NOT 403 with "Only managers and promoters" message
        if resp.status_code == 403:
            detail = resp.json().get("detail", "")
            # "Only managers and promoters" means role check failed - this is a bug
            # "Not your lead" means role check passed but lead access denied - this is OK
            assert "Only managers and promoters" not in detail, f"Promoter role should be allowed"
        else:
            # 400 or 404 are acceptable (audio validation or lead not found/not assigned)
            assert resp.status_code in [400, 404], f"Expected 400 or 404, got {resp.status_code}"


class TestVoiceNoteUploadCodeQuality:
    """Tests for code quality fixes mentioned in the review request."""

    def test_config_py_exists_with_env_credentials(self):
        """test_config.py exists with env-based credentials."""
        config_path = "/app/backend/tests/test_config.py"
        assert os.path.exists(config_path), f"{config_path} does not exist"
        
        with open(config_path, 'r') as f:
            content = f.read()
        
        # Check for env-based credentials
        assert "os.environ.get" in content, "test_config.py should use os.environ.get"
        assert "BASE_URL" in content, "test_config.py should define BASE_URL"
        assert "ADMIN_EMAIL" in content, "test_config.py should define ADMIN_EMAIL"

    def test_conftest_py_exists_with_pytest_configure(self):
        """conftest.py exists with pytest_configure."""
        conftest_path = "/app/backend/tests/conftest.py"
        assert os.path.exists(conftest_path), f"{conftest_path} does not exist"
        
        with open(conftest_path, 'r') as f:
            content = f.read()
        
        # Check for pytest_configure
        assert "def pytest_configure" in content, "conftest.py should define pytest_configure"
        assert "os.environ" in content, "conftest.py should set environment variables"
