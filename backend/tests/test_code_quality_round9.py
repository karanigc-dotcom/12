"""
Code Quality Round 9 - Backend API Tests
Tests for:
- Admin download templates (users, stores, promoters) - TEMPLATE_CONFIGS dict
- Head submissions and detailed analytics APIs
- Admin analytics API
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}
POWER_CREDS = {"email": "power@retailflow.com", "password": "power123"}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Admin authentication failed")


@pytest.fixture(scope="module")
def head_token():
    """Get head auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Head authentication failed")


@pytest.fixture(scope="module")
def manager_token():
    """Get manager auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Manager authentication failed")


@pytest.fixture(scope="module")
def power_token():
    """Get power user auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=POWER_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Power user authentication failed")


class TestAdminAuth:
    """Admin authentication tests."""
    
    def test_admin_login_success(self):
        """Test admin login returns token."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data["user"]["role"] == "admin"


class TestAdminDownloadTemplates:
    """Test download template endpoints - TEMPLATE_CONFIGS dict refactoring."""
    
    def test_download_users_template(self, admin_token):
        """Test /api/admin/download-template/users returns Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/users", headers=headers)
        assert response.status_code == 200
        # Check content type is Excel
        content_type = response.headers.get('content-type', '')
        assert 'spreadsheet' in content_type or 'excel' in content_type or 'octet-stream' in content_type
        # Check content disposition has filename
        content_disp = response.headers.get('content-disposition', '')
        assert 'users_template.xlsx' in content_disp
    
    def test_download_stores_template(self, admin_token):
        """Test /api/admin/download-template/stores returns Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/stores", headers=headers)
        assert response.status_code == 200
        content_type = response.headers.get('content-type', '')
        assert 'spreadsheet' in content_type or 'excel' in content_type or 'octet-stream' in content_type
        content_disp = response.headers.get('content-disposition', '')
        assert 'stores_template.xlsx' in content_disp
    
    def test_download_promoters_template(self, admin_token):
        """Test /api/admin/download-template/promoters returns Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/promoters", headers=headers)
        assert response.status_code == 200
        content_type = response.headers.get('content-type', '')
        assert 'spreadsheet' in content_type or 'excel' in content_type or 'octet-stream' in content_type
        content_disp = response.headers.get('content-disposition', '')
        assert 'promoters_template.xlsx' in content_disp
    
    def test_download_sales_template(self, admin_token):
        """Test /api/admin/download-template/sales returns Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/sales", headers=headers)
        assert response.status_code == 200
        content_type = response.headers.get('content-type', '')
        assert 'spreadsheet' in content_type or 'excel' in content_type or 'octet-stream' in content_type
    
    def test_download_brands_template(self, admin_token):
        """Test /api/admin/download-template/brands returns Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/brands", headers=headers)
        assert response.status_code == 200
        content_type = response.headers.get('content-type', '')
        assert 'spreadsheet' in content_type or 'excel' in content_type or 'octet-stream' in content_type
    
    def test_download_incentive_rules_template(self, admin_token):
        """Test /api/admin/download-template/incentive-rules returns Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/incentive-rules", headers=headers)
        assert response.status_code == 200
        content_type = response.headers.get('content-type', '')
        assert 'spreadsheet' in content_type or 'excel' in content_type or 'octet-stream' in content_type
    
    def test_download_invalid_template_returns_400(self, admin_token):
        """Test invalid template type returns 400."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/invalid-type", headers=headers)
        assert response.status_code == 400


class TestAdminAnalytics:
    """Test admin analytics API."""
    
    def test_admin_analytics_returns_data(self, admin_token):
        """Test /api/admin/analytics returns analytics data."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify expected fields exist
        assert "totalSubmissions" in data or "totalStores" in data or "chartData" in data


class TestHeadSubmissions:
    """Test head submissions API."""
    
    def test_head_submissions_daily(self, head_token):
        """Test /api/head/submissions?period=daily returns data."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify response structure - returns list of submissions
        assert isinstance(data, list)
    
    def test_head_submissions_monthly(self, head_token):
        """Test /api/head/submissions?period=monthly returns data."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/submissions?period=monthly", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify response structure - returns list of submissions
        assert isinstance(data, list)


class TestHeadDetailedAnalytics:
    """Test head detailed analytics API."""
    
    def test_head_detailed_analytics_returns_data(self, head_token):
        """Test /api/head/detailed-analytics returns analytics data."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/detailed-analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify expected fields
        assert "onTimeCount" in data or "lateCount" in data or "storeSummary" in data
    
    def test_head_detailed_analytics_with_period(self, head_token):
        """Test /api/head/detailed-analytics?period=daily returns data."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/detailed-analytics?period=daily", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)


class TestManagerDashboard:
    """Test manager dashboard APIs."""
    
    def test_manager_tasks(self, manager_token):
        """Test /api/manager/tasks returns tasks."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/tasks", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, (list, dict))
    
    def test_manager_pending_resolutions(self, manager_token):
        """Test /api/manager/pending-resolutions returns data."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "resolutions" in data


class TestPowerUserDashboard:
    """Test power user dashboard APIs."""
    
    def test_power_analytics(self, power_token):
        """Test /api/power/analytics returns data."""
        headers = {"Authorization": f"Bearer {power_token}"}
        response = requests.get(f"{BASE_URL}/api/power/analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_health_check(self):
        """Test /api/health returns healthy status."""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ["healthy", "degraded"]
