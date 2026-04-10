"""
Test Code Quality Refactoring - Iteration 24
Tests for:
1. Excel export endpoints using excel_helpers.py
2. Admin export-report endpoint
3. Failed audits export endpoint
4. Template download endpoints (users, stores)
5. Stores full export endpoint
6. Incentive rules export endpoint
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin authentication token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Admin authentication failed")


@pytest.fixture(scope="module")
def head_token():
    """Get head authentication token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Head authentication failed")


@pytest.fixture(scope="module")
def manager_token():
    """Get manager authentication token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Manager authentication failed")


class TestHealthAndAuth:
    """Basic health and authentication tests."""
    
    def test_health_endpoint(self):
        """Test API health endpoint."""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"] == "connected"
        print("✓ Health endpoint working")
    
    def test_admin_login(self, admin_token):
        """Test admin login returns valid token."""
        assert admin_token is not None
        assert len(admin_token) > 0
        print("✓ Admin login successful")
    
    def test_head_login(self, head_token):
        """Test head login returns valid token."""
        assert head_token is not None
        assert len(head_token) > 0
        print("✓ Head login successful")
    
    def test_manager_login(self, manager_token):
        """Test manager login returns valid token."""
        assert manager_token is not None
        assert len(manager_token) > 0
        print("✓ Manager login successful")


class TestExcelExportEndpoints:
    """Test Excel export endpoints using excel_helpers.py."""
    
    def test_export_report_returns_xlsx(self, admin_token):
        """Test /api/admin/export-report returns valid Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/export-report", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Check content type is Excel
        content_type = response.headers.get("Content-Type", "")
        assert "spreadsheetml" in content_type or "excel" in content_type.lower(), f"Expected Excel content type, got {content_type}"
        
        # Check content disposition has xlsx filename
        content_disp = response.headers.get("Content-Disposition", "")
        assert ".xlsx" in content_disp, f"Expected xlsx in Content-Disposition, got {content_disp}"
        
        # Check file has content
        assert len(response.content) > 0, "Excel file is empty"
        
        # Check Excel magic bytes (PK for zip-based xlsx)
        assert response.content[:2] == b'PK', "File doesn't have Excel magic bytes"
        
        print("✓ Export report returns valid Excel file")
    
    def test_failed_audits_export_returns_xlsx(self, admin_token):
        """Test /api/admin/failed-audits/export returns valid Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits/export", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        content_type = response.headers.get("Content-Type", "")
        assert "spreadsheetml" in content_type or "excel" in content_type.lower(), f"Expected Excel content type, got {content_type}"
        
        assert len(response.content) > 0, "Excel file is empty"
        assert response.content[:2] == b'PK', "File doesn't have Excel magic bytes"
        
        print("✓ Failed audits export returns valid Excel file")
    
    def test_download_template_users(self, admin_token):
        """Test /api/admin/download-template/users returns valid Excel template."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/users", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        content_type = response.headers.get("Content-Type", "")
        assert "spreadsheetml" in content_type or "excel" in content_type.lower(), f"Expected Excel content type, got {content_type}"
        
        content_disp = response.headers.get("Content-Disposition", "")
        assert "users_template.xlsx" in content_disp, f"Expected users_template.xlsx, got {content_disp}"
        
        assert len(response.content) > 0, "Template file is empty"
        assert response.content[:2] == b'PK', "File doesn't have Excel magic bytes"
        
        print("✓ Users template download works")
    
    def test_download_template_stores(self, admin_token):
        """Test /api/admin/download-template/stores returns valid Excel template."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/stores", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        content_type = response.headers.get("Content-Type", "")
        assert "spreadsheetml" in content_type or "excel" in content_type.lower(), f"Expected Excel content type, got {content_type}"
        
        content_disp = response.headers.get("Content-Disposition", "")
        assert "stores_template.xlsx" in content_disp, f"Expected stores_template.xlsx, got {content_disp}"
        
        assert len(response.content) > 0, "Template file is empty"
        assert response.content[:2] == b'PK', "File doesn't have Excel magic bytes"
        
        print("✓ Stores template download works")
    
    def test_export_stores_full(self, admin_token):
        """Test /api/admin/export-stores-full returns valid Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/export-stores-full", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        content_type = response.headers.get("Content-Type", "")
        assert "spreadsheetml" in content_type or "excel" in content_type.lower(), f"Expected Excel content type, got {content_type}"
        
        content_disp = response.headers.get("Content-Disposition", "")
        assert "stores_current_data" in content_disp, f"Expected stores_current_data in filename, got {content_disp}"
        assert ".xlsx" in content_disp, f"Expected xlsx extension, got {content_disp}"
        
        assert len(response.content) > 0, "Excel file is empty"
        assert response.content[:2] == b'PK', "File doesn't have Excel magic bytes"
        
        print("✓ Stores full export works")
    
    def test_export_incentive_rules(self, admin_token):
        """Test /api/admin/export-incentive-rules returns valid Excel file."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/export-incentive-rules", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        content_type = response.headers.get("Content-Type", "")
        assert "spreadsheetml" in content_type or "excel" in content_type.lower(), f"Expected Excel content type, got {content_type}"
        
        assert len(response.content) > 0, "Excel file is empty"
        assert response.content[:2] == b'PK', "File doesn't have Excel magic bytes"
        
        print("✓ Incentive rules export works")


class TestAdminAnalyticsEndpoints:
    """Test admin analytics endpoints that use refactored components."""
    
    def test_admin_analytics_endpoint(self, admin_token):
        """Test /api/admin/analytics returns valid data."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/analytics", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Check for expected keys that SystemOverviewCards uses
        assert "totalUsers" in data, "Missing totalUsers in analytics"
        assert "totalStores" in data, "Missing totalStores in analytics"
        assert "totalTasks" in data, "Missing totalTasks in analytics"
        assert "totalSubmissions" in data, "Missing totalSubmissions in analytics"
        
        print(f"✓ Admin analytics: {data['totalUsers']} users, {data['totalStores']} stores, {data['totalTasks']} tasks, {data['totalSubmissions']} submissions")
    
    def test_yesterday_summary_single_date(self, admin_token):
        """Test /api/admin/yesterday-summary with single date mode."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/yesterday-summary?date=2026-01-14", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "date" in data or "stores" in data, "Missing expected fields in yesterday summary"
        
        print("✓ Yesterday summary (single date) works")
    
    def test_yesterday_summary_date_range(self, admin_token):
        """Test /api/admin/yesterday-summary with date range mode."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date=2026-01-07&end_date=2026-01-14",
            headers=headers
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Date range mode should have dateRange flag
        if "dateRange" in data:
            assert data["dateRange"] == True, "Expected dateRange to be True"
        
        print("✓ Yesterday summary (date range) works")


