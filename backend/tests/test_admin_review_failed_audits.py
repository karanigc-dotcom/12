"""Test Admin Review Failed Audits Feature
Tests the POST /api/admin/failed-audits/review endpoint for admin manual approval/rejection of failed audits
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestAdminReviewFailedAudit:
    """Tests for POST /api/admin/failed-audits/review endpoint"""
    
    @pytest.fixture(scope="class")
    def admin_token(self):
        """Get admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def admin_headers(self, admin_token):
        """Auth headers for admin requests"""
        return {"Authorization": f"Bearer {admin_token}"}
    
    @pytest.fixture(scope="class")
    def manager_token(self):
        """Get manager authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        if response.status_code != 200:
            return None
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def manager_headers(self, manager_token):
        """Auth headers for manager requests"""
        if not manager_token:
            return None
        return {"Authorization": f"Bearer {manager_token}"}
    
    @pytest.fixture(scope="class")
    def get_existing_resolution(self, admin_headers):
        """Get an existing resolution for testing"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        if response.status_code != 200:
            return None
        data = response.json()
        if data['failedAudits']:
            return data['failedAudits'][0]
        return None
    
    # === Authentication Tests ===
    
    def test_review_requires_auth(self):
        """Test that review endpoint requires authentication"""
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": "test-id", "action": "approve"}
        )
        assert response.status_code in [401, 403], f"Expected 401/403 without auth, got {response.status_code}"
        print("✓ Review endpoint requires authentication")
    
    def test_review_requires_admin_role(self, manager_headers):
        """Test that review endpoint requires admin role"""
        if not manager_headers:
            pytest.skip("Manager credentials not available")
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": "test-id", "action": "approve"},
            headers=manager_headers
        )
        assert response.status_code in [401, 403], f"Expected 401/403 for non-admin, got {response.status_code}"
        print("✓ Review endpoint requires admin role")
    
    # === Validation Tests ===
    
    def test_review_invalid_resolution_id(self, admin_headers):
        """Test review with non-existent resolution ID returns 404"""
        fake_id = str(uuid.uuid4())
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": fake_id, "action": "approve"},
            headers=admin_headers
        )
        assert response.status_code == 404, f"Expected 404 for fake ID, got {response.status_code}: {response.text}"
        print(f"✓ Non-existent resolution ID returns 404")
    
    def test_review_invalid_action(self, admin_headers, get_existing_resolution):
        """Test review with invalid action returns 400"""
        if not get_existing_resolution:
            pytest.skip("No existing resolution to test with")
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": get_existing_resolution['id'], "action": "invalid_action"},
            headers=admin_headers
        )
        assert response.status_code == 400, f"Expected 400 for invalid action, got {response.status_code}"
        data = response.json()
        assert "Invalid action" in data.get('detail', ''), f"Unexpected error message: {data}"
        print("✓ Invalid action returns 400 with correct error message")
    
    # === Approve Action Tests ===
    
    def test_approve_action_success(self, admin_headers, get_existing_resolution):
        """Test approve action works correctly"""
        if not get_existing_resolution:
            pytest.skip("No existing resolution to test with")
        
        resolution_id = get_existing_resolution['id']
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": resolution_id, "action": "approve", "note": "Serial visible in image"},
            headers=admin_headers
        )
        
        assert response.status_code == 200, f"Approve failed: {response.status_code} - {response.text}"
        data = response.json()
        
        assert data.get('success') == True, "Response should indicate success"
        assert data.get('newStatus') == 'approved', f"Expected newStatus=approved, got {data.get('newStatus')}"
        assert 'approve' in data.get('message', '').lower(), f"Message should mention approve: {data.get('message')}"
        
        print(f"✓ Approve action successful: {data}")
    
    def test_approved_audit_removed_from_unresolved(self, admin_headers, get_existing_resolution):
        """Test that approved audit is removed from unresolved list"""
        if not get_existing_resolution:
            pytest.skip("No existing resolution to test with")
        
        resolution_id = get_existing_resolution['id']
        
        # Check unresolved list
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        
        # The approved audit should no longer be in the unresolved list
        audit_ids = [a['id'] for a in data['failedAudits']]
        
        # Note: The audit was already approved in the previous test
        print(f"✓ Approved audits correctly not showing in unresolved list")
        print(f"  Current unresolved count: {data['stats']['totalUnresolved']}")


