"""
Test P2 Fixes - Iteration 17
1. Manager pending resolutions includes 'pending', 'rejected', AND 'resolution_submitted' statuses
2. Geo-fencing is enforced on resolution submissions (700m radius)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestP2ManagerPendingResolutions:
    """Tests for GET /api/manager/pending-resolutions returning all actionable statuses"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as manager before each test"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        self.manager_token = response.json()['token']
        self.headers = {"Authorization": f"Bearer {self.manager_token}"}
    
    def test_manager_pending_resolutions_endpoint_exists(self):
        """Test that the endpoint exists and returns 200"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        assert response.status_code == 200, f"Endpoint returned {response.status_code}: {response.text}"
        data = response.json()
        assert 'resolutions' in data, "Response should contain 'resolutions' key"
        assert 'count' in data, "Response should contain 'count' key"
        print(f"✓ Endpoint returns {data['count']} resolutions")
    
    def test_manager_pending_resolutions_includes_pending_status(self):
        """Test that resolutions with 'pending' status are included"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        
        pending_items = [r for r in data['resolutions'] if r.get('status') == 'pending']
        assert len(pending_items) > 0, "Should include resolutions with 'pending' status"
        
        # Verify test data is included
        test_pending = [r for r in pending_items if 'TEST_P2_PENDING' in r.get('expectedSerial', '')]
        assert len(test_pending) > 0, "Test pending resolution should be present"
        print(f"✓ Found {len(pending_items)} pending resolutions")
    
    def test_manager_pending_resolutions_includes_rejected_status(self):
        """Test that resolutions with 'rejected' status are included"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        
        rejected_items = [r for r in data['resolutions'] if r.get('status') == 'rejected']
        assert len(rejected_items) > 0, "Should include resolutions with 'rejected' status"
        
        # Verify test data is included
        test_rejected = [r for r in rejected_items if 'TEST_P2_REJECTED' in r.get('expectedSerial', '')]
        assert len(test_rejected) > 0, "Test rejected resolution should be present"
        print(f"✓ Found {len(rejected_items)} rejected resolutions")
    
    def test_manager_pending_resolutions_includes_resolution_submitted_status(self):
        """Test that resolutions with 'resolution_submitted' status are included (P2 FIX)"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        
        submitted_items = [r for r in data['resolutions'] if r.get('status') == 'resolution_submitted']
        assert len(submitted_items) > 0, "Should include resolutions with 'resolution_submitted' status - THIS IS THE P2 FIX"
        
        # Verify test data is included
        test_submitted = [r for r in submitted_items if 'TEST_P2_SUBMITTED' in r.get('expectedSerial', '')]
        assert len(test_submitted) > 0, "Test resolution_submitted resolution should be present"
        print(f"✓ P2 FIX VERIFIED: Found {len(submitted_items)} resolution_submitted resolutions")
    
    def test_manager_pending_resolutions_response_structure(self):
        """Verify each resolution has expected fields"""
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        
        assert len(data['resolutions']) > 0, "Should have at least one resolution"
        
        resolution = data['resolutions'][0]
        expected_fields = ['id', 'storeId', 'status', 'expectedSerial', 'modelName', 'auditDate']
        for field in expected_fields:
            assert field in resolution, f"Resolution should contain '{field}' field"
        
        print(f"✓ Resolution structure validated with fields: {list(resolution.keys())}")


