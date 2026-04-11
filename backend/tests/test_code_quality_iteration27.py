"""
Test suite for code quality refactoring iteration 27.
Tests all role logins, admin analytics, submissions, lead validation, and backend routes.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
CRM_CREDS = {"email": "crm@retailflow.com", "password": "crm123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
POWER_CREDS = {"email": "power@retailflow.com", "password": "power123"}


class TestBackendHealth:
    """Verify backend is running without import errors."""
    
    def test_health_endpoint(self):
        """Test backend health check."""
        response = requests.get(f"{BASE_URL}/api/health", timeout=10)
        assert response.status_code == 200, f"Health check failed: {response.text}"
        print("✓ Backend health check passed")


class TestAdminLogin:
    """Test admin login and dashboard access."""
    
    def test_admin_login_success(self):
        """Admin login with valid credentials."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=10)
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data.get("user", {}).get("role") == "admin", "User is not admin"
        print("✓ Admin login successful")
        return data["token"]
    
    def test_admin_analytics_endpoint(self):
        """Test GET /api/admin/analytics."""
        token = self.test_admin_login_success()
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{BASE_URL}/api/admin/analytics", headers=headers, timeout=10)
        assert response.status_code == 200, f"Admin analytics failed: {response.text}"
        data = response.json()
        assert "totalUsers" in data, "Missing totalUsers in analytics"
        assert "totalStores" in data, "Missing totalStores in analytics"
        assert "totalTasks" in data, "Missing totalTasks in analytics"
        assert "totalSubmissions" in data, "Missing totalSubmissions in analytics"
        print(f"✓ Admin analytics: {data['totalUsers']} users, {data['totalStores']} stores, {data['totalTasks']} tasks")
    
    def test_admin_detailed_analytics(self):
        """Test GET /api/admin/detailed-analytics (refactored with helper functions)."""
        token = self.test_admin_login_success()
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{BASE_URL}/api/admin/detailed-analytics", headers=headers, timeout=15)
        assert response.status_code == 200, f"Detailed analytics failed: {response.text}"
        data = response.json()
        # Verify structure from refactored _get_detailed_analytics
        assert "storeSummary" in data, "Missing storeSummary"
        assert "chartData" in data, "Missing chartData"
        assert "monthlyChartData" in data, "Missing monthlyChartData"
        assert "totalSubmissions" in data, "Missing totalSubmissions"
        assert "mobileAuditAnalytics" in data, "Missing mobileAuditAnalytics"
        print(f"✓ Detailed analytics: {data['totalSubmissions']} total submissions")
    
    def test_admin_all_submissions_pagination(self):
        """Test GET /api/admin/all-submissions with pagination (uses _build_submission_filters)."""
        token = self.test_admin_login_success()
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(
            f"{BASE_URL}/api/admin/all-submissions?page=1&page_size=10",
            headers=headers, timeout=10
        )
        assert response.status_code == 200, f"All submissions failed: {response.text}"
        data = response.json()
        assert "submissions" in data, "Missing submissions array"
        assert "total" in data, "Missing total count"
        assert "page" in data, "Missing page number"
        assert "pageSize" in data, "Missing pageSize"
        print(f"✓ Admin submissions: page {data['page']}, {len(data['submissions'])} items, total {data['total']}")


