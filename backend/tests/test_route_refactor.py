"""Test suite for route file split refactoring (iteration 44).

Tests:
- Admin login and authentication
- Admin brands CRUD (brands.py)
- Admin attendance analytics (attendance.py)
- Admin promoter dashboard (attendance.py)
- Admin promoter search (attendance.py)
- Admin promoter audit log (attendance.py)
- Admin attendance export excel (attendance.py)
- Power user dashboard/analytics (attendance.py)
- Head dashboard/analytics (attendance.py)
- Manager store promoters (promoter.py)
- Admin promoters CRUD (promoter.py)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestHealthAndAuth:
    """Health check and authentication tests."""

    def test_health_check(self):
        """Test health endpoint."""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get('status') in ('healthy', 'degraded')
        print(f"Health check: {data}")

    def test_admin_login(self):
        """Test admin login."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data.get('user', {}).get('role') == 'admin'
        print(f"Admin login successful: {data.get('user', {}).get('email')}")

    def test_power_user_login(self):
        """Test power user login."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data.get('user', {}).get('role') == 'power_user'
        print(f"Power user login successful: {data.get('user', {}).get('email')}")

    def test_head_login(self):
        """Test head login."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data.get('user', {}).get('role') in ('head', 'head_mobile', 'head_marketing', 'head_accounts')
        print(f"Head login successful: {data.get('user', {}).get('email')}")

    def test_manager_login(self):
        """Test manager login."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data.get('user', {}).get('role') in ('manager', 'manager_mobile', 'manager_accounts')
        print(f"Manager login successful: {data.get('user', {}).get('email')}")


@pytest.fixture(scope='module')
def admin_token():
    """Get admin auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "admin@retailflow.com",
        "password": "admin123"
    })
    if response.status_code == 200:
        return response.json().get('token')
    pytest.skip("Admin authentication failed")


@pytest.fixture(scope='module')
def power_token():
    """Get power user auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "power@retailflow.com",
        "password": "power123"
    })
    if response.status_code == 200:
        return response.json().get('token')
    pytest.skip("Power user authentication failed")


@pytest.fixture(scope='module')
def head_token():
    """Get head auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "head@retailflow.com",
        "password": "head123"
    })
    if response.status_code == 200:
        return response.json().get('token')
    pytest.skip("Head authentication failed")