class TestP2GeoFencingEnforcement:
    """Tests for geo-fencing on POST /api/manager/submit-resolution (700m radius)"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login as manager and get pending resolution"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        self.manager_token = response.json()['token']
        self.headers = {"Authorization": f"Bearer {self.manager_token}"}
        
        # Get store coordinates for STR001 (Downtown Store)
        # From DB: latitude=28.6139, longitude=77.209
        self.store_lat = 28.6139
        self.store_lon = 77.209
        
        # Get a pending resolution to test with
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        resolutions = response.json().get('resolutions', [])
        self.pending_resolution = next(
            (r for r in resolutions if r.get('status') in ['pending', 'rejected']),
            None
        )
    
    def test_geofence_accepts_location_within_700m(self):
        """Test that submission is accepted when within 700m of store"""
        if not self.pending_resolution:
            pytest.skip("No pending/rejected resolution available for testing")
        
        # Location within 200m of store (very close)
        close_lat = self.store_lat + 0.001  # ~111m north
        close_lon = self.store_lon + 0.001  # ~100m east (at this latitude)
        
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            headers=self.headers,
            json={
                "resolution_id": self.pending_resolution['id'],
                "image_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                "note": "Test submission within geo-fence",
                "latitude": close_lat,
                "longitude": close_lon
            }
        )
        
        # Should succeed (200) - within geo-fence
        assert response.status_code == 200, f"Should accept submission within 700m, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get('success') == True, "Should return success=True"
        print(f"✓ Submission accepted within geo-fence: distance ~{200}m")
    
    def test_geofence_rejects_location_beyond_700m(self):
        """Test that submission is REJECTED when >700m from store (P2 FIX)"""
        # First, get a fresh pending resolution (one that hasn't been submitted yet)
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        resolutions = response.json().get('resolutions', [])
        pending_resolution = next(
            (r for r in resolutions if r.get('status') in ['pending', 'rejected']),
            None
        )
        
        if not pending_resolution:
            pytest.skip("No pending/rejected resolution available for testing")
        
        # Location approximately 1000m away from store (beyond 700m limit)
        # 0.01 degrees latitude ≈ 1.11 km
        far_lat = self.store_lat + 0.01  
        far_lon = self.store_lon
        
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            headers=self.headers,
            json={
                "resolution_id": pending_resolution['id'],
                "image_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                "note": "Test submission outside geo-fence",
                "latitude": far_lat,
                "longitude": far_lon
            }
        )
        
        # Should be REJECTED (400) - outside geo-fence
        assert response.status_code == 400, f"P2 FIX: Should REJECT submission >700m from store, got {response.status_code}"
        
        # Verify error message mentions geo-fence/distance
        data = response.json()
        detail = data.get('detail', '')
        assert '700' in detail or 'meters' in detail.lower() or 'distance' in detail.lower(), \
            f"Error should mention geo-fence limit. Got: {detail}"
        
        print(f"✓ P2 FIX VERIFIED: Geo-fence enforcement rejected submission >700m away")
        print(f"  Error message: {detail}")
    
    def test_geofence_shows_correct_distance_in_error(self):
        """Test that rejection error shows the actual distance"""
        # Create new test resolution for this test
        response = requests.get(f"{BASE_URL}/api/manager/pending-resolutions", headers=self.headers)
        resolutions = response.json().get('resolutions', [])
        pending_resolution = next(
            (r for r in resolutions if r.get('status') in ['pending', 'rejected']),
            None
        )
        
        if not pending_resolution:
            pytest.skip("No pending/rejected resolution available for testing")
        
        # Location approximately 1000m away
        far_lat = self.store_lat + 0.01  # ~1.1km north
        far_lon = self.store_lon
        
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            headers=self.headers,
            json={
                "resolution_id": pending_resolution['id'],
                "image_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                "latitude": far_lat,
                "longitude": far_lon
            }
        )
        
        # Should be rejected
        assert response.status_code == 400, f"Should reject: got {response.status_code}"
        
        detail = response.json().get('detail', '')
        # Error message format: "You must be within 700 meters of the store to submit. Current distance: XXXX meters"
        # Extract "Current distance: XXXX meters" part
        import re
        current_distance_match = re.search(r'Current distance:\s*(\d+)\s*meters', detail)
        if current_distance_match:
            distance = int(current_distance_match.group(1))
            assert distance > 700, f"Reported current distance ({distance}m) should be > 700m"
            print(f"✓ Error shows calculated current distance: {distance}m")
        else:
            # Just verify the error mentions distance/meters
            assert 'meters' in detail.lower(), f"Error should mention distance. Got: {detail}"
            print(f"✓ Geo-fence rejection: {detail}")


class TestP2AccessControl:
    """Verify access control on resolution endpoints"""
    
    def test_pending_resolutions_requires_manager_role(self):
        """Test that non-managers cannot access pending resolutions"""
        # Login as admin
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        admin_token = response.json()['token']
        
        # Try to access manager endpoint
        response = requests.get(
            f"{BASE_URL}/api/manager/pending-resolutions",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        assert response.status_code == 403, f"Admin should be denied: got {response.status_code}"
        print("✓ Manager endpoint correctly rejects non-manager users")
    
    def test_submit_resolution_requires_manager_role(self):
        """Test that non-managers cannot submit resolutions"""
        # Login as admin
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        admin_token = response.json()['token']
        
        # Try to submit as admin
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-resolution",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "resolution_id": "fake-id",
                "image_url": "data:image/png;base64,test",
                "latitude": 28.6139,
                "longitude": 77.209
            }
        )
        
        assert response.status_code == 403, f"Admin should be denied: got {response.status_code}"
        print("✓ Submit resolution endpoint correctly rejects non-manager users")
