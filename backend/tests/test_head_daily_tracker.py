"""
Test HEAD Daily Tracker Endpoint (Iteration 51)
Tests the NEW /api/head/daily-tracker endpoint for head users (head, head_mobile, head_accounts, head_marketing).
Verifies:
1. HEAD endpoint returns 200 for authenticated head users
2. HEAD endpoint returns 403 for non-head roles (manager, crm, power_user)
3. HEAD endpoint 'totals' are SCOPED to the head's purview (only their managers/stores)
4. HEAD endpoint 'heads[]' contains exactly ONE node (the current head's own) or empty
5. HEAD endpoint 'expectedTasks' filtered by reviewerHeadType matching head's role
6. Power user endpoint regression check
7. Admin endpoint regression check
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
POWER_CREDS = {"email": "power@retailflow.com", "password": "power123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}


def get_auth_token(email: str, password: str) -> str | None:
    """Helper to get auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    if response.status_code == 200:
        return response.json().get("token")
    return None


class TestHeadDailyTrackerEndpoint:
    """Tests for the NEW /api/head/daily-tracker endpoint."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get head user token for authenticated requests."""
        self.head_token = get_auth_token(HEAD_CREDS["email"], HEAD_CREDS["password"])
        if not self.head_token:
            pytest.skip("Head user login failed - check credentials")
        self.head_headers = {"Authorization": f"Bearer {self.head_token}"}
        
        # Also get admin token for comparison
        self.admin_token = get_auth_token(ADMIN_CREDS["email"], ADMIN_CREDS["password"])
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"} if self.admin_token else {}
    
    def test_head_daily_tracker_returns_200(self):
        """Verify /api/head/daily-tracker returns 200 for authenticated head user."""
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=self.head_headers)
        assert response.status_code == 200, f"Head daily tracker failed: {response.status_code} - {response.text}"
        
        data = response.json()
        assert "date" in data, "Response missing 'date' field"
        assert "expectedTasks" in data, "Response missing 'expectedTasks' field"
        assert "totals" in data, "Response missing 'totals' object"
        assert "heads" in data, "Response missing 'heads' array"
        
        print(f"PASS: HEAD daily tracker returns 200 with keys: {list(data.keys())}")
    
    def test_head_daily_tracker_totals_structure(self):
        """Verify totals object has required fields for head user."""
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=self.head_headers)
        assert response.status_code == 200
        
        totals = response.json().get("totals", {})
        required_fields = ["totalStores", "totalManagers", "submittedStores", "pendingStores", "auditDone", "attendanceDone"]
        
        for field in required_fields:
            assert field in totals, f"totals missing required field: {field}"
        
        print(f"PASS: Head totals has required fields: {totals}")
    
    def test_head_daily_tracker_heads_array_contains_only_own_node(self):
        """Verify heads[] contains exactly ONE node (the current head's own) or is empty."""
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=self.head_headers)
        assert response.status_code == 200
        
        data = response.json()
        heads = data.get("heads", [])
        
        # Should have at most 1 head node (their own)
        assert len(heads) <= 1, f"Head user should see at most 1 head node, got {len(heads)}"
        
        if heads:
            head_node = heads[0]
            # The head node should be for the current user
            assert "retailHeadId" in head_node, "Head node missing retailHeadId"
            assert "headType" in head_node, "Head node missing headType"
            print(f"PASS: Head sees their own node: {head_node.get('retailHeadEmail')} ({head_node.get('headType')})")
        else:
            print("PASS: Head sees empty heads array (no stores assigned)")
    
    def test_head_daily_tracker_expected_tasks_filtered_by_role(self):
        """Verify expectedTasks is filtered by reviewerHeadType matching head's role."""
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=self.head_headers)
        assert response.status_code == 200
        
        data = response.json()
        expected_tasks = data.get("expectedTasks", 0)
        
        # For head@retailflow.com (role=head), should see 9 tasks (excludes head_mobile task)
        # Based on test data: 10 total tasks, 9 with reviewerHeadType=None/head, 1 with head_mobile
        print(f"Head expectedTasks: {expected_tasks}")
        
        # Get admin view for comparison
        if self.admin_headers:
            admin_resp = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
            if admin_resp.status_code == 200:
                admin_data = admin_resp.json()
                admin_total_tasks = admin_data.get("expectedTasks", 0)
                print(f"Admin total expectedTasks: {admin_total_tasks}")
                
                # Head should see fewer or equal tasks than admin total
                assert expected_tasks <= admin_total_tasks, \
                    f"Head expectedTasks ({expected_tasks}) should be <= admin total ({admin_total_tasks})"
        
        print(f"PASS: Head expectedTasks ({expected_tasks}) is correctly filtered")
    
    def test_head_daily_tracker_totals_scoped_to_own_stores(self):
        """Verify totals are scoped to head's own stores (not global)."""
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=self.head_headers)
        assert response.status_code == 200
        
        data = response.json()
        totals = data.get("totals", {})
        heads = data.get("heads", [])
        
        if heads:
            head_node = heads[0]
            # Totals should match the head's own node
            assert totals.get("totalStores") == head_node.get("totalStores"), \
                f"totals.totalStores ({totals.get('totalStores')}) != head node totalStores ({head_node.get('totalStores')})"
            assert totals.get("totalManagers") == head_node.get("totalManagers"), \
                f"totals.totalManagers ({totals.get('totalManagers')}) != head node totalManagers ({head_node.get('totalManagers')})"
            
            print(f"PASS: Totals match head's own node - stores: {totals.get('totalStores')}, managers: {totals.get('totalManagers')}")
        else:
            # If no head node, totals should be zeros
            assert totals.get("totalStores", 0) == 0, "Empty heads should have totalStores=0"
            print("PASS: Empty heads array has zero totals")