class TestHeadDashboardEndpoints:
    """Test head dashboard endpoints for FailedAuditResolutions component."""
    
    def test_head_failed_audits(self, head_token):
        """Test /api/head/failed-audits endpoint."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/failed-audits", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "failedAudits" in data, "Missing failedAudits in response"
        
        print(f"✓ Head failed audits: {len(data['failedAudits'])} audits")
    
    def test_head_failed_audits_stats(self, head_token):
        """Test /api/head/failed-audits/stats endpoint."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/failed-audits/stats", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Check for expected stats keys
        expected_keys = ["pending", "awaitingReview", "resolved", "totalUnresolved"]
        for key in expected_keys:
            assert key in data, f"Missing {key} in failed audits stats"
        
        print(f"✓ Head failed audits stats: pending={data['pending']}, awaitingReview={data['awaitingReview']}, resolved={data['resolved']}")


class TestManagerDashboardEndpoints:
    """Test manager dashboard endpoints for PromoterAttendance component."""
    
    def test_manager_store_promoters(self, manager_token):
        """Test /api/manager/store-promoters endpoint."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/store-promoters", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "promoters" in data, "Missing promoters in response"
        
        print(f"✓ Manager store promoters: {len(data['promoters'])} promoters")
    
    def test_brands_endpoint(self, manager_token):
        """Test /api/brands endpoint used by PromoterAttendance."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/brands", headers=headers)
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list of brands"
        
        print(f"✓ Brands endpoint: {len(data)} brands")


class TestRoleBasedAccess:
    """Test role-based access control for admin endpoints."""
    
    def test_manager_cannot_access_admin_export(self, manager_token):
        """Test manager cannot access admin export endpoints."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/export-report", headers=headers)
        
        assert response.status_code == 403, f"Expected 403 for manager accessing admin endpoint, got {response.status_code}"
        print("✓ Manager correctly denied access to admin export")
    
    def test_head_cannot_access_admin_templates(self, head_token):
        """Test head cannot access admin template downloads."""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/download-template/users", headers=headers)
        
        assert response.status_code == 403, f"Expected 403 for head accessing admin endpoint, got {response.status_code}"
        print("✓ Head correctly denied access to admin templates")
    
    def test_unauthenticated_cannot_access_exports(self):
        """Test unauthenticated requests are blocked."""
        response = requests.get(f"{BASE_URL}/api/admin/export-report")
        
        assert response.status_code in [401, 403], f"Expected 401/403 for unauthenticated request, got {response.status_code}"
        print("✓ Unauthenticated requests correctly blocked")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
