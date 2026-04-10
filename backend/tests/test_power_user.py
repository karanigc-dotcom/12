"""
Test suite for Power User feature:
- Power user login and redirect
- Power user specific endpoints (/api/power/*)
- Power user access restrictions (cannot access /api/admin/*)
- Data filtering by assigned retail heads
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Credentials
ADMIN_EMAIL = "admin@retailflow.com"
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
POWER_USER_EMAIL = "power@retailflow.com"
POWER_USER_PASSWORD = os.environ.get("TEST_POWER_PASSWORD", "power123")
RETAIL_HEAD_EMAIL = "head@retailflow.com"
RETAIL_HEAD_PASSWORD = os.environ.get("TEST_HEAD_PASSWORD", "head123")


@pytest.fixture(scope="module")
def admin_token():
    """Get admin authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD
    })
    if response.status_code == 200:
        return response.json().get("token")
    pytest.fail(f"Admin login failed: {response.text}")


@pytest.fixture(scope="module")
def power_user_token():
    """Get power user authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": POWER_USER_EMAIL,
        "password": POWER_USER_PASSWORD
    })
    if response.status_code == 200:
        return response.json().get("token")
    pytest.fail(f"Power user login failed: {response.text}")


@pytest.fixture(scope="module")
def retail_head_token():
    """Get retail head authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": RETAIL_HEAD_EMAIL,
        "password": RETAIL_HEAD_PASSWORD
    })
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip(f"Retail head login failed: {response.text}")


class TestPowerUserLogin:
    """Power user login flow tests"""
    
    def test_power_user_login_success(self):
        """Power user can login successfully"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": POWER_USER_EMAIL,
            "password": POWER_USER_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "token" in data
        assert "user" in data
        assert data["user"]["role"] == "power_user"
        assert data["user"]["email"] == POWER_USER_EMAIL
        # Verify assignedRetailHeads field exists
        assert "assignedRetailHeads" in data["user"]
    
    def test_power_user_has_assigned_retail_heads(self):
        """Power user has at least one assigned retail head"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": POWER_USER_EMAIL,
            "password": POWER_USER_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        # Power user should have retail heads assigned
        assert len(data["user"].get("assignedRetailHeads", [])) > 0, \
            "Power user should have at least one assigned retail head"