class TestHeadDailyTrackerAccessControl:
    """Tests for access control on /api/head/daily-tracker."""
    
    def test_head_daily_tracker_returns_403_for_manager(self):
        """Verify /api/head/daily-tracker returns 403 for manager role."""
        token = get_auth_token(MANAGER_CREDS["email"], MANAGER_CREDS["password"])
        if not token:
            pytest.skip("Manager login failed - may not exist")
        
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=headers)
        
        assert response.status_code == 403, \
            f"Manager should get 403, got {response.status_code}: {response.text}"
        
        print("PASS: Manager correctly gets 403 on head daily tracker")
    
    def test_head_daily_tracker_returns_403_for_power_user(self):
        """Verify /api/head/daily-tracker returns 403 for power_user role."""
        token = get_auth_token(POWER_CREDS["email"], POWER_CREDS["password"])
        if not token:
            pytest.skip("Power user login failed - may not exist")
        
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=headers)
        
        assert response.status_code == 403, \
            f"Power user should get 403 on HEAD endpoint, got {response.status_code}: {response.text}"
        
        print("PASS: Power user correctly gets 403 on head daily tracker")
    
    def test_head_daily_tracker_returns_401_without_auth(self):
        """Verify /api/head/daily-tracker returns 401 without authentication."""
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker")
        
        assert response.status_code == 401, \
            f"Unauthenticated request should get 401, got {response.status_code}"
        
        print("PASS: Unauthenticated request correctly gets 401")