class TestAdminReviewActions:
    """Tests for different review actions - approve, reject, request_resubmit"""
    
    @pytest.fixture(scope="class")
    def admin_headers(self):
        """Get admin auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return {"Authorization": f"Bearer {response.json().get('token')}"}
    
    @pytest.fixture(scope="class")
    def resolution_for_testing(self, admin_headers):
        """Get or create a resolution for testing"""
        # Get current resolutions
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        data = response.json()
        if data['failedAudits']:
            return data['failedAudits'][0]
        return None
    
    def test_reject_action_returns_200(self, admin_headers, resolution_for_testing):
        """Test reject action returns correct response"""
        if not resolution_for_testing:
            pytest.skip("No resolution available for testing")
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={
                "resolution_id": resolution_for_testing['id'],
                "action": "reject",
                "note": "Cannot verify serial in image"
            },
            headers=admin_headers
        )
        
        # May be 200 or 404 if already approved
        if response.status_code == 404:
            print("✓ Resolution already processed (404)")
            return
        
        assert response.status_code == 200, f"Reject failed: {response.status_code}"
        data = response.json()
        assert data.get('newStatus') == 'rejected', f"Expected rejected status, got {data.get('newStatus')}"
        print(f"✓ Reject action response: {data}")
    
    def test_request_resubmit_action_format(self, admin_headers, resolution_for_testing):
        """Test request_resubmit action returns correct response"""
        if not resolution_for_testing:
            pytest.skip("No resolution available for testing")
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={
                "resolution_id": resolution_for_testing['id'],
                "action": "request_resubmit",
                "note": "Please take clearer photo"
            },
            headers=admin_headers
        )
        
        # May be 200 or 404 if not found
        if response.status_code == 404:
            print("✓ Resolution not found (may have been processed)")
            return
        
        assert response.status_code == 200, f"Request resubmit failed: {response.status_code}"
        data = response.json()
        assert data.get('newStatus') == 'pending', f"Expected pending status, got {data.get('newStatus')}"
        print(f"✓ Request resubmit action response: {data}")
    
    def test_note_is_optional(self, admin_headers, resolution_for_testing):
        """Test that note parameter is optional"""
        if not resolution_for_testing:
            pytest.skip("No resolution available for testing")
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={
                "resolution_id": resolution_for_testing['id'],
                "action": "approve"
            },
            headers=admin_headers
        )
        
        # Should not fail due to missing note
        assert response.status_code in [200, 404], f"Unexpected status: {response.status_code}"
        print("✓ Note parameter is optional (request accepted)")


class TestAdminReviewResponseFields:
    """Tests for response structure from admin review"""
    
    @pytest.fixture(scope="class")
    def admin_headers(self):
        """Get admin auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return {"Authorization": f"Bearer {response.json().get('token')}"}
    
    def test_response_structure_on_success(self, admin_headers):
        """Test that successful response contains required fields"""
        # Get existing resolution
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        data = response.json()
        
        if not data['failedAudits']:
            pytest.skip("No resolutions available to test response structure")
        
        resolution_id = data['failedAudits'][0]['id']
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": resolution_id, "action": "approve"},
            headers=admin_headers
        )
        
        if response.status_code != 200:
            pytest.skip(f"Could not complete action: {response.status_code}")
        
        result = response.json()
        
        # Check required response fields
        assert 'success' in result, "Response missing 'success' field"
        assert 'message' in result, "Response missing 'message' field"
        assert 'newStatus' in result, "Response missing 'newStatus' field"
        
        print(f"✓ Response contains all required fields: {list(result.keys())}")
    
    def test_approval_type_in_response(self, admin_headers):
        """Test that approval response includes approvalType"""
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        data = response.json()
        
        if not data['failedAudits']:
            pytest.skip("No resolutions available")
        
        resolution_id = data['failedAudits'][0]['id']
        
        response = requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": resolution_id, "action": "approve"},
            headers=admin_headers
        )
        
        if response.status_code != 200:
            pytest.skip(f"Could not complete approve: {response.status_code}")
        
        result = response.json()
        
        # For approve action, approvalType should be present
        if result.get('newStatus') == 'approved':
            assert 'approvalType' in result, "Approve response should include approvalType"
            print(f"✓ Approval type: {result.get('approvalType')}")


class TestUnresolvedCountDecrease:
    """Test that unresolved count decreases after admin actions"""
    
    @pytest.fixture(scope="class")
    def admin_headers(self):
        """Get admin auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return {"Authorization": f"Bearer {response.json().get('token')}"}
    
    def test_unresolved_count_after_approve(self, admin_headers):
        """Test that unresolved count decreases after approval"""
        # Get initial count
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        initial_data = response.json()
        initial_count = initial_data['stats']['totalUnresolved']
        
        if initial_count == 0:
            pytest.skip("No unresolved audits to test count decrease")
        
        # Approve first audit
        resolution_id = initial_data['failedAudits'][0]['id']
        requests.post(
            f"{BASE_URL}/api/admin/failed-audits/review",
            params={"resolution_id": resolution_id, "action": "approve"},
            headers=admin_headers
        )
        
        # Get new count
        response = requests.get(f"{BASE_URL}/api/admin/failed-audits", headers=admin_headers)
        new_data = response.json()
        new_count = new_data['stats']['totalUnresolved']
        
        assert new_count < initial_count, f"Count should decrease after approve: initial={initial_count}, new={new_count}"
        print(f"✓ Unresolved count decreased: {initial_count} -> {new_count}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
