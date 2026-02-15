"""Test Direct RM Approval Feature for Failed Audits
Tests the new feature where retail heads can approve failed audits directly from 'pending' status
when AI misreads the serial number. The audit should be marked as 'Approved by RM'.
"""
import pytest
import requests
import os
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
MONGO_URL = "mongodb://localhost:27017"
DB_NAME = "test_database"


class TestDirectRMApprovalFeature:
    """Tests for retail head direct approval of pending failed audits"""
    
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
    
    def test_head_can_view_pending_failed_audits(self, head_headers):
        """Test that retail head can view failed audits with 'pending' status"""
        response = requests.get(f"{BASE_URL}/api/head/failed-audits", headers=head_headers)
        assert response.status_code == 200, f"Failed to get failed audits: {response.text}"
        
        data = response.json()
        assert 'failedAudits' in data, "Response missing 'failedAudits' field"
        assert 'totalPending' in data, "Response missing 'totalPending' field"
        
        # Check that pending audits exist
        pending_audits = [a for a in data['failedAudits'] if a.get('status') == 'pending']
        print(f"✓ Found {len(pending_audits)} pending audits")
        print(f"✓ Total pending count in response: {data['totalPending']}")
    
    def test_head_stats_show_pending_count(self, head_headers):
        """Test that stats endpoint shows pending audit count"""
        response = requests.get(f"{BASE_URL}/api/head/failed-audits/stats", headers=head_headers)
        assert response.status_code == 200, f"Failed to get stats: {response.text}"
        
        data = response.json()
        assert 'pending' in data, "Stats missing 'pending' field"
        assert 'awaitingReview' in data, "Stats missing 'awaitingReview' field"
        assert 'totalUnresolved' in data, "Stats missing 'totalUnresolved' field"
        
        print(f"✓ Stats: pending={data['pending']}, awaitingReview={data['awaitingReview']}, totalUnresolved={data['totalUnresolved']}")
    
    def test_direct_approval_from_pending_status(self, head_headers):
        """Test POST /api/head/failed-audits/review with action='approve' for pending status audit"""
        # First get a pending audit to approve
        failed_audits_response = requests.get(f"{BASE_URL}/api/head/failed-audits", headers=head_headers)
        data = failed_audits_response.json()
        
        pending_audits = [a for a in data['failedAudits'] if a.get('status') == 'pending']
        if len(pending_audits) == 0:
            pytest.skip("No pending audits available for testing direct approval")
        
        # Pick the first pending audit to approve
        audit_to_approve = pending_audits[0]
        resolution_id = audit_to_approve['id']
        
        print(f"Testing direct approval for resolution: {resolution_id}")
        
        # Approve directly from pending status
        response = requests.post(
            f"{BASE_URL}/api/head/failed-audits/review",
            headers=head_headers,
            params={
                "resolution_id": resolution_id,
                "action": "approve",
                "note": "TEST: Serial number visible, AI misread"
            }
        )
        
        assert response.status_code == 200, f"Direct approval failed: {response.text}"
        
        result = response.json()
        assert result.get('success') == True, f"Expected success=True, got: {result}"
        assert result.get('newStatus') == 'approved', f"Expected status='approved', got: {result.get('newStatus')}"
        assert result.get('approvalType') == 'direct_rm_verification', f"Expected approvalType='direct_rm_verification', got: {result.get('approvalType')}"
        
        print(f"✓ Direct approval successful: {result}")
        
        # Store the resolution_id for subsequent tests
        self.__class__.approved_resolution_id = resolution_id
        self.__class__.audit_task_id = audit_to_approve.get('auditTaskId')
        self.__class__.mobile_id = audit_to_approve.get('mobileId')
        self.__class__.store_id = audit_to_approve.get('storeId')
        self.__class__.audit_date = audit_to_approve.get('auditDate')
    
    def test_approved_audit_has_directApprovalByRM_flag(self):
        """Verify that after direct approval, directApprovalByRM is set to true in DB"""
        async def check_db():
            client = AsyncIOMotorClient(MONGO_URL)
            db = client[DB_NAME]
            
            resolution = await db.failed_audit_resolutions.find_one(
                {"id": self.__class__.approved_resolution_id},
                {"_id": 0}
            )
            
            client.close()
            return resolution
        
        resolution = asyncio.get_event_loop().run_until_complete(check_db())
        
        assert resolution is not None, "Resolution not found in database"
        assert resolution.get('status') == 'approved', f"Expected status='approved', got: {resolution.get('status')}"
        assert resolution.get('directApprovalByRM') == True, f"Expected directApprovalByRM=True, got: {resolution.get('directApprovalByRM')}"
        
        print(f"✓ directApprovalByRM flag is True in database")
    
    def test_approved_audit_has_correct_approvalType(self):
        """Verify that after direct approval, approvalType is 'direct_rm_verification'"""
        async def check_db():
            client = AsyncIOMotorClient(MONGO_URL)
            db = client[DB_NAME]
            
            resolution = await db.failed_audit_resolutions.find_one(
                {"id": self.__class__.approved_resolution_id},
                {"_id": 0}
            )
            
            client.close()
            return resolution
        
        resolution = asyncio.get_event_loop().run_until_complete(check_db())
        
        assert resolution is not None, "Resolution not found in database"
        assert resolution.get('approvalType') == 'direct_rm_verification', \
            f"Expected approvalType='direct_rm_verification', got: {resolution.get('approvalType')}"
        
        print(f"✓ approvalType is 'direct_rm_verification' in database")
    
    def test_mobile_audit_task_verification_status_updated(self):
        """Verify that mobile_audit_tasks.submittedImages verification status is updated"""
        async def check_db():
            client = AsyncIOMotorClient(MONGO_URL)
            db = client[DB_NAME]
            
            # Find the audit task
            audit_task = await db.mobile_audit_tasks.find_one(
                {
                    "storeId": self.__class__.store_id,
                    "date": self.__class__.audit_date,
                    "submittedImages.mobileId": self.__class__.mobile_id
                },
                {"_id": 0}
            )
            
            client.close()
            return audit_task
        
        audit_task = asyncio.get_event_loop().run_until_complete(check_db())
        
        if audit_task is None:
            pytest.skip("Audit task not found - may not exist for this test data")
        
        # Find the submitted image for our mobile
        submitted_image = None
        for img in audit_task.get('submittedImages', []):
            if img.get('mobileId') == self.__class__.mobile_id:
                submitted_image = img
                break
        
        assert submitted_image is not None, "Submitted image not found for mobile"
        
        verification = submitted_image.get('verification', {})
        assert verification.get('status') == 'verified', \
            f"Expected verification.status='verified', got: {verification.get('status')}"
        assert verification.get('manuallyApproved') == True, \
            f"Expected manuallyApproved=True, got: {verification.get('manuallyApproved')}"
        assert verification.get('approvalType') == 'direct_rm_verification', \
            f"Expected verification.approvalType='direct_rm_verification', got: {verification.get('approvalType')}"
        
        print(f"✓ mobile_audit_tasks verification status updated correctly")
        print(f"  - status: {verification.get('status')}")
        print(f"  - manuallyApproved: {verification.get('manuallyApproved')}")
        print(f"  - approvalType: {verification.get('approvalType')}")
    
    def test_approved_audit_no_longer_in_pending_list(self, head_headers):
        """Verify that approved audit is no longer returned in failed audits list"""
        response = requests.get(f"{BASE_URL}/api/head/failed-audits", headers=head_headers)
        data = response.json()
        
        # Check that the approved resolution is not in the list
        found_ids = [a['id'] for a in data['failedAudits']]
        assert self.__class__.approved_resolution_id not in found_ids, \
            f"Approved resolution {self.__class__.approved_resolution_id} should not be in failed audits list"
        
        print(f"✓ Approved resolution no longer in pending/failed audits list")