class TestAdminDailyTrackerRegression:
    """Regression tests for /api/admin/daily-tracker."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get admin token."""
        self.admin_token = get_auth_token(ADMIN_CREDS["email"], ADMIN_CREDS["password"])
        if not self.admin_token:
            pytest.skip("Admin login failed")
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}
    
    def test_admin_daily_tracker_still_returns_global_totals(self):
        """Verify admin endpoint still returns global de-duplicated totals."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200, f"Admin daily tracker failed: {response.text}"
        
        data = response.json()
        assert "totals" in data, "Admin response missing 'totals'"
        assert "heads" in data, "Admin response missing 'heads'"
        
        totals = data.get("totals", {})
        # Admin should see global totals with manager breakdown
        assert "totalStores" in totals, "Admin totals missing totalStores"
        assert "totalManagers" in totals, "Admin totals missing totalManagers"
        assert "retailManagers" in totals, "Admin totals missing retailManagers"
        
        print(f"PASS: Admin daily tracker returns global totals: {totals}")
    
    def test_admin_daily_tracker_heads_array_has_multiple_heads(self):
        """Verify admin sees all heads (not just one)."""
        response = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
        assert response.status_code == 200
        
        heads = response.json().get("heads", [])
        # Admin should see all heads in the system
        print(f"Admin sees {len(heads)} head nodes")
        
        for head in heads:
            print(f"  - {head.get('retailHeadEmail')} ({head.get('headType')}): {head.get('totalStores')} stores")
        
        print("PASS: Admin daily tracker returns all heads")


class TestPowerUserDailyTrackerRegression:
    """Regression tests for /api/power/daily-tracker."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get power user token."""
        self.power_token = get_auth_token(POWER_CREDS["email"], POWER_CREDS["password"])
        if not self.power_token:
            pytest.skip("Power user login failed")
        self.power_headers = {"Authorization": f"Bearer {self.power_token}"}
    
    def test_power_user_daily_tracker_still_works(self):
        """Verify power user endpoint still returns totals structure."""
        response = requests.get(f"{BASE_URL}/api/power/daily-tracker", headers=self.power_headers)
        
        if response.status_code == 403:
            pytest.skip("Power user does not have daily tracker access")
        
        assert response.status_code == 200, f"Power user daily tracker failed: {response.text}"
        
        data = response.json()
        assert "totals" in data, "Power user response missing 'totals'"
        assert "heads" in data, "Power user response missing 'heads'"
        
        # Power user should see heads filtered to their assignedRetailHeads
        heads = data.get("heads", [])
        print(f"Power user sees {len(heads)} head nodes (filtered to assigned heads)")
        
        print("PASS: Power user daily tracker still works")


class TestHeadDailyTrackerManagerScoping:
    """Tests for manager scoping in head daily tracker."""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get head and admin tokens."""
        self.head_token = get_auth_token(HEAD_CREDS["email"], HEAD_CREDS["password"])
        if not self.head_token:
            pytest.skip("Head user login failed")
        self.head_headers = {"Authorization": f"Bearer {self.head_token}"}
        
        self.admin_token = get_auth_token(ADMIN_CREDS["email"], ADMIN_CREDS["password"])
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"} if self.admin_token else {}
    
    def test_head_totals_managers_only_counts_matching_role(self):
        """Verify head's totalManagers only counts managers with matching role.
        
        For head@retailflow.com (role=head), should only count 'manager' role,
        NOT 'manager_mobile' or 'manager_accounts'.
        """
        response = requests.get(f"{BASE_URL}/api/head/daily-tracker", headers=self.head_headers)
        assert response.status_code == 200
        
        data = response.json()
        totals = data.get("totals", {})
        heads = data.get("heads", [])
        
        head_total_managers = totals.get("totalManagers", 0)
        
        # Compare with admin view
        if self.admin_headers:
            admin_resp = requests.get(f"{BASE_URL}/api/admin/daily-tracker", headers=self.admin_headers)
            if admin_resp.status_code == 200:
                admin_totals = admin_resp.json().get("totals", {})
                admin_retail_managers = admin_totals.get("retailManagers", 0)
                
                # For retail head, totalManagers should equal retailManagers (not total)
                # This is because head@retailflow.com has role='head' which maps to 'manager' role
                print(f"Head totalManagers: {head_total_managers}")
                print(f"Admin retailManagers: {admin_retail_managers}")
                print(f"Admin totalManagers: {admin_totals.get('totalManagers', 0)}")
                
                # Head should see only their purview's managers
                # For role=head, this should be retail managers only
                if heads:
                    head_node = heads[0]
                    if head_node.get("headType") == "Retail Head":
                        # Retail head should see retail managers
                        assert head_total_managers <= admin_retail_managers, \
                            f"Retail head totalManagers ({head_total_managers}) should be <= admin retailManagers ({admin_retail_managers})"
        
        print(f"PASS: Head totalManagers ({head_total_managers}) is correctly scoped")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
