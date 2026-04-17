"""
Test suite for TanStack Query integration, Permission Audit, and MongoDB aggregation refactor.
Tests: Admin login, permission-audit endpoint, yesterday-summary with aggregation, date range queries.
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
POWER_CREDS = {"email": "power@retailflow.com", "password": "power123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin authentication token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    if response.status_code != 200:
        pytest.skip(f"Admin login failed: {response.status_code} - {response.text}")
    return response.json().get("token")


@pytest.fixture(scope="module")
def power_token():
    """Get power user authentication token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=POWER_CREDS)
    if response.status_code != 200:
        pytest.skip(f"Power user login failed: {response.status_code}")
    return response.json().get("token")


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    """Admin auth headers."""
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def power_headers(power_token):
    """Power user auth headers."""
    return {"Authorization": f"Bearer {power_token}", "Content-Type": "application/json"}


class TestAdminLogin:
    """Test admin authentication."""

    def test_admin_login_success(self):
        """Admin login returns token and user data."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
        assert response.status_code == 200, f"Login failed: {response.text}"
        
        data = response.json()
        assert "token" in data, "Response missing token"
        assert "user" in data, "Response missing user"
        assert data["user"]["email"] == ADMIN_CREDS["email"]
        assert data["user"]["role"] == "admin"
        print(f"PASS: Admin login successful, role={data['user']['role']}")

    def test_admin_login_invalid_credentials(self):
        """Invalid credentials return 401."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "wrong@example.com", "password": "wrongpass"
        })
        assert response.status_code == 401
        print("PASS: Invalid credentials return 401")


class TestPermissionAuditAPI:
    """Test /api/admin/permission-audit endpoint."""

    def test_permission_audit_returns_data(self, admin_headers):
        """Permission audit returns role groups, anomalies, and summary."""
        response = requests.get(f"{BASE_URL}/api/admin/permission-audit", headers=admin_headers)
        assert response.status_code == 200, f"Permission audit failed: {response.text}"
        
        data = response.json()
        
        # Check required top-level fields
        assert "totalUsers" in data, "Missing totalUsers"
        assert "totalStores" in data, "Missing totalStores"
        assert "roleGroups" in data, "Missing roleGroups"
        assert "anomalies" in data, "Missing anomalies"
        assert "summary" in data, "Missing summary"
        
        print(f"PASS: Permission audit returned {data['totalUsers']} users, {data['totalStores']} stores")

    def test_permission_audit_role_groups_structure(self, admin_headers):
        """Role groups contain expected categories."""
        response = requests.get(f"{BASE_URL}/api/admin/permission-audit", headers=admin_headers)
        assert response.status_code == 200
        
        data = response.json()
        role_groups = data["roleGroups"]
        
        # Check all expected role groups exist
        expected_groups = ["admins", "power_users", "heads", "managers", "promoter_incharges", "crm"]
        for group in expected_groups:
            assert group in role_groups, f"Missing role group: {group}"
        
        print(f"PASS: All role groups present: {list(role_groups.keys())}")

    def test_permission_audit_user_entry_structure(self, admin_headers):
        """Each user entry has required fields."""
        response = requests.get(f"{BASE_URL}/api/admin/permission-audit", headers=admin_headers)
        assert response.status_code == 200
        
        data = response.json()
        
        # Check admin entry structure
        if data["roleGroups"]["admins"]:
            admin_entry = data["roleGroups"]["admins"][0]
            assert "id" in admin_entry, "Admin entry missing id"
            assert "email" in admin_entry, "Admin entry missing email"
            assert "role" in admin_entry, "Admin entry missing role"
            assert "storeCount" in admin_entry, "Admin entry missing storeCount"
            print(f"PASS: Admin entry structure valid: {admin_entry['email']}")
        
        # Check head entry structure (should have stores array)
        if data["roleGroups"]["heads"]:
            head_entry = data["roleGroups"]["heads"][0]
            assert "stores" in head_entry, "Head entry missing stores array"
            assert "storeCount" in head_entry, "Head entry missing storeCount"
            print(f"PASS: Head entry structure valid: {head_entry['email']} with {head_entry['storeCount']} stores")

    def test_permission_audit_summary_counts(self, admin_headers):
        """Summary contains correct role counts."""
        response = requests.get(f"{BASE_URL}/api/admin/permission-audit", headers=admin_headers)
        assert response.status_code == 200
        
        data = response.json()
        summary = data["summary"]
        
        # Check summary fields
        expected_fields = ["admins", "powerUsers", "heads", "managers", "promoterIncharges", "crm"]
        for field in expected_fields:
            assert field in summary, f"Summary missing {field}"
            assert isinstance(summary[field], int), f"Summary {field} should be int"
        
        # Verify counts match role groups
        assert summary["admins"] == len(data["roleGroups"]["admins"])
        assert summary["heads"] == len(data["roleGroups"]["heads"])
        
        print(f"PASS: Summary counts valid - admins={summary['admins']}, heads={summary['heads']}, managers={summary['managers']}")

    def test_permission_audit_anomalies_structure(self, admin_headers):
        """Anomalies array has correct structure."""
        response = requests.get(f"{BASE_URL}/api/admin/permission-audit", headers=admin_headers)
        assert response.status_code == 200
        
        data = response.json()
        anomalies = data["anomalies"]
        
        assert isinstance(anomalies, list), "Anomalies should be a list"
        
        if anomalies:
            anomaly = anomalies[0]
            assert "type" in anomaly, "Anomaly missing type"
            assert "message" in anomaly, "Anomaly missing message"
            print(f"PASS: Found {len(anomalies)} anomalies, first type: {anomaly['type']}")
        else:
            print("PASS: No anomalies found (clean data)")