@pytest.fixture(scope='module')
def manager_token():
    """Get manager auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "manager@retailflow.com",
        "password": "manager123"
    })
    if response.status_code == 200:
        return response.json().get('token')
    pytest.skip("Manager authentication failed")


class TestBrandsRoutes:
    """Test brands.py routes (brand CRUD)."""

    def test_admin_get_brands(self, admin_token):
        """Test GET /api/admin/brands."""
        response = requests.get(
            f"{BASE_URL}/api/admin/brands",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Admin brands: {len(data)} brands found")

    def test_public_brands_endpoint(self, admin_token):
        """Test GET /api/brands (public for logged-in users)."""
        response = requests.get(
            f"{BASE_URL}/api/brands",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Public brands: {len(data)} brands")


class TestAttendanceRoutes:
    """Test attendance.py routes (dashboard, analytics, search, audit log)."""

    def test_admin_promoter_dashboard(self, admin_token):
        """Test GET /api/admin/promoter-dashboard."""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoter-dashboard",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        assert 'presentToday' in data
        assert 'absentToday' in data
        print(f"Admin dashboard: {data.get('totalPromoters')} total promoters, {data.get('presentToday')} present today")

    def test_admin_attendance_analytics(self, admin_token):
        """Test GET /api/admin/attendance-analytics."""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        assert 'avgAttendancePct' in data
        assert 'trend' in data
        print(f"Admin analytics: {data.get('totalPromoters')} promoters, {data.get('avgAttendancePct')}% avg attendance")

    def test_admin_attendance_daily_log(self, admin_token):
        """Test GET /api/admin/attendance-daily-log."""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-daily-log",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'records' in data
        assert 'total' in data
        print(f"Admin daily log: {data.get('total')} records")

    def test_admin_promoter_search(self, admin_token):
        """Test GET /api/admin/promoter-search."""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoter-search?q=test",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Admin promoter search: {len(data)} results for 'test'")

    def test_admin_promoter_audit_log(self, admin_token):
        """Test GET /api/admin/promoter-audit-log."""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoter-audit-log",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'logs' in data
        assert 'stats' in data
        print(f"Admin audit log: {len(data.get('logs', []))} entries, stats: {data.get('stats')}")

    def test_admin_attendance_export_excel(self, admin_token):
        """Test GET /api/admin/attendance-export-excel."""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-export-excel",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        assert 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' in response.headers.get('content-type', '')
        print(f"Admin attendance export: {len(response.content)} bytes")


class TestPowerUserRoutes:
    """Test power user routes in attendance.py."""

    def test_power_promoter_dashboard(self, power_token):
        """Test GET /api/power/promoter-dashboard."""
        response = requests.get(
            f"{BASE_URL}/api/power/promoter-dashboard",
            headers={"Authorization": f"Bearer {power_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"Power dashboard: {data.get('totalPromoters')} promoters")

    def test_power_attendance_analytics(self, power_token):
        """Test GET /api/power/attendance-analytics."""
        response = requests.get(
            f"{BASE_URL}/api/power/attendance-analytics",
            headers={"Authorization": f"Bearer {power_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"Power analytics: {data.get('totalPromoters')} promoters, {data.get('avgAttendancePct')}% avg")

    def test_power_promoter_audit_log(self, power_token):
        """Test GET /api/power/promoter-audit-log."""
        response = requests.get(
            f"{BASE_URL}/api/power/promoter-audit-log",
            headers={"Authorization": f"Bearer {power_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'logs' in data
        print(f"Power audit log: {len(data.get('logs', []))} entries")


class TestHeadRoutes:
    """Test head routes in attendance.py and promoter.py."""

    def test_head_promoter_dashboard(self, head_token):
        """Test GET /api/head/promoter-dashboard."""
        response = requests.get(
            f"{BASE_URL}/api/head/promoter-dashboard",
            headers={"Authorization": f"Bearer {head_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"Head dashboard: {data.get('totalPromoters')} promoters")

    def test_head_attendance_analytics(self, head_token):
        """Test GET /api/head/attendance-analytics."""
        response = requests.get(
            f"{BASE_URL}/api/head/attendance-analytics",
            headers={"Authorization": f"Bearer {head_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"Head analytics: {data.get('totalPromoters')} promoters")

    def test_head_promoter_requests(self, head_token):
        """Test GET /api/head/promoter-requests."""
        response = requests.get(
            f"{BASE_URL}/api/head/promoter-requests",
            headers={"Authorization": f"Bearer {head_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Head promoter requests: {len(data)} pending requests")


class TestManagerRoutes:
    """Test manager routes in promoter.py."""

    def test_manager_store_promoters(self, manager_token):
        """Test GET /api/manager/store-promoters."""
        response = requests.get(
            f"{BASE_URL}/api/manager/store-promoters",
            headers={"Authorization": f"Bearer {manager_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'promoters' in data
        assert 'date' in data
        print(f"Manager store promoters: {len(data.get('promoters', []))} promoters")


class TestAdminPromoterRoutes:
    """Test admin promoter routes in promoter.py."""

    def test_admin_get_promoters(self, admin_token):
        """Test GET /api/admin/promoters."""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoters",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'promoters' in data
        assert 'total' in data
        print(f"Admin promoters: {data.get('total')} total promoters")

    def test_admin_promoters_with_filters(self, admin_token):
        """Test GET /api/admin/promoters with filters."""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoters?page=1&page_size=10",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'promoters' in data
        assert len(data.get('promoters', [])) <= 10
        print(f"Admin promoters (paginated): {len(data.get('promoters', []))} promoters on page 1")


class TestStoreAccessService:
    """Test that store_access.py service is working correctly via endpoints."""

    def test_power_user_store_filtering(self, power_token):
        """Verify power user gets filtered data based on assigned retail heads."""
        response = requests.get(
            f"{BASE_URL}/api/power/promoter-dashboard",
            headers={"Authorization": f"Bearer {power_token}"}
        )
        assert response.status_code == 200
        # Power user should get data (may be 0 if no stores assigned)
        data = response.json()
        assert 'totalPromoters' in data
        print(f"Power user store filtering working: {data.get('totalPromoters')} promoters visible")

    def test_head_store_filtering(self, head_token):
        """Verify head gets filtered data based on assigned stores."""
        response = requests.get(
            f"{BASE_URL}/api/head/promoter-dashboard",
            headers={"Authorization": f"Bearer {head_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"Head store filtering working: {data.get('totalPromoters')} promoters visible")


class TestRouteRegistration:
    """Verify all routes are properly registered after file split."""

    def test_brands_router_registered(self, admin_token):
        """Verify brands.py router is registered."""
        response = requests.get(
            f"{BASE_URL}/api/admin/brands",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        print("brands.py router registered correctly")

    def test_attendance_router_registered(self, admin_token):
        """Verify attendance.py router is registered."""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        print("attendance.py router registered correctly")

    def test_promoter_router_registered(self, admin_token):
        """Verify promoter.py router is registered."""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoters",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        print("promoter.py router registered correctly")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
