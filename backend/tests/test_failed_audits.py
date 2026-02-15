"""Test Failed Audits Feature for Admin Dashboard
Tests the GET /api/admin/failed-audits and GET /api/admin/failed-audits/export endpoints
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')

class TestFailedAuditsEndpoints:
    """Tests for admin failed audits functionality"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Get admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def auth_headers(self, auth_token):
        """Auth headers for admin requests"""
        return {"Authorization": f"Bearer {auth_token}"}
    
    # === GET /api/admin/failed-audits Tests ===
    
    def test_failed_audits_returns_200(self, auth_headers):
        """Test that failed audits endpoint returns 200"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ GET /api/admin/failed-audits returned 200")
    
    def test_failed_audits_response_structure(self, auth_headers):
        """Test that response contains failedAudits array and stats object"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        # Check required top-level fields
        assert 'failedAudits' in data, "Response missing 'failedAudits' field"
        assert 'stats' in data, "Response missing 'stats' field"
        
        # Check stats structure
        stats = data['stats']
        assert 'totalUnresolved' in stats, "Stats missing 'totalUnresolved'"
        assert 'pending' in stats, "Stats missing 'pending'"
        assert 'awaitingReview' in stats, "Stats missing 'awaitingReview'"
        assert 'uniqueStores' in stats, "Stats missing 'uniqueStores'"
        
        print(f"✓ Response structure valid: failedAudits count={len(data['failedAudits'])}, stats={stats}")
    
    def test_failed_audits_contain_required_fields(self, auth_headers):
        """Test that each failed audit contains store name, IMEI details, date, retail head"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        if len(data['failedAudits']) == 0:
            pytest.skip("No failed audits in database to verify fields")
        
        # Check first failed audit for required fields
        audit = data['failedAudits'][0]
        required_fields = ['storeName', 'storeCode', 'expectedSerial', 'foundSerials', 
                          'auditDate', 'retailHeadName', 'status']
        
        for field in required_fields:
            assert field in audit, f"Failed audit missing required field: {field}"
        
        # Validate field types
        assert isinstance(audit['storeName'], str), "storeName should be string"
        assert isinstance(audit['storeCode'], str), "storeCode should be string"
        assert isinstance(audit['expectedSerial'], str), "expectedSerial should be string"
        assert isinstance(audit['foundSerials'], list), "foundSerials should be list"
        assert isinstance(audit['retailHeadName'], str), "retailHeadName should be string"
        assert audit['status'] in ['pending', 'resolution_submitted'], f"Invalid status: {audit['status']}"
        
        print(f"✓ Failed audit contains all required fields: {list(audit.keys())}")
    
    def test_failed_audits_only_unresolved(self, auth_headers):
        """Test that only unresolved audits (pending/resolution_submitted) are returned"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        for audit in data['failedAudits']:
            assert audit['status'] in ['pending', 'resolution_submitted'], \
                f"Found resolved audit with status: {audit['status']}"
        
        print(f"✓ All {len(data['failedAudits'])} audits are unresolved (pending/resolution_submitted)")
    
    def test_failed_audits_requires_auth(self):
        """Test that endpoint requires authentication"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits")
        assert response.status_code in [401, 403], f"Expected 401/403 without auth, got {response.status_code}"
        print("✓ Endpoint correctly requires authentication")
    
    def test_failed_audits_requires_admin_role(self, auth_headers):
        """Test that endpoint requires admin role by checking with manager credentials"""
        # Login as manager
        manager_response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        if manager_response.status_code != 200:
            pytest.skip("Manager user not available for testing")
        
        manager_token = manager_response.json().get("token")
        manager_headers = {"Authorization": f"Bearer {manager_token}"}
        
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=manager_headers)
        assert response.status_code in [401, 403], f"Expected 401/403 for non-admin, got {response.status_code}"
        print("✓ Endpoint correctly requires admin role")
    
    # === GET /api/admin/failed-audits/export Tests ===
    
    def test_export_returns_excel_file(self, auth_headers):
        """Test that export endpoint returns Excel file"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits/export", headers=auth_headers)
        
        assert response.status_code == 200, f"Export failed with status {response.status_code}"
        
        # Check content type
        content_type = response.headers.get('Content-Type', '')
        assert 'spreadsheetml' in content_type or 'application/vnd' in content_type, \
            f"Expected Excel content type, got: {content_type}"
        
        # Check content disposition header
        content_disp = response.headers.get('Content-Disposition', '')
        assert 'attachment' in content_disp, "Missing attachment header"
        assert '.xlsx' in content_disp, "Filename should have .xlsx extension"
        
        # Check file size (should be at least minimal Excel file size)
        assert len(response.content) > 500, f"File too small: {len(response.content)} bytes"
        
        print(f"✓ Export returned valid Excel file ({len(response.content)} bytes)")
    
    def test_export_requires_auth(self):
        """Test that export endpoint requires authentication"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits/export")
        assert response.status_code in [401, 403], f"Expected 401/403 without auth, got {response.status_code}"
        print("✓ Export endpoint correctly requires authentication")


class TestFailedAuditsDataIntegrity:
    """Tests for data integrity of failed audits"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Get admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def auth_headers(self, auth_token):
        return {"Authorization": f"Bearer {auth_token}"}
    
    def test_stats_match_audit_count(self, auth_headers):
        """Test that stats.totalUnresolved matches failedAudits array length"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        total_unresolved = data['stats']['totalUnresolved']
        actual_count = len(data['failedAudits'])
        
        assert total_unresolved == actual_count, \
            f"Stats mismatch: totalUnresolved={total_unresolved}, actual count={actual_count}"
        
        print(f"✓ Stats match: totalUnresolved={total_unresolved}, array length={actual_count}")
    
    def test_pending_count_accurate(self, auth_headers):
        """Test that stats.pending matches actual pending audit count"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        actual_pending = len([a for a in data['failedAudits'] if a['status'] == 'pending'])
        stats_pending = data['stats']['pending']
        
        assert actual_pending == stats_pending, \
            f"Pending count mismatch: stats={stats_pending}, actual={actual_pending}"
        
        print(f"✓ Pending count accurate: {stats_pending}")
    
    def test_awaiting_review_count_accurate(self, auth_headers):
        """Test that stats.awaitingReview matches actual resolution_submitted count"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        actual_awaiting = len([a for a in data['failedAudits'] if a['status'] == 'resolution_submitted'])
        stats_awaiting = data['stats']['awaitingReview']
        
        assert actual_awaiting == stats_awaiting, \
            f"Awaiting review mismatch: stats={stats_awaiting}, actual={actual_awaiting}"
        
        print(f"✓ Awaiting review count accurate: {stats_awaiting}")
    
    def test_unique_stores_count(self, auth_headers):
        """Test that uniqueStores stat is accurate"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=auth_headers)
        data = response.json()
        
        actual_unique = len(set(a.get('storeId') or a.get('storeCode') for a in data['failedAudits']))
        stats_unique = data['stats']['uniqueStores']
        
        assert actual_unique == stats_unique, \
            f"Unique stores mismatch: stats={stats_unique}, actual={actual_unique}"
        
        print(f"✓ Unique stores count accurate: {stats_unique}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
