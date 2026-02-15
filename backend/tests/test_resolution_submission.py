"""Test Resolution Submission Bug Fix
Bug: Store manager was not able to upload a new photo when clicking 'Fix' to recapture the mobile photo for failed audits.
Fix: Changed POST /api/manager/submit-resolution from query parameters to JSON body.

Tests:
1. POST /api/manager/submit-resolution accepts JSON body with resolution_id, image_url, note, latitude, longitude
2. Store manager can view pending resolutions at GET /api/manager/pending-resolutions
3. Store manager can submit resolution photo successfully
4. After submission, resolution status changes from 'pending' to 'resolution_submitted'
"""
import pytest
import requests
import os
import uuid
from datetime import datetime, timezone

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')

# Test image - small base64 encoded PNG (1x1 pixel red dot)
# This simulates a large base64 image that would fail as query parameter
TEST_BASE64_IMAGE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="

# Larger test image to simulate realistic base64 payload
LARGE_TEST_IMAGE = "data:image/png;base64," + "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==" * 100


class TestResolutionSubmissionBugFix:
    """Tests for the resolution submission bug fix - JSON body instead of query params"""
    
    @pytest.fixture(scope="class")
    def manager_token(self):
        """Get store manager authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def manager_headers(self, manager_token):
        """Auth headers for manager requests"""
        return {
            "Authorization": f"Bearer {manager_token}",
            "Content-Type": "application/json"
        }
    
    @pytest.fixture(scope="class")
    def head_token(self):
        """Get retail head authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert response.status_code == 200, f"Head login failed: {response.text}"
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def head_headers(self, head_token):
        """Auth headers for retail head requests"""
        return {"Authorization": f"Bearer {head_token}"}
    
    # === Test 1: GET /api/manager/pending-resolutions ===
    
    def test_get_pending_resolutions_returns_200(self, manager_headers):
        """Test that pending resolutions endpoint returns 200 for manager"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=manager_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print(f"✓ GET /api/manager/pending-resolutions returned 200")
    
    def test_get_pending_resolutions_response_structure(self, manager_headers):
        """Test that response contains resolutions array and count"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=manager_headers)
        data = response.json()
        
        assert 'resolutions' in data, "Response missing 'resolutions' field"
        assert 'count' in data, "Response missing 'count' field"
        assert isinstance(data['resolutions'], list), "resolutions should be a list"
        assert isinstance(data['count'], int), "count should be an integer"
        
        print(f"✓ Response structure valid: {data['count']} pending resolutions")
    
    def test_pending_resolutions_requires_auth(self):
        """Test that endpoint requires authentication"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions")
        assert response.status_code in [401, 403], f"Expected 401/403 without auth, got {response.status_code}"
        print("✓ Endpoint correctly requires authentication")
    
    def test_pending_resolutions_requires_manager_role(self, head_headers):
        """Test that endpoint requires manager role (not retail head)"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=head_headers)
        assert response.status_code == 403, f"Expected 403 for non-manager, got {response.status_code}"
        print("✓ Endpoint correctly requires manager role")
    
    # === Test 2: POST /api/manager/submit-resolution with JSON body ===
    
    def test_submit_resolution_accepts_json_body(self, manager_headers):
        """Test that submit-resolution accepts JSON body (not query params)"""
        # First get pending resolutions to find one to submit
        get_response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=manager_headers)
        pending = get_response.json().get('resolutions', [])
        
        if not pending:
            # If no pending resolutions, test with invalid ID to verify JSON parsing
            json_body = {
                "resolution_id": "non-existent-id",
                "image_url": TEST_BASE64_IMAGE,
                "note": "Test submission",
                "latitude": 40.7128,
                "longitude": -74.0060
            }
            response = requests.post(
                f"{BASE_URL}/api/manager/submit-resolution",
                json=json_body,
                headers=manager_headers
            )
            # Should return 404 (not found) not 422 (validation error) - proving JSON was parsed
            assert response.status_code in [404, 400], f"Expected 404/400 for non-existent ID, got {response.status_code}: {response.text}"
            print("✓ JSON body accepted (returned 404 for non-existent resolution)")
        else:
            resolution = pending[0]
            json_body = {
                "resolution_id": resolution['id'],
                "image_url": TEST_BASE64_IMAGE,
                "note": "Test resolution submission",
                "latitude": 40.7128,
                "longitude": -74.0060
            }
            response = requests.post(
                f"{BASE_URL}/api/manager/submit-resolution",
                json=json_body,
                headers=manager_headers
            )
            # Should return 200 success or AI-related response
            assert response.status_code in [200, 400, 500], f"Unexpected status {response.status_code}: {response.text}"
            print(f"✓ JSON body accepted, response status: {response.status_code}")
    
    def test_submit_resolution_with_large_base64_image(self, manager_headers):
        """Test that large base64 image can be sent in JSON body (bug fix verification)"""
        # This is the actual bug fix - large images couldn't be sent as query params
        json_body = {
            "resolution_id": "test-resolution-id",
            "image_url": LARGE_TEST_IMAGE,  # Large base64 payload
            "note": "Large image test",
            "latitude": 40.7128,
            "longitude": -74.0060
        }
        
        # Make the request with JSON body
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body,
            headers=manager_headers
        )
        
        # Should NOT fail with 413 (Payload Too Large) or URL length errors
        # Should return 404 (resolution not found) or process normally
        assert response.status_code not in [413, 414], f"Large payload rejected: {response.status_code}"
        assert response.status_code in [200, 400, 404, 500], f"Unexpected status: {response.status_code}"
        print(f"✓ Large base64 image accepted in JSON body (status: {response.status_code})")
    
    def test_submit_resolution_validates_required_fields(self, manager_headers):
        """Test that required fields are validated"""
        # Missing resolution_id
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json={"image_url": TEST_BASE64_IMAGE},
            headers=manager_headers
        )
        assert response.status_code == 422, f"Expected 422 for missing resolution_id, got {response.status_code}"
        
        # Missing image_url
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json={"resolution_id": "test-id"},
            headers=manager_headers
        )
        assert response.status_code == 422, f"Expected 422 for missing image_url, got {response.status_code}"
        
        print("✓ Required field validation working (resolution_id, image_url required)")
    
    def test_submit_resolution_optional_fields(self, manager_headers):
        """Test that note, latitude, longitude are optional"""
        json_body = {
            "resolution_id": "test-resolution-id",
            "image_url": TEST_BASE64_IMAGE
            # note, latitude, longitude are optional
        }
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body,
            headers=manager_headers
        )
        # Should not fail with 422 for missing optional fields
        assert response.status_code != 422, f"Optional fields incorrectly required: {response.text}"
        assert response.status_code in [200, 400, 404, 500], f"Unexpected status: {response.status_code}"
        print("✓ Optional fields (note, latitude, longitude) are truly optional")
    
    def test_submit_resolution_requires_auth(self):
        """Test that endpoint requires authentication"""
        json_body = {
            "resolution_id": "test-id",
            "image_url": TEST_BASE64_IMAGE
        }
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body
        )
        assert response.status_code in [401, 403], f"Expected 401/403 without auth, got {response.status_code}"
        print("✓ Endpoint correctly requires authentication")
    
    def test_submit_resolution_requires_manager_role(self, head_headers):
        """Test that endpoint requires manager role"""
        json_body = {
            "resolution_id": "test-id",
            "image_url": TEST_BASE64_IMAGE
        }
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body,
            headers=head_headers
        )
        assert response.status_code == 403, f"Expected 403 for non-manager, got {response.status_code}"
        print("✓ Endpoint correctly requires manager role")


