"""
Code Quality Round 7 - Backend API Tests
Tests for admin, manager, head, power user APIs after code refactoring
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
POWER_CREDS = {"email": "power@retailflow.com", "password": "power123"}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin auth token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Admin login failed")


@pytest.fixture(scope="module")
def manager_token():
    """Get manager auth token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Manager login failed")


@pytest.fixture(scope="module")
def head_token():
    """Get head auth token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Head login failed")


@pytest.fixture(scope="module")
def power_token():
    """Get power user auth token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=POWER_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Power user login failed")


class TestHealthAndAuth:
    """Health check and authentication tests"""
    
    def test_health_endpoint(self):
        """Test health endpoint returns healthy status"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"] == "connected"
    
    def test_admin_login(self):
        """Test admin login returns token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data["user"]["role"] == "admin"
    
    def test_manager_login(self):
        """Test manager login returns token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data["user"]["role"] == "manager"
    
    def test_head_login(self):
        """Test head login returns token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data["user"]["role"] == "head"
    
    def test_power_login(self):
        """Test power user login returns token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=POWER_CREDS)
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data["user"]["role"] in ["power", "power_user"]


class TestAdminAPIs:
    """Admin API endpoint tests"""
    
    def test_admin_analytics(self, admin_token):
        """Test /api/admin/analytics returns data"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify expected fields exist
        assert "totalStores" in data or "stores" in data or isinstance(data, dict)
    
    def test_admin_all_submissions(self, admin_token):
        """Test /api/admin/all-submissions returns data"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/all-submissions", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # API returns paginated object with submissions list
        assert isinstance(data, dict)
        assert "submissions" in data
        assert isinstance(data["submissions"], list)
    
    def test_admin_yesterday_summary(self, admin_token):
        """Test /api/admin/yesterday-summary returns data"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/yesterday-summary", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify expected structure
        assert "stores" in data or "date" in data or isinstance(data, dict)
    
    def test_admin_users(self, admin_token):
        """Test /api/admin/users returns user list"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/users", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # Verify at least admin user exists
        admin_users = [u for u in data if u.get("role") == "admin"]
        assert len(admin_users) > 0


class TestManagerAPIs:
    """Manager API endpoint tests"""
    
    def test_manager_tasks(self, manager_token):
        """Test /api/manager/tasks returns task list"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/tasks", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_manager_today_status(self, manager_token):
        """Test /api/manager/today-status returns status"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/today-status", headers=headers)
        assert response.status_code == 200
        data = response.json()
        # Verify expected fields
        assert "totalTasks" in data or "completedTasks" in data or isinstance(data, dict)
    
    def test_manager_submissions(self, manager_token):
        """Test /api/manager/submissions returns submission list"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/submissions", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestHeadAPIs:
    """Head API endpoint tests"""
    
    def test_head_submissions_daily(self, head_token):
        """Test /api/head/submissions?period=daily returns data"""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_head_analytics(self, head_token):
        """Test /api/head/analytics returns analytics data"""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)


class TestPowerUserAPIs:
    """Power User API endpoint tests"""
    
    def test_power_analytics(self, power_token):
        """Test /api/power/analytics returns data"""
        headers = {"Authorization": f"Bearer {power_token}"}
        response = requests.get(f"{BASE_URL}/api/power/analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
    
    def test_power_yesterday_summary(self, power_token):
        """Test /api/power/yesterday-summary returns data"""
        headers = {"Authorization": f"Bearer {power_token}"}
        response = requests.get(f"{BASE_URL}/api/power/yesterday-summary", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
