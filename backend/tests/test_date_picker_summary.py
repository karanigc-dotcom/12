"""
Test date picker and date range filter for Admin Yesterday Summary API.
Features tested:
- GET /api/admin/yesterday-summary with no params (default yesterday)
- GET /api/admin/yesterday-summary?date=YYYY-MM-DD (specific date)
- GET /api/admin/yesterday-summary?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD (date range)
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDatePickerSummary:
    """Test date picker and date range filter for admin summary"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Get admin auth token"""
        login_resp = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": "admin@retailflow.com", "password": "admin123"}
        )
        assert login_resp.status_code == 200, f"Admin login failed: {login_resp.text}"
        self.token = login_resp.json()["token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    # ========== DEFAULT MODE (No params - returns yesterday) ==========
    
    def test_default_returns_yesterday(self):
        """Default request (no params) returns yesterday's date with dateRange=False"""
        resp = requests.get(f"{BASE_URL}/api/admin/yesterday-summary", headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        assert data.get("date") == yesterday, f"Expected {yesterday}, got {data.get('date')}"
        assert data.get("dateRange") == False, "dateRange should be False for single date"
        assert "stores" in data
        assert "tasks" in data
        assert "stats" in data

    def test_default_single_date_structure(self):
        """Default request returns correct single-date response structure"""
        resp = requests.get(f"{BASE_URL}/api/admin/yesterday-summary", headers=self.headers)
        assert resp.status_code == 200
        data = resp.json()
        
        # Top-level keys for single date mode
        assert "date" in data
        assert "dateRange" in data and data["dateRange"] == False
        assert "tasks" in data
        assert "stores" in data
        assert "stats" in data
        
        # Verify task structure in single date mode
        if data["stores"]:
            store = data["stores"][0]
            if store.get("tasks"):
                task = store["tasks"][0]
                assert "taskId" in task
                assert "taskTitle" in task
                assert "submitted" in task
                assert "approved" in task
                assert "isGreen" in task
                assert "status" in task
                # Range-specific fields should NOT be present
                assert "greenDays" not in task
                assert "submittedDays" not in task

    # ========== SPECIFIC DATE MODE ==========

    def test_specific_date_returns_correct_date(self):
        """Specific date param returns that exact date"""
        test_date = "2026-02-14"
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?date={test_date}",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        
        assert data.get("date") == test_date, f"Expected {test_date}, got {data.get('date')}"
        assert data.get("dateRange") == False

    def test_specific_date_different_dates(self):
        """Test multiple specific dates work correctly"""
        dates_to_test = ["2026-02-13", "2026-02-10", "2026-02-01"]
        for test_date in dates_to_test:
            resp = requests.get(
                f"{BASE_URL}/api/admin/yesterday-summary?date={test_date}",
                headers=self.headers
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data.get("date") == test_date

    # ========== DATE RANGE MODE ==========

    def test_date_range_returns_range_data(self):
        """Date range params return range data with dateRange=True"""
        start = "2026-02-10"
        end = "2026-02-15"
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date={start}&end_date={end}",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        
        assert data.get("dateRange") == True, "dateRange should be True for range mode"
        assert data.get("startDate") == start
        assert data.get("endDate") == end
        assert data.get("totalDays") == 6, "Feb 10-15 should be 6 days inclusive"

    def test_date_range_structure(self):
        """Date range returns correct response structure with aggregated data"""
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date=2026-02-10&end_date=2026-02-15",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        
        # Top-level keys for range mode
        assert "startDate" in data
        assert "endDate" in data
        assert "totalDays" in data
        assert "dateRange" in data and data["dateRange"] == True
        assert "tasks" in data
        assert "stores" in data
        assert "stats" in data
        
        # Verify task structure in range mode (X/Y format data)
        if data["stores"]:
            store = data["stores"][0]
            if store.get("tasks"):
                task = store["tasks"][0]
                assert "taskId" in task
                assert "taskTitle" in task
                assert "greenDays" in task, "Range mode should have greenDays"
                assert "submittedDays" in task, "Range mode should have submittedDays"
                assert "totalDays" in task, "Range mode should have totalDays"
                assert "isGreen" in task
                # Single-date fields should NOT be present
                assert "submitted" not in task
                assert "approved" not in task
                assert "status" not in task

    def test_date_range_stats(self):
        """Date range stats include totalDays in calculations"""
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date=2026-02-10&end_date=2026-02-15",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        stats = data.get("stats", {})
        
        assert "totalDays" in stats
        assert "totalPossible" in stats
        # totalPossible should be stores * tasks * days
        total_stores = stats.get("totalStores", 0)
        total_tasks = stats.get("totalTasks", 0)
        total_days = stats.get("totalDays", 0)
        expected_possible = total_stores * total_tasks * total_days
        assert stats.get("totalPossible") == expected_possible

    def test_date_range_mobile_audit_aggregated(self):
        """Mobile audit data is aggregated in date range mode"""
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date=2026-02-10&end_date=2026-02-15",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        
        if data.get("stores"):
            store = data["stores"][0]
            audit = store.get("mobileAudit", {})
            # Range mode audit structure
            assert "greenDays" in audit
            assert "totalDays" in audit
            assert "auditDays" in audit
            assert "isGreen" in audit
            # Single-date audit fields should NOT be present
            assert "hasAudit" not in audit
            assert "verified" not in audit
            assert "totalSubmitted" not in audit

    # ========== EDGE CASES ==========

    def test_single_day_range(self):
        """Range with same start and end date (1 day range)"""
        date = "2026-02-14"
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date={date}&end_date={date}",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        
        assert data.get("dateRange") == True
        assert data.get("totalDays") == 1

    def test_week_range(self):
        """7-day range returns correct totalDays"""
        resp = requests.get(
            f"{BASE_URL}/api/admin/yesterday-summary?start_date=2026-02-01&end_date=2026-02-07",
            headers=self.headers
        )
        assert resp.status_code == 200
        data = resp.json()
        
        assert data.get("totalDays") == 7

    # ========== AUTHENTICATION TESTS ==========

    def test_requires_auth(self):
        """Endpoint requires authentication"""
        resp = requests.get(f"{BASE_URL}/api/admin/yesterday-summary")
        assert resp.status_code in [401, 403], "Should return 401 or 403 for missing auth"

    def test_requires_admin_role(self):
        """Endpoint requires admin role (not retail head or manager)"""
        # Login as retail head
        login_resp = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": "head@retailflow.com", "password": "head123"}
        )
        if login_resp.status_code == 200:
            head_token = login_resp.json()["token"]
            resp = requests.get(
                f"{BASE_URL}/api/admin/yesterday-summary",
                headers={"Authorization": f"Bearer {head_token}"}
            )
            assert resp.status_code == 403, "Retail head should not access admin endpoint"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
