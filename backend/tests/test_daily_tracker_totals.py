"""
Test Daily Tracker Totals De-duplication Fix
Tests the /api/admin/daily-tracker and /api/power-user/daily-tracker endpoints
to verify that totals are de-duplicated (not summed across heads).
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDailyTrackerTotals:
    """Tests for the daily tracker totals de-duplication fix."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get admin token for authenticated requests."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        self.admin_token = response.json().get("token")
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}
        
        # Get actual store count for comparison
        stores_resp = requests.get(f"{BASE_URL}/api/admin/stores", headers=self.admin_headers)
        self.actual_store_count = len(stores_resp.json()) if stores_resp.status_code == 200 else 0
    
    def test_daily_tracker_returns_totals_object(self):
        """Verify /api/admin/daily-tracker returns a top-level 'totals' object."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200, f"Daily tracker failed: {response.text}"
        
        data = response.json()
        assert "totals" in data, "Response missing 'totals' object"
        assert "heads" in data, "Response missing 'heads' array"
        assert "date" in data, "Response missing 'date' field"
        assert "expectedTasks" in data, "Response missing 'expectedTasks' field"
        print(f"PASS: Daily tracker returns totals object with keys: {list(data['totals'].keys())}")
    
    def test_totals_has_required_fields(self):
        """Verify totals object has all required de-duplicated count fields."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        totals = response.json().get("totals", {})
        required_fields = [
            "totalStores", "totalManagers", "retailManagers", "mobileManagers",
            "accountsManagers", "submittedStores", "pendingStores", "auditDone", "attendanceDone"
        ]
        
        for field in required_fields:
            assert field in totals, f"totals missing required field: {field}"
        
        print(f"PASS: totals has all required fields: {required_fields}")
    
    def test_total_stores_equals_actual_store_count(self):
        """Verify totals.totalStores equals actual unique store count (NOT sum across heads)."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        totals = response.json().get("totals", {})
        total_stores = totals.get("totalStores", 0)
        
        assert total_stores == self.actual_store_count, \
            f"totalStores ({total_stores}) != actual store count ({self.actual_store_count}). " \
            f"This indicates double-counting across heads!"
        
        print(f"PASS: totalStores ({total_stores}) matches actual store count ({self.actual_store_count})")
    
    def test_total_managers_equals_sum_of_role_managers(self):
        """Verify totalManagers = retailManagers + mobileManagers + accountsManagers."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        totals = response.json().get("totals", {})
        total_managers = totals.get("totalManagers", 0)
        retail_mgrs = totals.get("retailManagers", 0)
        mobile_mgrs = totals.get("mobileManagers", 0)
        accounts_mgrs = totals.get("accountsManagers", 0)
        
        expected_sum = retail_mgrs + mobile_mgrs + accounts_mgrs
        assert total_managers == expected_sum, \
            f"totalManagers ({total_managers}) != sum of role managers ({expected_sum})"
        
        print(f"PASS: totalManagers ({total_managers}) = retail({retail_mgrs}) + mobile({mobile_mgrs}) + accounts({accounts_mgrs})")
    
    def test_heads_array_has_expected_tasks_filtered_by_reviewer_type(self):
        """Verify each head node's expectedTasks only includes tasks for that head's purview."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        data = response.json()
        heads = data.get("heads", [])
        total_expected_tasks = data.get("expectedTasks", 0)
        
        # Get task templates to verify filtering
        tasks_resp = requests.get(f"{BASE_URL}/api/admin/tasks", headers=self.admin_headers)
        tasks = tasks_resp.json() if tasks_resp.status_code == 200 else []
        
        # Count tasks by reviewerHeadType
        retail_tasks = len([t for t in tasks if t.get("reviewerHeadType") in [None, "", "head"]])
        mobile_tasks = len([t for t in tasks if t.get("reviewerHeadType") == "head_mobile"])
        accounts_tasks = len([t for t in tasks if t.get("reviewerHeadType") == "head_accounts"])
        marketing_tasks = len([t for t in tasks if t.get("reviewerHeadType") == "head_marketing"])
        
        print(f"Task distribution: retail={retail_tasks}, mobile={mobile_tasks}, accounts={accounts_tasks}, marketing={marketing_tasks}")
        
        for head in heads:
            head_type = head.get("headType", "")
            expected_tasks = head.get("expectedTasks", 0)
            
            if head_type == "Retail Head":
                assert expected_tasks == retail_tasks, \
                    f"Retail Head expectedTasks ({expected_tasks}) != retail tasks count ({retail_tasks})"
            elif head_type == "Head Mobile":
                assert expected_tasks == mobile_tasks, \
                    f"Head Mobile expectedTasks ({expected_tasks}) != mobile tasks count ({mobile_tasks})"
            elif head_type == "Accounts Head":
                assert expected_tasks == accounts_tasks, \
                    f"Accounts Head expectedTasks ({expected_tasks}) != accounts tasks count ({accounts_tasks})"
            elif head_type == "Marketing Head":
                assert expected_tasks == marketing_tasks, \
                    f"Marketing Head expectedTasks ({expected_tasks}) != marketing tasks count ({marketing_tasks})"
            
            print(f"PASS: {head_type} has expectedTasks={expected_tasks} (correctly filtered)")
    
    def test_head_stores_not_duplicated(self):
        """Verify stores under each head are not duplicated."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        heads = response.json().get("heads", [])
        
        for head in heads:
            stores = head.get("stores", [])
            store_ids = [s.get("storeId") for s in stores]
            unique_store_ids = set(store_ids)
            
            assert len(store_ids) == len(unique_store_ids), \
                f"Head {head.get('retailHeadEmail')} has duplicate stores: {store_ids}"
            
            # Also verify totalStores matches stores array length
            assert head.get("totalStores") == len(stores), \
                f"Head totalStores ({head.get('totalStores')}) != stores array length ({len(stores)})"
            
            print(f"PASS: {head.get('headType')} has {len(stores)} unique stores")
    
    def test_submitted_plus_pending_equals_total_stores(self):
        """Verify submittedStores + pendingStores = totalStores in totals."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        totals = response.json().get("totals", {})
        total_stores = totals.get("totalStores", 0)
        submitted = totals.get("submittedStores", 0)
        pending = totals.get("pendingStores", 0)
        
        assert submitted + pending == total_stores, \
            f"submittedStores ({submitted}) + pendingStores ({pending}) != totalStores ({total_stores})"
        
        print(f"PASS: submitted ({submitted}) + pending ({pending}) = total ({total_stores})")


class TestPowerUserDailyTracker:
    """Tests for power user daily tracker endpoint."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get power user token for authenticated requests."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        if response.status_code != 200:
            pytest.skip("Power user login failed - may not exist in test data")
        self.power_token = response.json().get("token")
        self.power_headers = {"Authorization": f"Bearer {self.power_token}"}
    
    def test_power_user_daily_tracker_returns_totals(self):
        """Verify /api/power/daily-tracker returns totals object for power users."""
        response = requests.get(f"{BASE_URL}/api/power/daily-tracker", headers=self.power_headers)
        
        if response.status_code == 403:
            pytest.skip("Power user does not have access to daily tracker")
        
        assert response.status_code == 200, f"Power user daily tracker failed: {response.text}"
        
        data = response.json()
        assert "totals" in data, "Power user response missing 'totals' object"
        assert "heads" in data, "Power user response missing 'heads' array"
        
        print(f"PASS: Power user daily tracker returns totals: {data.get('totals', {})}")
    
    def test_power_user_totals_structure_matches_admin(self):
        """Verify power user totals has same structure as admin totals."""
        response = requests.get(f"{BASE_URL}/api/power/daily-tracker", headers=self.power_headers)
        
        if response.status_code != 200:
            pytest.skip("Power user daily tracker not accessible")
        
        totals = response.json().get("totals", {})
        required_fields = [
            "totalStores", "totalManagers", "retailManagers", "mobileManagers",
            "accountsManagers", "submittedStores", "pendingStores", "auditDone", "attendanceDone"
        ]
        
        for field in required_fields:
            assert field in totals, f"Power user totals missing field: {field}"
        
        print(f"PASS: Power user totals has all required fields")


class TestHeadTaskFiltering:
    """Tests for head-specific task filtering based on reviewerHeadType."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get admin token."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200
        self.admin_token = response.json().get("token")
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}
    
    def test_store_tasks_submitted_filtered_by_head_purview(self):
        """Verify each store's tasksSubmitted is filtered to head's expected tasks."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        heads = response.json().get("heads", [])
        
        for head in heads:
            expected_tasks = head.get("expectedTasks", 0)
            stores = head.get("stores", [])
            
            for store in stores:
                store_expected = store.get("expectedTasks", 0)
                tasks_submitted = store.get("tasksSubmitted", 0)
                
                # Store's expectedTasks should match head's expectedTasks
                assert store_expected == expected_tasks, \
                    f"Store {store.get('storeId')} expectedTasks ({store_expected}) != head expectedTasks ({expected_tasks})"
                
                # tasksSubmitted should not exceed expectedTasks
                assert tasks_submitted <= expected_tasks, \
                    f"Store {store.get('storeId')} tasksSubmitted ({tasks_submitted}) > expectedTasks ({expected_tasks})"
        
        print("PASS: All stores have correctly filtered expectedTasks matching their head's purview")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