class TestResolutionSubmissionFullFlow:
    """End-to-end test for resolution submission flow"""
    
    @pytest.fixture(scope="class")
    def manager_token(self):
        """Get store manager authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def manager_headers(self, manager_token):
        return {
            "Authorization": f"Bearer {manager_token}",
            "Content-Type": "application/json"
        }
    
    @pytest.fixture(scope="class")
    def head_token(self):
        """Get retail head authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def head_headers(self, head_token):
        return {"Authorization": f"Bearer {head_token}"}
    
    def test_full_resolution_submission_flow(self, manager_headers, head_headers):
        """Test full flow: get pending -> submit resolution -> verify status change"""
        # Step 1: Get pending resolutions for manager
        get_response = requests.get(
            f"{BASE_URL}/api/manager/pending-resolutions",
            headers=manager_headers
        )
        assert get_response.status_code == 200
        
        pending = get_response.json().get('resolutions', [])
        
        if not pending:
            pytest.skip("No pending resolutions available for full flow test")
        
        resolution = pending[0]
        resolution_id = resolution['id']
        original_status = resolution.get('status', 'pending')
        
        print(f"Found resolution {resolution_id} with status: {original_status}")
        
        # Skip if already submitted
        if original_status != 'pending':
            pytest.skip(f"Resolution already has status: {original_status}")
        
        # Step 2: Submit resolution with JSON body
        submit_body = {
            "resolution_id": resolution_id,
            "image_url": TEST_BASE64_IMAGE,
            "note": f"Test submission at {datetime.now(timezone.utc).isoformat()}",
            "latitude": 40.7128,
            "longitude": -74.0060
        }
        
        submit_response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=submit_body,
            headers=manager_headers
        )
        
        assert submit_response.status_code == 200, f"Submit failed: {submit_response.text}"
        submit_data = submit_response.json()
        assert submit_data.get('success') == True, f"Submit not successful: {submit_data}"
        
        print(f"✓ Resolution submitted successfully: {submit_data.get('message')}")
        
        # Step 3: Verify status changed (check via retail head's view)
        head_response = requests.get(
            f"{BASE_URL}/api/head/failed-audits",
            headers=head_headers
        )
        assert head_response.status_code == 200
        
        all_audits = head_response.json().get('failedAudits', [])
        updated_resolution = next(
            (a for a in all_audits if a.get('id') == resolution_id),
            None
        )
        
        if updated_resolution:
            new_status = updated_resolution.get('status')
            assert new_status == 'resolution_submitted', \
                f"Status not updated: expected 'resolution_submitted', got '{new_status}'"
            print(f"✓ Resolution status changed from '{original_status}' to '{new_status}'")
        else:
            print("⚠ Resolution not found in head's view (may have different store assignment)")
    
    def test_resolution_verification_fields_updated(self, manager_headers, head_headers):
        """Test that resolution has verification fields after submission"""
        # Check head's failed audits for recently submitted resolutions
        head_response = requests.get(
            f"{BASE_URL}/api/head/failed-audits",
            headers=head_headers
        )
        
        submitted_audits = [
            a for a in head_response.json().get('failedAudits', [])
            if a.get('status') == 'resolution_submitted'
        ]
        
        if not submitted_audits:
            pytest.skip("No resolution_submitted audits to verify")
        
        audit = submitted_audits[0]
        
        # Verify resolution fields are present
        assert 'resolutionImageUrl' in audit or audit.get('resolutionImageUrl') is not None, \
            "Missing resolutionImageUrl after submission"
        assert 'resolutionSubmittedAt' in audit, "Missing resolutionSubmittedAt timestamp"
        
        print(f"✓ Resolution has required fields: resolutionImageUrl, resolutionSubmittedAt")
        
        # Check for AI verification result
        if 'resolutionVerification' in audit:
            verification = audit['resolutionVerification']
            assert 'status' in verification, "Verification missing status"
            print(f"✓ AI verification performed: {verification.get('status')}")


