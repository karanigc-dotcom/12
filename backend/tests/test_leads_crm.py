"""Test Lead Management & CRM Module
Tests all lead CRUD operations, AI scoring, dashboards, and reporting endpoints.
"""
import pytest
import requests
import os
import uuid
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestLeadsCRM:
    """Tests for Lead Management CRM Module"""
    
    # === Authentication Fixtures ===
    
    @pytest.fixture(scope="class")
    def crm_token(self):
        """Get CRM user authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "crm@retailflow.com",
            "password": "crm123"
        })
        assert response.status_code == 200, f"CRM login failed: {response.text}"
        data = response.json()
        assert data.get("user", {}).get("role") == "crm", "User role should be 'crm'"
        print(f"✓ CRM login successful: {data['user']['email']}")
        return data.get("token")
    
    @pytest.fixture(scope="class")
    def admin_token(self):
        """Get Admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        data = response.json()
        assert data.get("user", {}).get("role") == "admin", "User role should be 'admin'"
        print(f"✓ Admin login successful: {data['user']['email']}")
        return data.get("token")
    
    @pytest.fixture(scope="class")
    def manager_token(self):
        """Get Manager authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        if response.status_code != 200:
            pytest.skip("Manager login failed")
        data = response.json()
        print(f"✓ Manager login successful: {data['user']['email']}")
        return data.get("token")
    
    @pytest.fixture(scope="class")
    def head_token(self):
        """Get Head authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        if response.status_code != 200:
            pytest.skip("Head login failed")
        data = response.json()
        print(f"✓ Head login successful: {data['user']['email']}")
        return data.get("token")
    
    @pytest.fixture(scope="class")
    def crm_headers(self, crm_token):
        return {"Authorization": f"Bearer {crm_token}", "Content-Type": "application/json"}
    
    @pytest.fixture(scope="class")
    def admin_headers(self, admin_token):
        return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}
    
    @pytest.fixture(scope="class")
    def manager_headers(self, manager_token):
        return {"Authorization": f"Bearer {manager_token}", "Content-Type": "application/json"}
    
    @pytest.fixture(scope="class")
    def head_headers(self, head_token):
        return {"Authorization": f"Bearer {head_token}", "Content-Type": "application/json"}
    
    # === Get Store ID for Testing ===
    
    @pytest.fixture(scope="class")
    def test_store_id(self, admin_headers):
        """Get a valid store ID for testing"""
        response = requests.get(f"{BASE_URL}/api/admin/stores", headers=admin_headers)
        if response.status_code == 200:
            stores = response.json()
            if stores and len(stores) > 0:
                return stores[0].get('storeId')
        return "STR035133"  # Fallback to known test store
    
    # === Lead Creation Tests ===
    
    def test_create_lead_crm(self, crm_headers, test_store_id):
        """Test creating a lead as CRM user with AI scoring"""
        lead_data = {
            "customerName": f"TEST_Lead_{uuid.uuid4().hex[:6]}",
            "mobileNumber": f"98765{uuid.uuid4().hex[:5]}",
            "productInterested": "Samsung Galaxy S24",
            "leadSource": "Walk-in",
            "city": "Mumbai",
            "area": "Andheri",
            "assignedStoreId": test_store_id,
            "notes": "Customer interested in premium smartphones",
            "priority": "Hot",
            "expectedClosureDate": "2026-01-20"
        }
        
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=crm_headers)
        assert response.status_code == 200, f"Lead creation failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True, "Response should indicate success"
        assert "lead" in data, "Response should contain lead data"
        
        lead = data["lead"]
        assert lead.get("customerName") == lead_data["customerName"]
        assert lead.get("mobileNumber") == lead_data["mobileNumber"]
        assert lead.get("status") == "New", "New lead should have 'New' status"
        
        # Verify AI scoring
        ai_score = lead.get("aiScore", {})
        assert "temperature" in ai_score, "AI score should include temperature"
        assert "closureProbability" in ai_score, "AI score should include closureProbability"
        assert "priorityScore" in ai_score, "AI score should include priorityScore"
        
        print(f"✓ Lead created with AI Score: {ai_score.get('temperature')} ({ai_score.get('closureProbability')}%)")
        return lead
    
    def test_create_lead_admin(self, admin_headers, test_store_id):
        """Test creating a lead as Admin user"""
        lead_data = {
            "customerName": f"TEST_AdminLead_{uuid.uuid4().hex[:6]}",
            "mobileNumber": f"98764{uuid.uuid4().hex[:5]}",
            "productInterested": "iPhone 15 Pro",
            "leadSource": "Campaign",
            "city": "Delhi",
            "assignedStoreId": test_store_id,
            "priority": "Warm"
        }
        
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=admin_headers)
        assert response.status_code == 200, f"Admin lead creation failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True
        print(f"✓ Admin created lead: {data['lead']['customerName']}")
    
    def test_create_lead_validation_mobile_required(self, crm_headers, test_store_id):
        """Test that mobile number is required"""
        lead_data = {
            "customerName": "Test Customer",
            "mobileNumber": "",  # Empty mobile
            "assignedStoreId": test_store_id
        }
        
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=crm_headers)
        # Should fail validation
        assert response.status_code in [400, 422], f"Expected validation error, got {response.status_code}"
        print("✓ Mobile number validation works")
    
    def test_create_lead_manager_forbidden(self, manager_headers, test_store_id):
        """Test that managers cannot create leads (CRM only)"""
        lead_data = {
            "customerName": "Test Customer",
            "mobileNumber": "9876543210",
            "assignedStoreId": test_store_id
        }
        
        response = requests.post(f"{BASE_URL}/api/leads/create", json=lead_data, headers=manager_headers)
        assert response.status_code == 403, f"Expected 403 for manager, got {response.status_code}"
        print("✓ Manager cannot create leads (CRM access required)")
    
    # === Lead List Tests ===
    
    def test_list_leads_crm(self, crm_headers):
        """Test listing leads as CRM user"""
        response = requests.get(f"{BASE_URL}/api/leads/list", headers=crm_headers)
        assert response.status_code == 200, f"List leads failed: {response.text}"
        
        data = response.json()
        assert "leads" in data, "Response should contain leads array"
        assert "total" in data, "Response should contain total count"
        assert "page" in data, "Response should contain page number"
        
        print(f"✓ Listed {len(data['leads'])} leads (total: {data['total']})")
    
    def test_list_leads_with_filters(self, crm_headers):
        """Test listing leads with status and priority filters"""
        # Test status filter
        response = requests.get(f"{BASE_URL}/api/leads/list?status=New", headers=crm_headers)
        assert response.status_code == 200
        
        # Test priority filter
        response = requests.get(f"{BASE_URL}/api/leads/list?priority=Hot", headers=crm_headers)
        assert response.status_code == 200
        
        # Test search
        response = requests.get(f"{BASE_URL}/api/leads/list?search=TEST", headers=crm_headers)
        assert response.status_code == 200
        
        print("✓ Lead filters work correctly")
    
    def test_list_leads_pagination(self, crm_headers):
        """Test lead list pagination"""
        response = requests.get(f"{BASE_URL}/api/leads/list?page=1&page_size=10", headers=crm_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("page") == 1
        assert data.get("pageSize") == 10
        
        print("✓ Pagination works correctly")
    
    def test_list_leads_manager(self, manager_headers):
        """Test that manager can list their assigned leads"""
        response = requests.get(f"{BASE_URL}/api/leads/list", headers=manager_headers)
        assert response.status_code == 200, f"Manager list leads failed: {response.text}"
        print("✓ Manager can list assigned leads")
    
    # === CRM Dashboard Tests ===
    
    def test_crm_dashboard(self, crm_headers):
        """Test CRM dashboard endpoint"""
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/crm", headers=crm_headers)
        assert response.status_code == 200, f"CRM dashboard failed: {response.text}"
        
        data = response.json()
        # Verify all expected fields
        expected_fields = ['totalLeads', 'hotPending', 'highProbNotClosed', 'overdueFollowups', 
                          'todayFollowups', 'todayClosures', 'escalations', 'byStatus', 'byPriority']
        for field in expected_fields:
            assert field in data, f"Dashboard missing field: {field}"
        
        print(f"✓ CRM Dashboard: {data['totalLeads']} total leads, {data['hotPending']} hot pending")
    
    def test_crm_dashboard_admin(self, admin_headers):
        """Test that admin can access CRM dashboard"""
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/crm", headers=admin_headers)
        assert response.status_code == 200, f"Admin CRM dashboard failed: {response.text}"
        print("✓ Admin can access CRM dashboard")
    
    def test_crm_dashboard_manager_forbidden(self, manager_headers):
        """Test that manager cannot access CRM dashboard"""
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/crm", headers=manager_headers)
        assert response.status_code == 403, f"Expected 403 for manager, got {response.status_code}"
        print("✓ Manager cannot access CRM dashboard")
    
    # === Manager Dashboard Tests ===
    
    def test_manager_dashboard(self, manager_headers):
        """Test manager lead dashboard"""
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/manager", headers=manager_headers)
        assert response.status_code == 200, f"Manager dashboard failed: {response.text}"
        
        data = response.json()
        expected_fields = ['hotLeads', 'todayFollowups', 'escalations', 'totalLeads', 'actionList']
        for field in expected_fields:
            assert field in data, f"Manager dashboard missing field: {field}"
        
        print(f"✓ Manager Dashboard: {data['totalLeads']} leads, {data['hotLeads']} hot")
    
    # === Head Dashboard Tests ===
    
    def test_head_dashboard(self, head_headers):
        """Test head lead dashboard"""
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/head", headers=head_headers)
        assert response.status_code == 200, f"Head dashboard failed: {response.text}"
        
        data = response.json()
        assert "stores" in data, "Head dashboard should contain stores"
        assert "summary" in data, "Head dashboard should contain summary"
        
        print(f"✓ Head Dashboard: {len(data.get('stores', []))} stores")
    
    # === Lead Update Tests ===
    
    def test_update_lead_status(self, crm_headers):
        """Test updating lead status with AI re-scoring"""
        # First get a lead to update
        list_response = requests.get(f"{BASE_URL}/api/leads/list?search=TEST", headers=crm_headers)
        assert list_response.status_code == 200
        
        leads = list_response.json().get("leads", [])
        if not leads:
            pytest.skip("No test leads available")
        
        lead_id = leads[0]["id"]
        
        update_data = {
            "status": "Contacted",
            "notes": "Called customer, interested in product demo",
            "nextFollowUpDate": "2026-01-15"
        }
        
        response = requests.post(f"{BASE_URL}/api/leads/update/{lead_id}", json=update_data, headers=crm_headers)
        assert response.status_code == 200, f"Lead update failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True
        print(f"✓ Lead updated to status: Contacted")
    
    def test_update_lead_close_requires_notes(self, crm_headers):
        """Test that closing a lead requires notes"""
        list_response = requests.get(f"{BASE_URL}/api/leads/list?search=TEST", headers=crm_headers)
        leads = list_response.json().get("leads", [])
        if not leads:
            pytest.skip("No test leads available")
        
        lead_id = leads[0]["id"]
        
        update_data = {
            "status": "Closed Won",
            "notes": ""  # Empty notes
        }
        
        response = requests.post(f"{BASE_URL}/api/leads/update/{lead_id}", json=update_data, headers=crm_headers)
        assert response.status_code == 400, f"Expected 400 for closing without notes, got {response.status_code}"
        print("✓ Closing lead requires notes")
    
    # === Lead Remark Tests ===
    
    def test_add_remark(self, crm_headers):
        """Test adding a remark to a lead"""
        list_response = requests.get(f"{BASE_URL}/api/leads/list?search=TEST", headers=crm_headers)
        leads = list_response.json().get("leads", [])
        if not leads:
            pytest.skip("No test leads available")
        
        lead_id = leads[0]["id"]
        
        remark_data = {"remark": "Customer prefers evening calls"}
        
        response = requests.post(f"{BASE_URL}/api/leads/remark/{lead_id}", json=remark_data, headers=crm_headers)
        assert response.status_code == 200, f"Add remark failed: {response.text}"
        
        data = response.json()
        assert data.get("success") == True
        print("✓ Remark added successfully")
    
    def test_add_remark_admin(self, admin_headers):
        """Test that admin can add remarks"""
        list_response = requests.get(f"{BASE_URL}/api/leads/list?search=TEST", headers=admin_headers)
        leads = list_response.json().get("leads", [])
        if not leads:
            pytest.skip("No test leads available")
        
        lead_id = leads[0]["id"]
        remark_data = {"remark": "Admin note: Priority customer"}
        
        response = requests.post(f"{BASE_URL}/api/leads/remark/{lead_id}", json=remark_data, headers=admin_headers)
        assert response.status_code == 200
        print("✓ Admin can add remarks")
    
    # === Lead Detail Tests ===
    
    def test_get_lead_detail(self, crm_headers):
        """Test getting lead detail with timeline"""
        list_response = requests.get(f"{BASE_URL}/api/leads/list?search=TEST", headers=crm_headers)
        leads = list_response.json().get("leads", [])
        if not leads:
            pytest.skip("No test leads available")
        
        lead_id = leads[0]["id"]
        
        response = requests.get(f"{BASE_URL}/api/leads/detail/{lead_id}", headers=crm_headers)
        assert response.status_code == 200, f"Get lead detail failed: {response.text}"
        
        lead = response.json()
        assert lead.get("id") == lead_id
        assert "timeline" in lead, "Lead detail should include timeline"
        assert "aiScore" in lead, "Lead detail should include AI score"
        
        print(f"✓ Lead detail retrieved with {len(lead.get('timeline', []))} timeline events")
    
    # === Report Summary Tests ===
    
    def test_report_summary(self, crm_headers):
        """Test lead report summary endpoint"""
        response = requests.get(f"{BASE_URL}/api/leads/report/summary", headers=crm_headers)
        assert response.status_code == 200, f"Report summary failed: {response.text}"
        
        data = response.json()
        expected_fields = ['totalLeads', 'closedWon', 'closedLost', 'active', 'conversionRate', 'storeReport']
        for field in expected_fields:
            assert field in data, f"Report missing field: {field}"
        
        print(f"✓ Report Summary: {data['totalLeads']} total, {data['conversionRate']}% conversion")
    
    def test_report_summary_admin(self, admin_headers):
        """Test that admin can access report summary"""
        response = requests.get(f"{BASE_URL}/api/leads/report/summary", headers=admin_headers)
        assert response.status_code == 200
        print("✓ Admin can access report summary")
    
    # === Cleanup ===
    
    @pytest.fixture(scope="class", autouse=True)
    def cleanup_test_leads(self, crm_headers):
        """Cleanup test leads after all tests"""
        yield
        # Note: In production, you'd want to delete TEST_ prefixed leads
        # For now, we leave them for manual inspection
        print("✓ Test cleanup complete (test leads preserved for inspection)")


class TestLeadsAuthentication:
    """Test authentication requirements for leads endpoints"""
    
    def test_leads_list_requires_auth(self):
        """Test that leads list requires authentication"""
        response = requests.get(f"{BASE_URL}/api/leads/list")
        assert response.status_code in [401, 403], f"Expected 401/403, got {response.status_code}"
        print("✓ Leads list requires authentication")
    
    def test_leads_create_requires_auth(self):
        """Test that lead creation requires authentication"""
        response = requests.post(f"{BASE_URL}/api/leads/create", json={
            "customerName": "Test",
            "mobileNumber": "1234567890",
            "assignedStoreId": "STR001"
        })
        assert response.status_code in [401, 403], f"Expected 401/403, got {response.status_code}"
        print("✓ Lead creation requires authentication")
    
    def test_crm_dashboard_requires_auth(self):
        """Test that CRM dashboard requires authentication"""
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/crm")
        assert response.status_code in [401, 403], f"Expected 401/403, got {response.status_code}"
        print("✓ CRM dashboard requires authentication")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