class TestYesterdaySummaryAPI:
    """Test /api/admin/yesterday-summary with MongoDB aggregation."""

    def test_yesterday_summary_single_date(self, admin_headers):
        """Yesterday summary returns data for single date."""
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        response = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?date={yesterday}",
            headers=admin_headers
        )
        assert response.status_code == 200, f"Yesterday summary failed: {response.text}"
        
        data = response.json()
        
        # Check required fields
        assert "date" in data, "Missing date field"
        assert "dateRange" in data, "Missing dateRange field"
        assert "tasks" in data, "Missing tasks array"
        assert "stores" in data, "Missing stores array"
        assert "stats" in data, "Missing stats object"
        
        # Single date should have dateRange=False
        assert data["dateRange"] == False, "Single date should have dateRange=False"
        
        print(f"PASS: Yesterday summary for {yesterday}: {len(data['stores'])} stores, {len(data['tasks'])} tasks")

    def test_yesterday_summary_date_range(self, admin_headers):
        """Yesterday summary works with date range."""
        end_date = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        
        response = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date={start_date}&end_date={end_date}",
            headers=admin_headers
        )
        assert response.status_code == 200, f"Date range summary failed: {response.text}"
        
        data = response.json()
        
        # Range should have dateRange=True
        assert data["dateRange"] == True, "Date range should have dateRange=True"
        assert "startDate" in data, "Missing startDate"
        assert "endDate" in data, "Missing endDate"
        assert "totalDays" in data, "Missing totalDays"
        
        # Verify date range
        assert data["startDate"] == start_date
        assert data["endDate"] == end_date
        assert data["totalDays"] == 7
        
        print(f"PASS: Date range summary: {start_date} to {end_date}, {data['totalDays']} days")

    def test_yesterday_summary_store_structure(self, admin_headers):
        """Store entries have correct structure."""
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        response = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?date={yesterday}",
            headers=admin_headers
        )
        assert response.status_code == 200
        
        data = response.json()
        
        if data["stores"]:
            store = data["stores"][0]
            required_fields = ["storeId", "storeName", "retailHeadId", "retailHeadName", "tasks", "mobileAudit"]
            for field in required_fields:
                assert field in store, f"Store missing {field}"
            
            # Check task structure
            if store["tasks"]:
                task = store["tasks"][0]
                assert "taskId" in task, "Task missing taskId"
                assert "taskTitle" in task, "Task missing taskTitle"
                assert "isGreen" in task, "Task missing isGreen"
            
            print(f"PASS: Store structure valid: {store['storeName']} with {len(store['tasks'])} tasks")

    def test_yesterday_summary_stats_structure(self, admin_headers):
        """Stats object has correct structure."""
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        response = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?date={yesterday}",
            headers=admin_headers
        )
        assert response.status_code == 200
        
        data = response.json()
        stats = data["stats"]
        
        required_fields = ["totalStores", "totalTasks", "completedTasks", "totalPossible", "completionRate"]
        for field in required_fields:
            assert field in stats, f"Stats missing {field}"
        
        # Verify completion rate is percentage
        assert 0 <= stats["completionRate"] <= 100, "Completion rate should be 0-100"
        
        print(f"PASS: Stats valid - {stats['completedTasks']}/{stats['totalPossible']} tasks, {stats['completionRate']}% completion")


class TestPowerUserYesterdaySummary:
    """Test power user access to yesterday-summary."""

    def test_power_user_yesterday_summary(self, power_headers):
        """Power user can access yesterday-summary."""
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        response = requests.get(
            f"{BASE_URL}/api/power/yesterday-summary?date={yesterday}",
            headers=power_headers
        )
        assert response.status_code == 200, f"Power user summary failed: {response.text}"
        
        data = response.json()
        assert "stores" in data, "Missing stores"
        assert "tasks" in data, "Missing tasks"
        
        print(f"PASS: Power user yesterday-summary: {len(data['stores'])} stores")


class TestAdminAnalyticsEndpoints:
    """Test admin analytics endpoints (used by TanStack Query)."""

    def test_admin_analytics_overview(self, admin_headers):
        """Admin analytics returns overview stats."""
        response = requests.get(f"{BASE_URL}/api/admin/analytics", headers=admin_headers)
        assert response.status_code == 200, f"Analytics failed: {response.text}"
        
        data = response.json()
        required_fields = ["totalUsers", "totalStores", "totalTasks", "totalSubmissions"]
        for field in required_fields:
            assert field in data, f"Analytics missing {field}"
        
        print(f"PASS: Admin analytics - {data['totalUsers']} users, {data['totalStores']} stores, {data['totalTasks']} tasks")

    def test_admin_attendance_analytics(self, admin_headers):
        """Attendance analytics endpoint works."""
        response = requests.get(f"{BASE_URL}/api/admin/attendance-analytics", headers=admin_headers)
        assert response.status_code == 200, f"Attendance analytics failed: {response.text}"
        
        data = response.json()
        # Should return attendance data structure
        assert isinstance(data, dict), "Should return dict"
        print(f"PASS: Attendance analytics returned data")

    def test_admin_promoter_dashboard(self, admin_headers):
        """Promoter dashboard endpoint works."""
        response = requests.get(f"{BASE_URL}/api/admin/promoter-dashboard", headers=admin_headers)
        assert response.status_code == 200, f"Promoter dashboard failed: {response.text}"
        
        data = response.json()
        assert "totalPromoters" in data or "promoters" in data or isinstance(data, dict)
        print(f"PASS: Promoter dashboard returned data")


class TestHealthAndBasics:
    """Basic health checks."""

    def test_health_endpoint(self):
        """Health endpoint returns OK."""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("status") == "healthy"
        print(f"PASS: Health check - status={data['status']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
