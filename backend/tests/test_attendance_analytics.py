"""
Test suite for Attendance Analytics Module (iteration 40)
Tests the new AttendanceAnalytics endpoints for Admin and Power User roles.
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from environment or test_credentials.md
ADMIN_EMAIL = os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com')
ADMIN_PASSWORD = os.environ.get('TEST_ADMIN_PASSWORD', 'admin123')
POWER_EMAIL = os.environ.get('TEST_POWER_EMAIL', 'power@retailflow.com')
POWER_PASSWORD = os.environ.get('TEST_POWER_PASSWORD', 'power123')


class TestAttendanceAnalyticsAdmin:
    """Test Attendance Analytics endpoints for Admin role"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin and get token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        self.token = response.json().get("token")
        self.headers = {"Authorization": f"Bearer {self.token}"}
        
        # Get today's date for testing
        self.today = datetime.now().strftime('%Y-%m-%d')
        self.yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        self.last_week = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    
    def test_admin_attendance_analytics_endpoint(self):
        """Test /api/admin/attendance-analytics returns correct data structure"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify required fields in response
        assert "totalPromoters" in data, "Missing totalPromoters"
        assert "avgAttendancePct" in data, "Missing avgAttendancePct"
        assert "totalDays" in data, "Missing totalDays"
        assert "totalPresent" in data, "Missing totalPresent"
        assert "brands" in data, "Missing brands"
        assert "stores" in data, "Missing stores"
        assert "trend" in data, "Missing trend"
        assert "brandStats" in data, "Missing brandStats"
        assert "storeStats" in data, "Missing storeStats"
        
        # Verify data types
        assert isinstance(data["totalPromoters"], int)
        assert isinstance(data["avgAttendancePct"], (int, float))
        assert isinstance(data["brands"], list)
        assert isinstance(data["stores"], list)
        print(f"PASS: Admin attendance analytics - {data['totalPromoters']} promoters, {data['avgAttendancePct']}% avg attendance")
    
    def test_admin_attendance_analytics_with_date_range(self):
        """Test analytics with date range filter"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers=self.headers,
            params={"date_from": self.last_week, "date_to": self.today}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert data["dateFrom"] == self.last_week
        assert data["dateTo"] == self.today
        print(f"PASS: Admin analytics with date range - {data['totalDays']} days")
    
    def test_admin_attendance_daily_log(self):
        """Test /api/admin/attendance-daily-log returns paginated data"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-daily-log",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today, "page": 1, "page_size": 50}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify pagination structure
        assert "records" in data, "Missing records"
        assert "total" in data, "Missing total"
        assert "page" in data, "Missing page"
        assert "pageSize" in data, "Missing pageSize"
        assert "totalPages" in data, "Missing totalPages"
        
        assert isinstance(data["records"], list)
        assert data["page"] == 1
        print(f"PASS: Admin daily log - {data['total']} records, page {data['page']}/{data['totalPages']}")
    
    def test_admin_attendance_daily_log_with_status_filter(self):
        """Test daily log with status filter (present/absent/weekoff)"""
        for status in ["present", "absent", "weekoff"]:
            response = requests.get(
                f"{BASE_URL}/api/admin/attendance-daily-log",
                headers=self.headers,
                params={"date_from": self.last_week, "date_to": self.today, "status": status}
            )
            assert response.status_code == 200, f"Failed for status={status}: {response.text}"
            data = response.json()
            print(f"PASS: Admin daily log with status={status} - {data['total']} records")
    
    def test_admin_promoter_search(self):
        """Test /api/admin/promoter-search returns promoter results"""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoter-search",
            headers=self.headers,
            params={"q": "a"}  # Search for names containing 'a'
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert isinstance(data, list)
        if len(data) > 0:
            # Verify promoter result structure
            assert "id" in data[0], "Missing id in promoter result"
            assert "name" in data[0], "Missing name in promoter result"
            assert "brand" in data[0], "Missing brand in promoter result"
            assert "storeName" in data[0], "Missing storeName in promoter result"
        print(f"PASS: Admin promoter search - {len(data)} results")
    
    def test_admin_attendance_export_excel(self):
        """Test /api/admin/attendance-export-excel returns Excel file"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-export-excel",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        
        # Verify it's an Excel file
        content_type = response.headers.get("content-type", "")
        assert "spreadsheet" in content_type or "application/vnd" in content_type, f"Wrong content type: {content_type}"
        
        # Verify content disposition header
        content_disp = response.headers.get("content-disposition", "")
        assert "attachment" in content_disp, "Missing attachment header"
        assert ".xlsx" in content_disp, "Missing .xlsx in filename"
        print(f"PASS: Admin Excel export - file size {len(response.content)} bytes")
    
    def test_admin_promoter_dashboard(self):
        """Test existing promoter dashboard endpoint still works"""
        response = requests.get(
            f"{BASE_URL}/api/admin/promoter-dashboard",
            headers=self.headers
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify Today tab data structure
        assert "totalPromoters" in data
        assert "presentToday" in data
        assert "absentToday" in data
        assert "weekOffToday" in data
        assert "presentPercent" in data
        assert "absentPercent" in data
        assert "brands" in data
        assert "brandStats" in data
        print(f"PASS: Admin promoter dashboard - {data['totalPromoters']} total, {data['presentToday']} present")


class TestAttendanceAnalyticsPowerUser:
    """Test Attendance Analytics endpoints for Power User role"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as power user and get token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": POWER_EMAIL,
            "password": POWER_PASSWORD
        })
        assert response.status_code == 200, f"Power user login failed: {response.text}"
        self.token = response.json().get("token")
        self.headers = {"Authorization": f"Bearer {self.token}"}
        
        self.today = datetime.now().strftime('%Y-%m-%d')
        self.last_week = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    
    def test_power_attendance_analytics_endpoint(self):
        """Test /api/power/attendance-analytics returns correct data structure"""
        response = requests.get(
            f"{BASE_URL}/api/power/attendance-analytics",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify required fields
        assert "totalPromoters" in data
        assert "avgAttendancePct" in data
        assert "brands" in data
        assert "stores" in data
        assert "trend" in data
        assert "brandStats" in data
        assert "storeStats" in data
        print(f"PASS: Power user attendance analytics - {data['totalPromoters']} promoters")
    
    def test_power_attendance_daily_log(self):
        """Test /api/power/attendance-daily-log returns paginated data"""
        response = requests.get(
            f"{BASE_URL}/api/power/attendance-daily-log",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "records" in data
        assert "total" in data
        assert "page" in data
        assert "totalPages" in data
        print(f"PASS: Power user daily log - {data['total']} records")
    
    def test_power_promoter_search(self):
        """Test /api/power/promoter-search returns results"""
        response = requests.get(
            f"{BASE_URL}/api/power/promoter-search",
            headers=self.headers,
            params={"q": "a"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Power user promoter search - {len(data)} results")
    
    def test_power_attendance_export_excel(self):
        """Test /api/power/attendance-export-excel returns Excel file"""
        response = requests.get(
            f"{BASE_URL}/api/power/attendance-export-excel",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        
        content_type = response.headers.get("content-type", "")
        assert "spreadsheet" in content_type or "application/vnd" in content_type
        print(f"PASS: Power user Excel export - file size {len(response.content)} bytes")
    
    def test_power_promoter_dashboard(self):
        """Test power user promoter dashboard endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/power/promoter-dashboard",
            headers=self.headers
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "totalPromoters" in data
        assert "presentToday" in data
        print(f"PASS: Power user promoter dashboard - {data['totalPromoters']} total")


class TestAttendanceAnalyticsPromoterDrilldown:
    """Test promoter drilldown and store view endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin and get token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200
        self.token = response.json().get("token")
        self.headers = {"Authorization": f"Bearer {self.token}"}
        
        self.today = datetime.now().strftime('%Y-%m-%d')
        self.last_week = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    
    def test_admin_promoter_drilldown_with_valid_id(self):
        """Test promoter drilldown with a valid promoter ID"""
        # First get a promoter ID from search
        search_response = requests.get(
            f"{BASE_URL}/api/admin/promoter-search",
            headers=self.headers,
            params={"q": ""}  # Get all promoters
        )
        assert search_response.status_code == 200
        promoters = search_response.json()
        
        if len(promoters) > 0:
            promoter_id = promoters[0]["id"]
            response = requests.get(
                f"{BASE_URL}/api/admin/attendance-promoter/{promoter_id}",
                headers=self.headers,
                params={"date_from": self.last_week, "date_to": self.today}
            )
            assert response.status_code == 200, f"Failed: {response.text}"
            data = response.json()
            
            # Verify drilldown structure
            assert "promoter" in data
            assert "calendar" in data
            assert "presentDays" in data
            assert "absentDays" in data
            assert "weekOffDays" in data
            assert "attendancePct" in data
            print(f"PASS: Promoter drilldown - {data['presentDays']} present, {data['absentDays']} absent, {data['attendancePct']}%")
        else:
            print("SKIP: No promoters found for drilldown test")
    
    def test_admin_promoter_drilldown_invalid_id(self):
        """Test promoter drilldown with invalid ID returns 404"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-promoter/invalid-id-12345",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("PASS: Promoter drilldown with invalid ID returns 404")
    
    def test_admin_store_view(self):
        """Test store attendance view endpoint"""
        # First get a store ID from analytics
        analytics_response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert analytics_response.status_code == 200
        analytics = analytics_response.json()
        
        if len(analytics.get("stores", [])) > 0:
            store_id = analytics["stores"][0]["storeId"]
            response = requests.get(
                f"{BASE_URL}/api/admin/attendance-store/{store_id}",
                headers=self.headers,
                params={"date_from": self.last_week, "date_to": self.today}
            )
            assert response.status_code == 200, f"Failed: {response.text}"
            data = response.json()
            
            # Verify store view structure
            assert "store" in data
            assert "dates" in data
            assert "promoters" in data
            assert "dailySummary" in data
            assert "totalPromoters" in data
            print(f"PASS: Store view - {data['totalPromoters']} promoters, {len(data['dates'])} dates")
        else:
            print("SKIP: No stores found for store view test")


class TestAttendanceAnalyticsFilters:
    """Test filter functionality for analytics endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as admin"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200
        self.token = response.json().get("token")
        self.headers = {"Authorization": f"Bearer {self.token}"}
        
        self.today = datetime.now().strftime('%Y-%m-%d')
        self.last_30_days = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
    
    def test_analytics_with_brand_filter(self):
        """Test analytics with brand filter"""
        # First get available brands
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200
        brands = response.json().get("brands", [])
        
        if len(brands) > 0:
            brand = brands[0]
            filtered_response = requests.get(
                f"{BASE_URL}/api/admin/attendance-analytics",
                headers=self.headers,
                params={"date_from": self.today, "date_to": self.today, "brand": brand}
            )
            assert filtered_response.status_code == 200
            print(f"PASS: Analytics with brand filter '{brand}'")
        else:
            print("SKIP: No brands available for filter test")
    
    def test_analytics_with_store_filter(self):
        """Test analytics with store filter"""
        response = requests.get(
            f"{BASE_URL}/api/admin/attendance-analytics",
            headers=self.headers,
            params={"date_from": self.today, "date_to": self.today}
        )
        assert response.status_code == 200
        stores = response.json().get("stores", [])
        
        if len(stores) > 0:
            store_id = stores[0]["storeId"]
            filtered_response = requests.get(
                f"{BASE_URL}/api/admin/attendance-analytics",
                headers=self.headers,
                params={"date_from": self.today, "date_to": self.today, "store_id": store_id}
            )
            assert filtered_response.status_code == 200
            print(f"PASS: Analytics with store filter '{store_id}'")
        else:
            print("SKIP: No stores available for filter test")
    
    def test_daily_log_pagination(self):
        """Test daily log pagination works correctly"""
        # Get first page
        response1 = requests.get(
            f"{BASE_URL}/api/admin/attendance-daily-log",
            headers=self.headers,
            params={"date_from": self.last_30_days, "date_to": self.today, "page": 1, "page_size": 10}
        )
        assert response1.status_code == 200
        data1 = response1.json()
        
        if data1["totalPages"] > 1:
            # Get second page
            response2 = requests.get(
                f"{BASE_URL}/api/admin/attendance-daily-log",
                headers=self.headers,
                params={"date_from": self.last_30_days, "date_to": self.today, "page": 2, "page_size": 10}
            )
            assert response2.status_code == 200
            data2 = response2.json()
            assert data2["page"] == 2
            print(f"PASS: Daily log pagination - page 1 and 2 retrieved")
        else:
            print(f"PASS: Daily log pagination - only 1 page ({data1['total']} records)")


class TestHealthAndAuth:
    """Basic health and auth tests"""
    
    def test_health_check(self):
        """Test health endpoint"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        print("PASS: Health check")
    
    def test_admin_login(self):
        """Test admin login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data.get("user", {}).get("role") == "admin"
        print("PASS: Admin login")
    
    def test_power_user_login(self):
        """Test power user login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": POWER_EMAIL,
            "password": POWER_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data.get("user", {}).get("role") == "power_user"
        print("PASS: Power user login")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
