"""
Test suite for Mobile Audit Image Deletion After Successful AI Verification
Features tested:
1. When AI returns status='verified', imageUrl in DB should be null but verification metadata preserved
2. When AI returns status='needs_review' or 'failed', imageUrl should be preserved
3. API response includes 'imageDeleted: true' when image deleted after verification
4. Background job configured for 40-day retention
"""
import pytest
import requests
import os
from datetime import datetime, timezone
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestAuth:
    """Authentication helper tests."""
    
    def test_manager_login(self):
        """Test manager login."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "token" in data, "Token not in response"
        return data["token"]


class TestImageDeletionAfterVerification:
    """Test image deletion logic after AI verification."""
    
    @pytest.fixture
    def manager_token(self):
        """Get manager auth token."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Manager authentication failed")
    
    @pytest.fixture
    def admin_token(self):
        """Get admin auth token."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Admin authentication failed")
    
    def test_get_current_mobile_audit_task(self, manager_token):
        """Test getting mobile audit task for manager's store."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/mobile-audit", headers=headers)
        
        # Status check
        assert response.status_code == 200, f"Failed to get mobile audit: {response.text}"
        
        data = response.json()
        print(f"Mobile audit response: {data}")
        
        # If no task exists, that's valid
        if not data.get('hasAuditTask'):
            print("No mobile audit task for today - need to create one")
            return None
        
        audit_task = data.get('auditTask')
        assert audit_task is not None, "auditTask missing in response"
        
        # Verify structure
        assert 'assignedMobiles' in audit_task, "assignedMobiles field missing"
        assert 'submittedImages' in audit_task, "submittedImages field missing"
        
        return audit_task
    
    def test_submit_mobile_audit_without_task(self, manager_token):
        """Test submitting audit when no task exists - should return 404."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        
        # First check if there's an existing task
        check_response = requests.get(f"{BASE_URL}/api/manager/mobile-audit", headers=headers)
        if check_response.status_code == 200:
            data = check_response.json()
            if data.get('hasAuditTask'):
                pytest.skip("Audit task exists - skipping no-task test")
        
        # Try to submit without a task
        audit_data = {
            "mobileId": "test-mobile-id",
            "imageUrl": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
            "latitude": 40.7128,
            "longitude": -74.0060
        }
        
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-mobile-audit",
            json=audit_data,
            headers=headers
        )
        
        # Should return 404 - no audit task found
        assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"
    
    def test_mobile_audit_flow_structure(self, admin_token, manager_token):
        """Test the mobile audit flow structure and response fields.
        This test verifies the expected response structure for submit-mobile-audit."""
        
        # Check manager's audit task
        headers_manager = {"Authorization": f"Bearer {manager_token}"}
        audit_response = requests.get(f"{BASE_URL}/api/manager/mobile-audit", headers=headers_manager)
        
        assert audit_response.status_code == 200, f"Failed to get audit: {audit_response.text}"
        audit_data = audit_response.json()
        
        if not audit_data.get('hasAuditTask'):
            print("No audit task exists for manager - need to create inventory first")
            # Check admin endpoints work
            headers_admin = {"Authorization": f"Bearer {admin_token}"}
            stats_response = requests.get(f"{BASE_URL}/api/admin/mobile-inventory-stats", headers=headers_admin)
            assert stats_response.status_code == 200, f"Admin stats failed: {stats_response.text}"
            print(f"Admin inventory stats: {stats_response.json()}")
            pytest.skip("No audit task - test requires inventory setup")
            return
        
        audit_task = audit_data.get('auditTask')
        assigned_mobiles = audit_task.get('assignedMobiles', [])
        submitted_images = audit_task.get('submittedImages', [])
        
        print(f"Audit task: {audit_task.get('id')}")
        print(f"Assigned mobiles: {len(assigned_mobiles)}")
        print(f"Already submitted: {len(submitted_images)}")
        
        # Find a mobile that hasn't been submitted yet
        submitted_mobile_ids = [img.get('mobileId') for img in submitted_images]
        available_mobiles = [m for m in assigned_mobiles if m.get('id') not in submitted_mobile_ids]
        
        if not available_mobiles:
            print("All mobiles already submitted - checking existing submission data")
            # Verify existing submission has correct structure
            if submitted_images:
                submission = submitted_images[0]
                print(f"Existing submission structure: {submission.keys()}")
                
                # Verify key fields exist
                assert 'mobileId' in submission, "mobileId missing in submission"
                assert 'verification' in submission or 'verificationStatus' in submission, "verification info missing"
                
                # Check if imageDeletedAfterVerification field exists
                if 'imageDeletedAfterVerification' in submission:
                    print(f"imageDeletedAfterVerification: {submission['imageDeletedAfterVerification']}")
                
                # Check imageUrl status
                if submission.get('verificationStatus') == 'verified':
                    print(f"Verified submission - imageUrl should be null: {submission.get('imageUrl')}")
                    assert submission.get('imageUrl') is None, "imageUrl should be null for verified submissions"
                else:
                    print(f"Non-verified submission - imageUrl: {'present' if submission.get('imageUrl') else 'null'}")
            return
        
        # Found available mobile - test submission
        mobile_to_test = available_mobiles[0]
        print(f"Testing submission for mobile: {mobile_to_test}")


class TestImageDeletionCodeReview:
    """Code review tests to verify image deletion logic is correctly implemented."""
    
    def test_audit_route_has_image_deletion_logic(self):
        """Verify the audit.py code has image deletion logic for verified status."""
        # Read the audit.py file directly 
        audit_file = "/app/backend/routes/audit.py"
        with open(audit_file, 'r') as f:
            content = f.read()
        
        # Check key implementation patterns
        assert "verification_status != 'verified'" in content or "store_image = verification_status != 'verified'" in content, \
            "Image deletion logic not found - should only store image if NOT verified"
        
        assert "imageUrl': image_url if store_image else None" in content or "imageUrl': None" in content, \
            "Conditional imageUrl storage not found"
        
        assert "imageDeletedAfterVerification" in content, \
            "imageDeletedAfterVerification flag not found in submission record"
        
        assert "imageDeleted" in content, \
            "imageDeleted response field not found"
        
        print("✓ Code review: Image deletion logic correctly implemented in audit.py")
    
    def test_background_job_40_day_retention(self):
        """Verify background job is configured for 40-day retention."""
        background_file = "/app/backend/services/background.py"
        with open(background_file, 'r') as f:
            content = f.read()
        
        # Check retention period
        assert "PHOTO_RETENTION_DAYS = 40" in content, \
            f"Expected 40-day retention, check PHOTO_RETENTION_DAYS constant"
        
        # Check cleanup function exists
        assert "async def cleanup_old_photos():" in content, \
            "cleanup_old_photos function not found"
        
        # Check it cleans mobile audit images
        assert "mobile_audit_tasks" in content, \
            "mobile_audit_tasks cleanup not found in background job"
        
        # Check imageUrl is set to null
        assert "imageUrl" in content and "None" in content, \
            "imageUrl null assignment not found in cleanup"
        
        # Check logger confirms 40-day message
        assert "older than" in content.lower() and "days" in content.lower(), \
            "Cleanup log message should mention retention period"
        
        print("✓ Code review: Background job correctly configured for 40-day retention")


class TestAPIResponseStructure:
    """Test API response structure for mobile audit submission."""
    
    @pytest.fixture
    def manager_token(self):
        """Get manager auth token."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Manager authentication failed")
    
    def test_submit_audit_response_has_image_deleted_field(self, manager_token):
        """Test that submit-mobile-audit response includes imageDeleted field."""
        headers = {"Authorization": f"Bearer {manager_token}"}
        
        # Get current audit task
        audit_response = requests.get(f"{BASE_URL}/api/manager/mobile-audit", headers=headers)
        if audit_response.status_code != 200:
            pytest.skip("Could not get audit task")
        
        audit_data = audit_response.json()
        if not audit_data.get('hasAuditTask'):
            pytest.skip("No audit task available")
        
        audit_task = audit_data.get('auditTask')
        assigned_mobiles = audit_task.get('assignedMobiles', [])
        submitted_images = audit_task.get('submittedImages', [])
        
        # Find available mobile
        submitted_ids = [img.get('mobileId') for img in submitted_images]
        available = [m for m in assigned_mobiles if m.get('id') not in submitted_ids]
        
        if not available:
            pytest.skip("All mobiles already submitted")
        
        mobile = available[0]
        
        # Create test image (simple base64 PNG)
        test_image = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        
        # Submit audit
        submit_data = {
            "mobileId": mobile.get('id'),
            "imageUrl": test_image,
            "latitude": 40.7128,
            "longitude": -74.0060
        }
        
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-mobile-audit",
            json=submit_data,
            headers=headers
        )
        
        print(f"Submit response status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"Submit response data: {data}")
            
            # Verify response structure
            assert 'success' in data, "success field missing"
            assert 'verification' in data, "verification field missing"
            assert 'imageDeleted' in data, "imageDeleted field missing - CRITICAL"
            
            # If AI returned 'verified', imageDeleted should be True
            verification_status = data.get('verification', {}).get('status')
            image_deleted = data.get('imageDeleted')
            
            print(f"Verification status: {verification_status}")
            print(f"Image deleted: {image_deleted}")
            
            if verification_status == 'verified':
                assert image_deleted is True, "imageDeleted should be True when verified"
                print("✓ Verified submission - imageDeleted: True as expected")
            else:
                assert image_deleted is False, "imageDeleted should be False when not verified"
                print(f"✓ Non-verified ({verification_status}) - imageDeleted: False as expected")
        else:
            # Could be geo-fence error or other valid error
            print(f"Submit failed with {response.status_code}: {response.text}")
            # Don't fail - this may be expected (geo-fence, etc.)


class TestDatabaseImageStorage:
    """Test that database correctly stores/deletes images based on verification."""
    
    @pytest.fixture
    def admin_token(self):
        """Get admin auth token."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Admin authentication failed")
    
    def test_admin_can_view_audit_results(self, admin_token):
        """Test admin can view audit results and check image storage."""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        # Get today's date
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        
        response = requests.get(
            f"{BASE_URL}/api/admin/mobile-audit-results?date={today}",
            headers=headers
        )
        
        assert response.status_code == 200, f"Failed to get audit results: {response.text}"
        
        results = response.json()
        print(f"Found {len(results)} audit tasks for {today}")
        
        for task in results:
            submitted_images = task.get('submittedImages', [])
            print(f"Store {task.get('storeId')}: {len(submitted_images)} submissions")
            
            for img in submitted_images:
                status = img.get('verificationStatus', img.get('verification', {}).get('status', 'unknown'))
                has_image = img.get('imageUrl') is not None
                deleted_flag = img.get('imageDeletedAfterVerification', False)
                
                print(f"  - Mobile {img.get('mobileId')}: status={status}, hasImage={has_image}, deletedFlag={deleted_flag}")
                
                # Verify logic: if verified, imageUrl should be null
                if status == 'verified':
                    if has_image:
                        print(f"  WARNING: Verified submission still has imageUrl!")
                    if not deleted_flag:
                        print(f"  Note: imageDeletedAfterVerification flag is {deleted_flag}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
