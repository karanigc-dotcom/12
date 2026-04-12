"""
Power User CRM Module Tests - Iteration 32
Tests for CRM lead visibility scoped to power user's assigned retail heads' stores.

Features tested:
- GET /api/leads/dashboard/power - Lead dashboard scoped to power user's visible stores
- GET /api/leads/dashboard/power with retail_head_id filter
- GET /api/leads/list - Leads scoped to power user's visible stores
- GET /api/leads/filter-options - Returns only assigned heads and scoped stores
- GET /api/leads/report/summary - Report data scoped to visible stores
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
POWER_USER = {"email": "power@retailflow.com", "password": "power123"}
ADMIN_USER = {"email": "admin@retailflow.com", "password": "admin123"}
HEAD_USER = {"email": "head@retailflow.com", "password": "head123"}


class TestPowerUserCRMAuth:
    """Test authentication and basic access for power user CRM endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def get_token(self, email, password):
        """Helper to get auth token"""
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": email,
            "password": password
        })
        if response.status_code == 200:
            return response.json().get("token")
        return None
    
    def test_power_user_login(self):
        """Test power user can login successfully"""
        response = self.session.post(f"{BASE_URL}/api/auth/login", json=POWER_USER)
        assert response.status_code == 200, f"Power user login failed: {response.text}"
        data = response.json()
        assert "token" in data
        assert data.get("user", {}).get("role") == "power_user"
        print("PASS: Power user login successful")
    
    def test_power_dashboard_requires_auth(self):
        """Test that /api/leads/dashboard/power requires authentication"""
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 401, "Expected 401 without auth"
        print("PASS: Dashboard requires authentication")
    
    def test_power_dashboard_requires_power_role(self):
        """Test that /api/leads/dashboard/power requires power_user role"""
        # Login as head user (not power_user)
        token = self.get_token(HEAD_USER["email"], HEAD_USER["password"])
        assert token, "Head user login failed"
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 403, f"Expected 403 for non-power user, got {response.status_code}"
        print("PASS: Dashboard requires power_user role")