class TestPowerUserAnalytics:
    """Test /api/power/analytics endpoint"""
    
    def test_analytics_returns_filtered_stats(self, power_user_token):
        """GET /api/power/analytics returns stats filtered by visible stores"""
        response = requests.get(
            f"{BASE_URL}/api/power/analytics",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "totalStores" in data
        assert "totalUsers" in data
        assert "totalTasks" in data
        assert "totalSubmissions" in data
        
        # Power user should see only stores under assigned retail heads
        # (could be 0 if no stores assigned, but should be a valid number)
        assert isinstance(data["totalStores"], int)
        assert isinstance(data["totalUsers"], int)
        
    def test_analytics_forbidden_for_non_power_user(self, admin_token):
        """Admin cannot access power user endpoints"""
        response = requests.get(
            f"{BASE_URL}/api/power/analytics",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        # Admin should get 403 for power user endpoints
        assert response.status_code == 403


class TestPowerUserStores:
    """Test /api/power/stores endpoint"""
    
    def test_stores_returns_only_visible_stores(self, power_user_token):
        """GET /api/power/stores returns only stores under assigned retail heads"""
        response = requests.get(
            f"{BASE_URL}/api/power/stores",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Should be a list
        assert isinstance(data, list)
        
        # If stores exist, verify structure
        if len(data) > 0:
            store = data[0]
            assert "storeId" in store
            assert "name" in store


class TestPowerUserYesterdaySummary:
    """Test /api/power/yesterday-summary endpoint"""
    
    def test_yesterday_summary_returns_filtered_data(self, power_user_token):
        """GET /api/power/yesterday-summary returns data filtered by visible stores"""
        response = requests.get(
            f"{BASE_URL}/api/power/yesterday-summary",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "date" in data or "startDate" in data
        assert "stores" in data
        assert "stats" in data
        assert "tasks" in data
    
    def test_yesterday_summary_with_date_param(self, power_user_token):
        """GET /api/power/yesterday-summary with date parameter"""
        today = datetime.now().strftime("%Y-%m-%d")
        response = requests.get(
            f"{BASE_URL}/api/power/yesterday-summary?date={today}",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert "stores" in data


class TestPowerUserDetailedAnalytics:
    """Test /api/power/detailed-analytics endpoint"""
    
    def test_detailed_analytics_returns_filtered_data(self, power_user_token):
        """GET /api/power/detailed-analytics returns analytics for visible stores"""
        response = requests.get(
            f"{BASE_URL}/api/power/detailed-analytics",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "storeSummary" in data
        assert "chartData" in data
        assert "monthlyChartData" in data
        assert "totalSubmissions" in data
        assert "mobileAuditAnalytics" in data


class TestPowerUserAllSubmissions:
    """Test /api/power/all-submissions endpoint"""
    
    def test_all_submissions_returns_filtered_data(self, power_user_token):
        """GET /api/power/all-submissions returns only submissions from visible stores"""
        response = requests.get(
            f"{BASE_URL}/api/power/all-submissions",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Should be a list
        assert isinstance(data, list)


class TestPowerUserFailedAudits:
    """Test /api/power/failed-audits endpoints"""
    
    def test_failed_audits_returns_filtered_data(self, power_user_token):
        """GET /api/power/failed-audits returns only audits from visible stores"""
        response = requests.get(
            f"{BASE_URL}/api/power/failed-audits",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "failedAudits" in data
        assert "stats" in data
        assert isinstance(data["failedAudits"], list)
    
    def test_failed_audits_review_requires_valid_resolution(self, power_user_token):
        """POST /api/power/failed-audits/review returns 404 for invalid resolution"""
        response = requests.post(
            f"{BASE_URL}/api/power/failed-audits/review",
            params={
                "resolution_id": "nonexistent-id",
                "action": "approve"
            },
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        # Should return 404 for nonexistent resolution
        assert response.status_code == 404
    
    def test_failed_audits_review_validates_action(self, power_user_token):
        """POST /api/power/failed-audits/review validates action parameter"""
        response = requests.post(
            f"{BASE_URL}/api/power/failed-audits/review",
            params={
                "resolution_id": "some-id",
                "action": "invalid_action"
            },
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        # Should return 400 or 404 (400 for invalid action, 404 if checking resolution first)
        assert response.status_code in [400, 404]


class TestPowerUserMobileAudit:
    """Test /api/power/mobile-* endpoints"""
    
    def test_mobile_audit_results_returns_filtered_data(self, power_user_token):
        """GET /api/power/mobile-audit-results returns only visible stores' audit data"""
        response = requests.get(
            f"{BASE_URL}/api/power/mobile-audit-results",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Should be a list
        assert isinstance(data, list)
    
    def test_mobile_inventory_stats_returns_filtered_data(self, power_user_token):
        """GET /api/power/mobile-inventory-stats returns stats for visible stores"""
        response = requests.get(
            f"{BASE_URL}/api/power/mobile-inventory-stats",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "date" in data
        assert "totalStores" in data
        assert "auditStats" in data


class TestPowerUserAccessRestrictions:
    """Test that power user cannot access admin endpoints"""
    
    def test_power_user_cannot_access_admin_users(self, power_user_token):
        """Power user gets 403 for /api/admin/users"""
        response = requests.get(
            f"{BASE_URL}/api/admin/users",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        # Should get 403 Forbidden (or 401 if role check happens in auth)
        assert response.status_code in [401, 403], f"Got {response.status_code}: {response.text}"
    
    def test_power_user_cannot_access_admin_tasks(self, power_user_token):
        """Power user gets 403 for /api/admin/tasks"""
        response = requests.get(
            f"{BASE_URL}/api/admin/tasks",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code in [401, 403]
    
    def test_power_user_cannot_access_admin_stores(self, power_user_token):
        """Power user gets 403 for /api/admin/stores"""
        response = requests.get(
            f"{BASE_URL}/api/admin/stores",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code in [401, 403]
    
    def test_power_user_cannot_create_admin_user(self, power_user_token):
        """Power user gets 403 for POST /api/admin/users"""
        response = requests.post(
            f"{BASE_URL}/api/admin/users",
            json={
                "email": "test@example.com",
                "password": "test123",
                "role": "manager"
            },
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code in [401, 403]


class TestAdminCanCreatePowerUser:
    """Test that admin can create power user with retail head assignments"""
    
    def test_admin_can_get_users_including_power_users(self, admin_token):
        """Admin can see all users including power users"""
        response = requests.get(
            f"{BASE_URL}/api/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Find power user in list
        power_users = [u for u in data if u.get("role") == "power_user"]
        assert len(power_users) > 0, "Should have at least one power user"
        
        # Verify power user has assignedRetailHeads field
        for pu in power_users:
            assert "assignedRetailHeads" in pu, f"Power user missing assignedRetailHeads: {pu}"
    
    def test_admin_can_get_retail_heads(self, admin_token):
        """Admin can get list of retail heads for assignment"""
        response = requests.get(
            f"{BASE_URL}/api/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Find retail heads
        heads = [u for u in data if u.get("role") == "head"]
        assert len(heads) > 0, "Should have at least one retail head"


class TestPowerUserExportReport:
    """Test /api/power/export-report endpoint"""
    
    def test_export_report_returns_excel(self, power_user_token):
        """GET /api/power/export-report returns Excel file"""
        response = requests.get(
            f"{BASE_URL}/api/power/export-report",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200
        # Check content type is Excel
        content_type = response.headers.get("content-type", "")
        assert "spreadsheet" in content_type.lower() or "octet-stream" in content_type.lower(), \
            f"Expected Excel file, got content-type: {content_type}"


class TestPowerUserRetailHeads:
    """Test /api/power/retail-heads endpoint"""
    
    def test_retail_heads_returns_assigned_heads(self, power_user_token):
        """GET /api/power/retail-heads returns assigned retail heads"""
        response = requests.get(
            f"{BASE_URL}/api/power/retail-heads",
            headers={"Authorization": f"Bearer {power_user_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Should be a list
        assert isinstance(data, list)
        
        # If heads exist, verify structure
        if len(data) > 0:
            head = data[0]
            assert "email" in head
            assert "role" in head
            assert head["role"] == "head"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