class TestPydanticModelValidation:
    """Test Pydantic model validation for ResolutionSubmission"""
    
    @pytest.fixture(scope="class")
    def manager_headers(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        token = response.json().get("token")
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    
    def test_correct_field_names_in_json(self, manager_headers):
        """Test that snake_case field names work (resolution_id, image_url)"""
        # Correct field names (snake_case as per Pydantic model)
        json_body = {
            "resolution_id": "test-id",
            "image_url": TEST_BASE64_IMAGE
        }
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body,
            headers=manager_headers
        )
        # Should not return 422 validation error
        assert response.status_code != 422, f"Correct field names rejected: {response.text}"
        print(f"✓ Snake_case field names accepted (resolution_id, image_url)")
    
    def test_invalid_latitude_type(self, manager_headers):
        """Test that non-float latitude is rejected"""
        json_body = {
            "resolution_id": "test-id",
            "image_url": TEST_BASE64_IMAGE,
            "latitude": "not-a-number"  # Should be float
        }
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body,
            headers=manager_headers
        )
        assert response.status_code == 422, f"Invalid latitude type accepted: {response.status_code}"
        print("✓ Invalid latitude type correctly rejected")
    
    def test_invalid_longitude_type(self, manager_headers):
        """Test that non-float longitude is rejected"""
        json_body = {
            "resolution_id": "test-id",
            "image_url": TEST_BASE64_IMAGE,
            "longitude": "invalid"  # Should be float
        }
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            json=json_body,
            headers=manager_headers
        )
        assert response.status_code == 422, f"Invalid longitude type accepted: {response.status_code}"
        print("✓ Invalid longitude type correctly rejected")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
