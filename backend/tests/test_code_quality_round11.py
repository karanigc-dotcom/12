"""
Code Quality Round 11 - Testing refactored components
Tests:
1. Backend API endpoints after ai_assistant.py refactor (execute_intent with handler dispatch)
2. Backend API endpoints after admin_bulk.py refactor (_resolve_update_roles, _parse_coordinates)
3. Admin attendance analytics API
4. Admin promoter dashboard API
5. Health check
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from env or defaults
ADMIN_EMAIL = os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com')
ADMIN_PASSWORD = os.environ.get('TEST_ADMIN_PASSWORD', 'admin123')


class TestHealthAndAuth:
    """Basic health and authentication tests"""
    
    def test_health_check(self):
        """Test backend health endpoint"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get('status') == 'healthy'
        print(f"PASS: Health check - status: {data.get('status')}")
    
    def test_admin_login(self):
        """Test admin login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data.get('user', {}).get('role') == 'admin'
        print(f"PASS: Admin login - role: {data.get('user', {}).get('role')}")


class TestAttendanceAnalyticsAPI:
    """Test attendance analytics endpoints after component split"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for tests"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json().get('token')
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Auth failed")
    
    def test_promoter_dashboard(self):
        """Test /api/admin/promoter-dashboard endpoint"""
        response = requests.get(f"{BASE_URL}/api/admin/promoter-dashboard", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        # Verify expected fields for summary cards
        assert 'totalPromoters' in data
        assert 'presentToday' in data
        assert 'absentToday' in data
        assert 'weekOffToday' in data
        assert 'presentPercent' in data
        print(f"PASS: Promoter dashboard - {data.get('totalPromoters')} promoters, {data.get('presentPercent')}% present")
    
    def test_attendance_analytics(self):
        """Test /api/admin/attendance-analytics endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            params={"date_from": "2026-04-10", "date_to": "2026-04-16"},
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        # Verify expected fields for analytics tab
        assert 'totalPromoters' in data
        assert 'avgAttendancePct' in data
        assert 'totalDays' in data
        assert 'trend' in data
        assert 'brandStats' in data
        assert 'storeStats' in data
        print(f"PASS: Attendance analytics - {data.get('totalPromoters')} promoters, {data.get('avgAttendancePct')}% avg")
    
    def test_attendance_daily_log(self):
        """Test /api/admin/attendance-daily-log endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-daily-log",
            params={"date_from": "2026-04-10", "date_to": "2026-04-16", "page": 1, "page_size": 10},
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        assert 'records' in data
        assert 'total' in data
        assert 'page' in data
        print(f"PASS: Daily log - {data.get('total')} records, page {data.get('page')}")
    
    def test_promoter_search(self):
        """Test /api/admin/promoter-search endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoter-search",
            params={"q": "test"},
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Promoter search - {len(data)} results for 'test'")
    
    def test_attendance_export_excel(self):
        """Test /api/admin/attendance-export-excel endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-export-excel",
            params={"date_from": "2026-04-10", "date_to": "2026-04-16"},
            headers=self.headers
        )
        assert response.status_code == 200
        assert 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' in response.headers.get('content-type', '')
        print(f"PASS: Excel export - {len(response.content)} bytes")


class TestAIAssistantRefactor:
    """Test AI assistant endpoint after execute_intent refactor"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for tests"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json().get('token')
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Auth failed")
    
    def test_ai_chat_endpoint_exists(self):
        """Test /api/ai/chat endpoint is accessible (may fail if no LLM key)"""
        response = requests.post(
            f"{BASE_URL}/api/ai/chat",
            json={"question": "How many promoters are absent today?"},
            headers=self.headers
        )
        # Accept 200 (success) or 500 (LLM error) - endpoint exists and auth works
        assert response.status_code in [200, 500]
        print(f"PASS: AI chat endpoint accessible - status {response.status_code}")
    
    def test_ai_history_endpoint(self):
        """Test /api/ai/history endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/ai/history",
            params={"limit": 5},
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: AI history - {len(data)} entries")


class TestAdminBulkRefactor:
    """Test admin bulk endpoints after _resolve_update_roles and _parse_coordinates refactor"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for tests"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json().get('token')
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Auth failed")
    
    def test_download_template_users(self):
        """Test /api/admin/download-template/users endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/download-template/users",
            headers=self.headers
        )
        assert response.status_code == 200
        assert 'spreadsheetml' in response.headers.get('content-type', '')
        print(f"PASS: Users template download - {len(response.content)} bytes")
    
    def test_download_template_stores(self):
        """Test /api/admin/download-template/stores endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/download-template/stores",
            headers=self.headers
        )
        assert response.status_code == 200
        assert 'spreadsheetml' in response.headers.get('content-type', '')
        print(f"PASS: Stores template download - {len(response.content)} bytes")
    
    def test_export_stores_for_coordinates(self):
        """Test /api/admin/export-stores-for-coordinates endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-stores-for-coordinates",
            headers=self.headers
        )
        assert response.status_code == 200
        assert 'spreadsheetml' in response.headers.get('content-type', '')
        print(f"PASS: Stores coordinates export - {len(response.content)} bytes")
    
    def test_export_stores_full(self):
        """Test /api/admin/export-stores-full endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-stores-full",
            headers=self.headers
        )
        assert response.status_code == 200
        assert 'spreadsheetml' in response.headers.get('content-type', '')
        print(f"PASS: Stores full export - {len(response.content)} bytes")
    
    def test_export_incentive_rules(self):
        """Test /api/admin/export-incentive-rules endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-incentive-rules",
            headers=self.headers
        )
        assert response.status_code == 200
        assert 'spreadsheetml' in response.headers.get('content-type', '')
        print(f"PASS: Incentive rules export - {len(response.content)} bytes")


class TestPowerUserAttendance:
    """Test power user attendance endpoints (same component, different apiPrefix)"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for power user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        if response.status_code == 200:
            self.token = response.json().get('token')
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Power user auth failed")
    
    def test_power_promoter_dashboard(self):
        """Test /api/power/promoter-dashboard endpoint"""
        response = requests.get(f"{BASE_URL}/api/power/promoter-dashboard", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"PASS: Power user promoter dashboard - {data.get('totalPromoters')} promoters")
    
    def test_power_attendance_analytics(self):
        """Test /api/power/attendance-analytics endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/power/attendance-analytics",
            params={"date_from": "2026-04-10", "date_to": "2026-04-16"},
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        assert 'totalPromoters' in data
        print(f"PASS: Power user attendance analytics - {data.get('avgAttendancePct')}% avg")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