class TestDirectApprovalValidation:
    """Tests for validation and error handling in direct approval"""
    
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
    
    @pytest.fixture(scope="class")
    def manager_token(self):
        """Get manager authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        return response.json().get("token")
    
    @pytest.fixture(scope="class")
    def manager_headers(self, manager_token):
        return {"Authorization": f"Bearer {manager_token}"}
    
    def test_invalid_action_returns_400(self, head_headers):
        """Test that invalid action parameter returns 400 error"""
        # First get a valid pending resolution ID
        response = requests.get(f"{BASE_URL}/api/head/failed-audits", headers=head_headers)
        data = response.json()
        pending_audits = [a for a in data.get('failedAudits', []) if a.get('status') == 'pending']
        
        if len(pending_audits) == 0:
            pytest.skip("No pending audits to test invalid action")
        
        valid_resolution_id = pending_audits[0]['id']
        
        response = requests.post(
            f"{BASE_URL}/api/head/failed-audits/review",
            headers=head_headers,
            params={
                "resolution_id": valid_resolution_id,
                "action": "invalid_action"
            }
        )
        
        assert response.status_code == 400, f"Expected 400 for invalid action, got {response.status_code}"
        print("✓ Invalid action correctly returns 400")
    
    def test_nonexistent_resolution_returns_404(self, head_headers):
        """Test that non-existent resolution returns 404"""
        response = requests.post(
            f"{BASE_URL}/api/head/failed-audits/review",
            headers=head_headers,
            params={
                "resolution_id": "nonexistent-resolution-id",
                "action": "approve"
            }
        )
        
        assert response.status_code == 404, f"Expected 404 for non-existent resolution, got {response.status_code}"
        print("✓ Non-existent resolution correctly returns 404")
    
    def test_manager_cannot_use_head_review_endpoint(self, manager_headers):
        """Test that manager role cannot access head review endpoint"""
        response = requests.post(
            f"{BASE_URL}/api/head/failed-audits/review",
            headers=manager_headers,
            params={
                "resolution_id": "any-id",
                "action": "approve"
            }
        )
        
        assert response.status_code == 403, f"Expected 403 for manager accessing head endpoint, got {response.status_code}"
        print("✓ Manager correctly blocked from head review endpoint")
    
    def test_unauthenticated_request_returns_401(self):
        """Test that unauthenticated request returns 401"""
        response = requests.post(
            f"{BASE_URL}/api/head/failed-audits/review",
            params={
                "resolution_id": "any-id",
                "action": "approve"
            }
        )
        
        assert response.status_code in [401, 403], f"Expected 401/403 for unauthenticated request, got {response.status_code}"
        print("✓ Unauthenticated request correctly blocked")


class TestApprovalTypeDifferentiation:
    """Tests to verify different approval types are tracked correctly"""
    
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
    
    def test_approval_from_resolution_submitted_has_different_type(self, head_headers):
        """Test that approval from resolution_submitted status has approvalType='resolution_reviewed'"""
        # Get all audits
        response = requests.get(f"{BASE_URL}/api/head/failed-audits", headers=head_headers)
        data = response.json()
        
        # Find a resolution_submitted audit
        resolution_submitted_audits = [a for a in data['failedAudits'] if a.get('status') == 'resolution_submitted']
        
        if len(resolution_submitted_audits) == 0:
            pytest.skip("No resolution_submitted audits available for testing")
        
        audit = resolution_submitted_audits[0]
        
        # Approve it
        approve_response = requests.post(
            f"{BASE_URL}/api/head/failed-audits/review",
            headers=head_headers,
            params={
                "resolution_id": audit['id'],
                "action": "approve",
                "note": "TEST: Resolution image verified"
            }
        )
        
        assert approve_response.status_code == 200, f"Approval failed: {approve_response.text}"
        result = approve_response.json()
        
        # For resolution_submitted audits, approvalType should be 'resolution_reviewed' not 'direct_rm_verification'
        # This is because there was a resolution image submitted by the manager
        assert result.get('approvalType') == 'resolution_reviewed', \
            f"Expected approvalType='resolution_reviewed' for resolution_submitted, got: {result.get('approvalType')}"
        
        print(f"✓ Approval from resolution_submitted has approvalType='resolution_reviewed'")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