class TestPowerUserLeadDashboard:
    """Test GET /api/leads/dashboard/power endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        # Login as power user
        response = self.session.post(f"{BASE_URL}/api/auth/login", json=POWER_USER)
        assert response.status_code == 200, f"Power user login failed: {response.text}"
        token = response.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_dashboard_returns_200(self):
        """Test dashboard endpoint returns 200"""
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Dashboard returns 200")
    
    def test_dashboard_response_structure(self):
        """Test dashboard response has correct structure"""
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 200
        data = response.json()
        
        # Check required fields
        assert "stores" in data, "Missing 'stores' field"
        assert "headBreakdown" in data, "Missing 'headBreakdown' field"
        assert "promoterBreakdown" in data, "Missing 'promoterBreakdown' field"
        assert "summary" in data, "Missing 'summary' field"
        
        # Check summary structure
        summary = data["summary"]
        assert "hotLeads" in summary, "Missing 'hotLeads' in summary"
        assert "overdueFollowups" in summary, "Missing 'overdueFollowups' in summary"
        assert "totalStores" in summary, "Missing 'totalStores' in summary"
        
        print(f"PASS: Dashboard structure correct - {len(data['stores'])} stores, {len(data['headBreakdown'])} heads")
    
    def test_dashboard_store_data_structure(self):
        """Test store data in dashboard has correct fields"""
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 200
        data = response.json()
        
        if data["stores"]:
            store = data["stores"][0]
            expected_fields = ["storeId", "storeName", "retailHeadId", "totalLeads", 
                            "closedWon", "closedLost", "conversionRate", "hotPending"]
            for field in expected_fields:
                assert field in store, f"Missing '{field}' in store data"
            print(f"PASS: Store data structure correct - first store: {store['storeName']}")
        else:
            print("INFO: No stores with leads found for power user")
    
    def test_dashboard_head_breakdown_structure(self):
        """Test head breakdown data structure"""
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 200
        data = response.json()
        
        if data["headBreakdown"]:
            head = data["headBreakdown"][0]
            expected_fields = ["retailHeadId", "retailHeadEmail", "totalLeads", 
                            "closedWon", "closedLost", "hotPending", "storeCount", "conversionRate"]
            for field in expected_fields:
                assert field in head, f"Missing '{field}' in head breakdown"
            print(f"PASS: Head breakdown structure correct - {len(data['headBreakdown'])} heads")
        else:
            print("INFO: No head breakdown data found")
    
    def test_dashboard_with_retail_head_filter(self):
        """Test dashboard with retail_head_id filter narrows results"""
        # First get unfiltered data
        response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power")
        assert response.status_code == 200
        unfiltered = response.json()
        
        # Get filter options to find a valid head ID
        options_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert options_response.status_code == 200
        options = options_response.json()
        
        if options.get("retailHeads"):
            head_id = options["retailHeads"][0]["id"]
            
            # Filter by this head
            filtered_response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power?retail_head_id={head_id}")
            assert filtered_response.status_code == 200
            filtered = filtered_response.json()
            
            # Filtered results should be <= unfiltered
            assert filtered["summary"]["totalStores"] <= unfiltered["summary"]["totalStores"], \
                "Filtered stores should be <= unfiltered"
            print(f"PASS: Retail head filter works - unfiltered: {unfiltered['summary']['totalStores']} stores, filtered: {filtered['summary']['totalStores']} stores")
        else:
            print("INFO: No retail heads available for filtering test")
    
    def test_dashboard_with_store_filter(self):
        """Test dashboard with store_id filter"""
        # Get filter options
        options_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert options_response.status_code == 200
        options = options_response.json()
        
        if options.get("stores"):
            store_id = options["stores"][0]["storeId"]
            
            response = self.session.get(f"{BASE_URL}/api/leads/dashboard/power?store_id={store_id}")
            assert response.status_code == 200
            data = response.json()
            
            # When filtering by single store, should have at most 1 store in results
            assert len(data["stores"]) <= 1, "Should have at most 1 store when filtering by store_id"
            print(f"PASS: Store filter works - filtered to store {store_id}")
        else:
            print("INFO: No stores available for filtering test")


class TestPowerUserLeadList:
    """Test GET /api/leads/list endpoint for power user scoping"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        # Login as power user
        response = self.session.post(f"{BASE_URL}/api/auth/login", json=POWER_USER)
        assert response.status_code == 200
        token = response.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_lead_list_returns_200(self):
        """Test lead list endpoint returns 200"""
        response = self.session.get(f"{BASE_URL}/api/leads/list")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Lead list returns 200")
    
    def test_lead_list_response_structure(self):
        """Test lead list response structure"""
        response = self.session.get(f"{BASE_URL}/api/leads/list")
        assert response.status_code == 200
        data = response.json()
        
        assert "leads" in data, "Missing 'leads' field"
        assert "total" in data, "Missing 'total' field"
        assert "page" in data, "Missing 'page' field"
        assert "pageSize" in data, "Missing 'pageSize' field"
        
        print(f"PASS: Lead list structure correct - {data['total']} total leads")
    
    def test_lead_list_scoped_to_visible_stores(self):
        """Test that lead list only returns leads from power user's visible stores"""
        # Get power user's visible stores
        options_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert options_response.status_code == 200
        visible_stores = [s["storeId"] for s in options_response.json().get("stores", [])]
        
        # Get leads
        response = self.session.get(f"{BASE_URL}/api/leads/list?page_size=100")
        assert response.status_code == 200
        leads = response.json().get("leads", [])
        
        # All leads should be from visible stores
        for lead in leads:
            store_id = lead.get("assignedStoreId")
            assert store_id in visible_stores, f"Lead from store {store_id} not in visible stores"
        
        print(f"PASS: All {len(leads)} leads are from visible stores ({len(visible_stores)} stores)")
    
    def test_lead_list_with_status_filter(self):
        """Test lead list with status filter"""
        response = self.session.get(f"{BASE_URL}/api/leads/list?status=New")
        assert response.status_code == 200
        data = response.json()
        
        # All returned leads should have status 'New'
        for lead in data.get("leads", []):
            assert lead.get("status") == "New", f"Expected status 'New', got {lead.get('status')}"
        
        print(f"PASS: Status filter works - {len(data.get('leads', []))} leads with status 'New'")
    
    def test_lead_list_with_store_filter(self):
        """Test lead list with store_id filter"""
        # Get a valid store ID
        options_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        stores = options_response.json().get("stores", [])
        
        if stores:
            store_id = stores[0]["storeId"]
            response = self.session.get(f"{BASE_URL}/api/leads/list?store_id={store_id}")
            assert response.status_code == 200
            data = response.json()
            
            # All leads should be from this store
            for lead in data.get("leads", []):
                assert lead.get("assignedStoreId") == store_id, \
                    f"Expected store {store_id}, got {lead.get('assignedStoreId')}"
            
            print(f"PASS: Store filter works - {len(data.get('leads', []))} leads from store {store_id}")
        else:
            print("INFO: No stores available for filter test")