class TestCRMLogin:
    """Test CRM user login and lead management."""
    
    def test_crm_login_success(self):
        """CRM login with valid credentials."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CRM_CREDS, timeout=10)
        assert response.status_code == 200, f"CRM login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data.get("user", {}).get("role") == "crm", f"User role is {data.get('user', {}).get('role')}, expected crm"
        print("✓ CRM login successful")
        return data["token"]
    
    def test_crm_dashboard(self):
        """Test GET /api/leads/dashboard/crm."""
        token = self.test_crm_login_success()
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/crm", headers=headers, timeout=10)
        assert response.status_code == 200, f"CRM dashboard failed: {response.text}"
        data = response.json()
        assert "totalLeads" in data, "Missing totalLeads"
        assert "hotPending" in data, "Missing hotPending"
        assert "byStatus" in data, "Missing byStatus"
        assert "byPriority" in data, "Missing byPriority"
        print(f"✓ CRM dashboard: {data['totalLeads']} total leads, {data['hotPending']} hot pending")


class TestLeadValidation:
    """Test lead creation with mobile number validation (field_validator)."""
    
    def get_crm_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CRM_CREDS, timeout=10)
        return response.json()["token"]
    
    def test_lead_create_empty_mobile_rejected(self):
        """POST /api/leads/create should reject empty mobile number."""
        token = self.get_crm_token()
        headers = {"Authorization": f"Bearer {token}"}
        
        # Get a valid store ID first
        admin_token = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=10).json()["token"]
        stores = requests.get(f"{BASE_URL}/api/admin/stores", headers={"Authorization": f"Bearer {admin_token}"}, timeout=10).json()
        store_id = stores[0]["storeId"] if stores else "S1"
        
        # Try to create lead with empty mobile
        lead_data = {
            "customerName": "TEST_EmptyMobile",
            "mobileNumber": "",  # Empty mobile - should be rejected
            "productInterested": "Test Product",
            "assignedStoreId": store_id,
            "priority": "Warm"
        }
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=headers, timeout=10)
        assert response.status_code == 422, f"Expected 422 for empty mobile, got {response.status_code}: {response.text}"
        print("✓ Empty mobile number correctly rejected with 422")
    
    def test_lead_create_whitespace_mobile_rejected(self):
        """POST /api/leads/create should reject whitespace-only mobile number."""
        token = self.get_crm_token()
        headers = {"Authorization": f"Bearer {token}"}
        
        admin_token = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=10).json()["token"]
        stores = requests.get(f"{BASE_URL}/api/admin/stores", headers={"Authorization": f"Bearer {admin_token}"}, timeout=10).json()
        store_id = stores[0]["storeId"] if stores else "S1"
        
        lead_data = {
            "customerName": "TEST_WhitespaceMobile",
            "mobileNumber": "   ",  # Whitespace only - should be rejected
            "productInterested": "Test Product",
            "assignedStoreId": store_id,
            "priority": "Warm"
        }
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=headers, timeout=10)
        assert response.status_code == 422, f"Expected 422 for whitespace mobile, got {response.status_code}: {response.text}"
        print("✓ Whitespace-only mobile number correctly rejected with 422")
    
    def test_lead_create_valid_data_success(self):
        """POST /api/leads/create with valid data should succeed."""
        token = self.get_crm_token()
        headers = {"Authorization": f"Bearer {token}"}
        
        admin_token = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=10).json()["token"]
        stores = requests.get(f"{BASE_URL}/api/admin/stores", headers={"Authorization": f"Bearer {admin_token}"}, timeout=10).json()
        store_id = stores[0]["storeId"] if stores else "S1"
        
        import uuid
        lead_data = {
            "customerName": f"TEST_ValidLead_{uuid.uuid4().hex[:6]}",
            "mobileNumber": "9876543210",  # Valid mobile
            "productInterested": "Test Product",
            "assignedStoreId": store_id,
            "priority": "Hot",
            "leadSource": "Walk-in",
            "notes": "Test lead for iteration 27"
        }
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=headers, timeout=15)
        assert response.status_code == 200, f"Lead creation failed: {response.text}"
        data = response.json()
        assert data.get("success") is True, "Lead creation not successful"
        assert "lead" in data, "No lead in response"
        assert data["lead"]["mobileNumber"] == "9876543210", "Mobile number mismatch"
        print(f"✓ Lead created successfully: {data['lead']['id']}")
        return data["lead"]["id"]


class TestLeadsList:
    """Test GET /api/leads endpoint."""
    
    def test_get_leads_list(self):
        """GET /api/leads returns leads for CRM user."""
        token = requests.post(f"{BASE_URL}/api/auth/login", json=CRM_CREDS, timeout=10).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{BASE_URL}/api/leads/list?page_size=100", headers=headers, timeout=10)
        assert response.status_code == 200, f"Get leads failed: {response.text}"
        data = response.json()
        assert "leads" in data, "Missing leads array"
        assert "total" in data, "Missing total count"
        print(f"✓ GET /api/leads: {len(data['leads'])} leads returned, total {data['total']}")


class TestManagerLogin:
    """Test manager login and dashboard."""
    
    def test_manager_login_success(self):
        """Manager login with valid credentials."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS, timeout=10)
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data.get("user", {}).get("role") == "manager", f"User role is {data.get('user', {}).get('role')}, expected manager"
        print("✓ Manager login successful")
        return data["token"]
    
    def test_manager_dashboard_loads(self):
        """Test manager dashboard endpoints."""
        token = self.test_manager_login_success()
        headers = {"Authorization": f"Bearer {token}"}
        
        # Test manager tasks endpoint
        response = requests.get(f"{BASE_URL}/api/manager/tasks", headers=headers, timeout=10)
        assert response.status_code == 200, f"Manager tasks failed: {response.text}"
        print("✓ Manager tasks endpoint working")
        
        # Test manager today status
        response = requests.get(f"{BASE_URL}/api/manager/today-status", headers=headers, timeout=10)
        assert response.status_code == 200, f"Manager today-status failed: {response.text}"
        print("✓ Manager today-status endpoint working")


