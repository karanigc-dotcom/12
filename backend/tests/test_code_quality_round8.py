"""
Code Quality Round 8 - Backend API Tests
Tests for refactored admin routes and extracted Python functions
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestAdminAPIs:
    """Admin API endpoint tests after refactoring"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup admin auth token"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert login_resp.status_code == 200, f"Admin login failed: {login_resp.text}"
        token = login_resp.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_admin_analytics_endpoint(self):
        """Test /api/admin/analytics returns data"""
        resp = self.session.get(f"{BASE_URL}/api/admin/analytics")
        assert resp.status_code == 200, f"Analytics failed: {resp.text}"
        data = resp.json()
        assert "totalSubmissions" in data or "total" in data or isinstance(data, dict)
    
    def test_admin_all_submissions_endpoint(self):
        """Test /api/admin/all-submissions returns data"""
        resp = self.session.get(f"{BASE_URL}/api/admin/all-submissions")
        assert resp.status_code == 200, f"All submissions failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list) or "submissions" in data
    
    def test_admin_users_endpoint(self):
        """Test /api/admin/users returns data"""
        resp = self.session.get(f"{BASE_URL}/api/admin/users")
        assert resp.status_code == 200, f"Users failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)
    
    def test_admin_tasks_endpoint(self):
        """Test /api/admin/tasks returns data"""
        resp = self.session.get(f"{BASE_URL}/api/admin/tasks")
        assert resp.status_code == 200, f"Tasks failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)
    
    def test_admin_stores_endpoint(self):
        """Test /api/admin/stores returns data"""
        resp = self.session.get(f"{BASE_URL}/api/admin/stores")
        assert resp.status_code == 200, f"Stores failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)
    
    def test_admin_promoters_endpoint(self):
        """Test /api/admin/promoters returns data"""
        resp = self.session.get(f"{BASE_URL}/api/admin/promoters")
        assert resp.status_code == 200, f"Promoters failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, (list, dict))


class TestHeadAPIs:
    """Head API endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup head auth token"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert login_resp.status_code == 200, f"Head login failed: {login_resp.text}"
        token = login_resp.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_head_submissions_daily(self):
        """Test /api/head/submissions?period=daily returns data"""
        resp = self.session.get(f"{BASE_URL}/api/head/submissions?period=daily")
        assert resp.status_code == 200, f"Head submissions failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)
    
    def test_head_analytics_daily(self):
        """Test /api/head/analytics?period=daily returns data"""
        resp = self.session.get(f"{BASE_URL}/api/head/analytics?period=daily")
        assert resp.status_code == 200, f"Head analytics failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, dict)
    
    def test_head_pending_stores(self):
        """Test /api/head/pending-stores returns data"""
        resp = self.session.get(f"{BASE_URL}/api/head/pending-stores?period=daily")
        assert resp.status_code == 200, f"Pending stores failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)


class TestLeadsAPIs:
    """Leads API endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup head auth token for leads"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert login_resp.status_code == 200, f"Head login failed: {login_resp.text}"
        token = login_resp.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_leads_dashboard_head(self):
        """Test /api/leads/dashboard/head returns data"""
        resp = self.session.get(f"{BASE_URL}/api/leads/dashboard/head")
        assert resp.status_code == 200, f"Leads dashboard failed: {resp.text}"
        data = resp.json()
        assert "summary" in data or "stores" in data or isinstance(data, dict)


class TestManagerAPIs:
    """Manager API endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup manager auth token"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert login_resp.status_code == 200, f"Manager login failed: {login_resp.text}"
        token = login_resp.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_manager_tasks(self):
        """Test /api/manager/tasks returns data"""
        resp = self.session.get(f"{BASE_URL}/api/manager/tasks")
        assert resp.status_code == 200, f"Manager tasks failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)
    
    def test_manager_today_status(self):
        """Test /api/manager/today-status returns data"""
        resp = self.session.get(f"{BASE_URL}/api/manager/today-status")
        assert resp.status_code == 200, f"Today status failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, dict)
    
    def test_manager_submissions(self):
        """Test /api/manager/submissions returns data"""
        resp = self.session.get(f"{BASE_URL}/api/manager/submissions")
        assert resp.status_code == 200, f"Manager submissions failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list)


class TestPowerUserAPIs:
    """Power User API endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup power user auth token"""
        self.session = requests.Session()
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        assert login_resp.status_code == 200, f"Power user login failed: {login_resp.text}"
        token = login_resp.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_power_analytics(self):
        """Test /api/power/analytics returns data"""
        resp = self.session.get(f"{BASE_URL}/api/power/analytics")
        assert resp.status_code == 200, f"Power analytics failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, dict)
    
    def test_power_yesterday_summary(self):
        """Test /api/power/yesterday-summary returns data"""
        resp = self.session.get(f"{BASE_URL}/api/power/yesterday-summary")
        assert resp.status_code == 200, f"Yesterday summary failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, dict)


class TestRoleRedirects:
    """Test that all role logins work correctly"""
    
    def test_admin_login(self):
        """Admin login works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("user", {}).get("role") == "admin"
    
    def test_manager_login(self):
        """Manager login works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("user", {}).get("role") in ["manager", "manager_mobile", "manager_accounts"]
    
    def test_head_login(self):
        """Head login works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("user", {}).get("role") in ["head", "head_mobile", "head_marketing", "head_accounts"]
    
    def test_power_user_login(self):
        """Power user login works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("user", {}).get("role") == "power_user"