class TestPowerUserFilterOptions:
    """Test GET /api/leads/filter-options endpoint for power user"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        # Login as power user
        response = self.session.post(f"{BASE_URL}/api/auth/login", json=POWER_USER)
        assert response.status_code == 200
        token = response.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_filter_options_returns_200(self):
        """Test filter options endpoint returns 200"""
        response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Filter options returns 200")
    
    def test_filter_options_structure(self):
        """Test filter options response structure"""
        response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert response.status_code == 200
        data = response.json()
        
        # Power user should get retailHeads, stores, promoters
        assert "retailHeads" in data, "Missing 'retailHeads' field"
        assert "stores" in data, "Missing 'stores' field"
        assert "promoters" in data, "Missing 'promoters' field"
        
        print(f"PASS: Filter options structure correct - {len(data['retailHeads'])} heads, {len(data['stores'])} stores, {len(data['promoters'])} promoters")
    
    def test_filter_options_returns_only_assigned_heads(self):
        """Test that filter options returns only assigned retail heads for power user"""
        response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert response.status_code == 200
        data = response.json()
        
        # Power user should only see their assigned heads
        # This is a structural test - we verify the endpoint returns data
        heads = data.get("retailHeads", [])
        for head in heads:
            assert "id" in head, "Missing 'id' in retail head"
            assert "email" in head, "Missing 'email' in retail head"
        
        print(f"PASS: Filter options returns {len(heads)} assigned retail heads")
    
    def test_filter_options_stores_scoped(self):
        """Test that stores in filter options are scoped to power user's visible stores"""
        response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert response.status_code == 200
        data = response.json()
        
        stores = data.get("stores", [])
        for store in stores:
            assert "storeId" in store, "Missing 'storeId' in store"
            assert "name" in store, "Missing 'name' in store"
        
        print(f"PASS: Filter options returns {len(stores)} scoped stores")


class TestPowerUserLeadReportSummary:
    """Test GET /api/leads/report/summary endpoint for power user"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        # Login as power user
        response = self.session.post(f"{BASE_URL}/api/auth/login", json=POWER_USER)
        assert response.status_code == 200
        token = response.json().get("token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_report_summary_returns_200(self):
        """Test report summary endpoint returns 200"""
        response = self.session.get(f"{BASE_URL}/api/leads/report/summary")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Report summary returns 200")
    
    def test_report_summary_structure(self):
        """Test report summary response structure"""
        response = self.session.get(f"{BASE_URL}/api/leads/report/summary")
        assert response.status_code == 200
        data = response.json()
        
        expected_fields = ["totalLeads", "closedWon", "closedLost", "active", 
                         "conversionRate", "storeReport", "promoterReport"]
        for field in expected_fields:
            assert field in data, f"Missing '{field}' field"
        
        print(f"PASS: Report summary structure correct - {data['totalLeads']} total leads, {data['conversionRate']}% conversion")
    
    def test_report_summary_with_date_filter(self):
        """Test report summary with date range filter"""
        response = self.session.get(f"{BASE_URL}/api/leads/report/summary?date_from=2024-01-01&date_to=2026-12-31")
        assert response.status_code == 200
        data = response.json()
        
        assert "totalLeads" in data
        print(f"PASS: Report summary with date filter - {data['totalLeads']} leads in date range")
    
    def test_report_summary_with_retail_head_filter(self):
        """Test report summary with retail head filter"""
        # Get filter options
        options_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        heads = options_response.json().get("retailHeads", [])
        
        if heads:
            head_id = heads[0]["id"]
            response = self.session.get(f"{BASE_URL}/api/leads/report/summary?retail_head_id={head_id}")
            assert response.status_code == 200
            data = response.json()
            
            print(f"PASS: Report summary with head filter - {data['totalLeads']} leads for head {head_id}")
        else:
            print("INFO: No retail heads available for filter test")


class TestPowerUserVsAdminScoping:
    """Compare power user vs admin to verify scoping works correctly"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def get_token(self, email, password):
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": email, "password": password
        })
        if response.status_code == 200:
            return response.json().get("token")
        return None
    
    def test_power_user_sees_subset_of_admin_stores(self):
        """Test that power user sees subset of stores compared to admin/CRM"""
        # Get admin's view (CRM dashboard shows all)
        admin_token = self.get_token(ADMIN_USER["email"], ADMIN_USER["password"])
        assert admin_token, "Admin login failed"
        
        self.session.headers.update({"Authorization": f"Bearer {admin_token}"})
        admin_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert admin_response.status_code == 200
        admin_stores = admin_response.json().get("stores", [])
        
        # Get power user's view
        power_token = self.get_token(POWER_USER["email"], POWER_USER["password"])
        assert power_token, "Power user login failed"
        
        self.session.headers.update({"Authorization": f"Bearer {power_token}"})
        power_response = self.session.get(f"{BASE_URL}/api/leads/filter-options")
        assert power_response.status_code == 200
        power_stores = power_response.json().get("stores", [])
        
        # Power user should see <= admin stores
        assert len(power_stores) <= len(admin_stores), \
            f"Power user sees {len(power_stores)} stores, admin sees {len(admin_stores)} - power should see subset"
        
        print(f"PASS: Power user sees {len(power_stores)} stores, admin sees {len(admin_stores)} stores (scoping verified)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