class TestHeadLogin:
    """Test retail head login and dashboard."""
    
    def test_head_login_success(self):
        """Head login with valid credentials."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS, timeout=10)
        assert response.status_code == 200, f"Head login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data.get("user", {}).get("role") == "head", f"User role is {data.get('user', {}).get('role')}, expected head"
        print("✓ Head login successful")
        return data["token"]
    
    def test_head_dashboard_loads(self):
        """Test head dashboard endpoints."""
        token = self.test_head_login_success()
        headers = {"Authorization": f"Bearer {token}"}
        
        # Test head submissions endpoint
        response = requests.get(f"{BASE_URL}/api/head/submissions", headers=headers, timeout=10)
        assert response.status_code == 200, f"Head submissions failed: {response.text}"
        print("✓ Head submissions endpoint working")
        
        # Test head analytics
        response = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=headers, timeout=10)
        assert response.status_code == 200, f"Head analytics failed: {response.text}"
        print("✓ Head analytics endpoint working")
        
        # Test head leads dashboard
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/head", headers=headers, timeout=10)
        assert response.status_code == 200, f"Head leads dashboard failed: {response.text}"
        print("✓ Head leads dashboard endpoint working")


class TestPowerUserLogin:
    """Test power user login."""
    
    def test_power_user_login_success(self):
        """Power user login with valid credentials."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=POWER_CREDS, timeout=10)
        assert response.status_code == 200, f"Power user login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data.get("user", {}).get("role") == "power_user", f"User role is {data.get('user', {}).get('role')}, expected power_user"
        print("✓ Power user login successful")


class TestBackendRoutesRegistered:
    """Verify all backend routes are registered without import errors."""
    
    def test_auth_routes(self):
        """Test auth routes are registered."""
        # Login endpoint
        response = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "test", "password": "test"}, timeout=10)
        assert response.status_code in [200, 401], f"Auth route not registered: {response.status_code}"
        print("✓ Auth routes registered")
    
    def test_admin_routes(self):
        """Test admin routes are registered."""
        token = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=10).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        endpoints = [
            "/api/admin/users",
            "/api/admin/stores",
            "/api/admin/tasks",
            "/api/admin/analytics",
            "/api/admin/detailed-analytics",
            "/api/admin/all-submissions",
        ]
        for endpoint in endpoints:
            response = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=10)
            assert response.status_code == 200, f"Route {endpoint} failed: {response.status_code}"
        print(f"✓ All {len(endpoints)} admin routes registered and working")
    
    def test_leads_routes(self):
        """Test leads routes are registered."""
        token = requests.post(f"{BASE_URL}/api/auth/login", json=CRM_CREDS, timeout=10).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        endpoints = [
            "/api/leads/list",
            "/api/leads/dashboard/crm",
            "/api/leads/report/summary",
        ]
        for endpoint in endpoints:
            response = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=10)
            assert response.status_code == 200, f"Route {endpoint} failed: {response.status_code}"
        print(f"✓ All {len(endpoints)} leads routes registered and working")
    
    def test_manager_routes(self):
        """Test manager routes are registered."""
        token = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS, timeout=10).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        endpoints = [
            "/api/manager/tasks",
            "/api/manager/today-status",
            "/api/manager/submissions",
        ]
        for endpoint in endpoints:
            response = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=10)
            assert response.status_code == 200, f"Route {endpoint} failed: {response.status_code}"
        print(f"✓ All {len(endpoints)} manager routes registered and working")
    
    def test_head_routes(self):
        """Test head routes are registered."""
        token = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS, timeout=10).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        endpoints = [
            "/api/head/submissions",
            "/api/head/analytics",
        ]
        for endpoint in endpoints:
            response = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=10)
            assert response.status_code == 200, f"Route {endpoint} failed: {response.status_code}"
        print(f"✓ All {len(endpoints)} head routes registered and working")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
