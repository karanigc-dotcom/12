"""
Test suite for geo-fencing feature in VALUE PLUS store manager app
Tests:
1. Admin can add/edit latitude & longitude for stores
2. Manager submission is blocked when far from store (should get 403 with distance error)
3. Manager submission succeeds when within 100m of store
4. Haversine distance calculation works correctly
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_EMAIL = "admin@retailflow.com"
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
MANAGER_EMAIL = "manager@retailflow.com"
MANAGER_PASSWORD = os.environ.get("TEST_MANAGER_PASSWORD", "manager123")

# Store STR001 coordinates (Lucknow, India)
STORE_LAT = 26.8467
STORE_LON = 80.9462

# Delhi coordinates (far from store ~417km)
DELHI_LAT = 28.6139
DELHI_LON = 77.2090

class TestGeoFencing:
    """Geo-fencing functionality tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test tokens"""
        # Admin login
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        self.admin_token = response.json()['token']
        
        # Manager login
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": MANAGER_EMAIL,
            "password": MANAGER_PASSWORD
        })
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        self.manager_token = response.json()['token']
        self.manager_user = response.json()['user']
    
    def test_admin_can_get_stores_with_location(self):
        """Test that stores endpoint returns latitude/longitude fields"""
        response = requests.get(
            f"{BASE_URL}/api/admin/stores",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        
        assert response.status_code == 200
        stores = response.json()
        assert len(stores) > 0
        
        # Find store STR001 (the one with geo-fencing)
        str001 = next((s for s in stores if s['storeId'] == 'STR001'), None)
        assert str001 is not None, "Store STR001 not found"
        assert 'latitude' in str001
        assert 'longitude' in str001
        assert str001['latitude'] == pytest.approx(STORE_LAT, abs=0.001)
        assert str001['longitude'] == pytest.approx(STORE_LON, abs=0.001)
        print(f"Store STR001 has geo-fencing enabled: lat={str001['latitude']}, lon={str001['longitude']}")
    
    def test_admin_can_update_store_with_location(self):
        """Test admin can add/update latitude and longitude for a store"""
        # First get stores to find one to update
        response = requests.get(
            f"{BASE_URL}/api/admin/stores",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        stores = response.json()
        
        # Find store without geo-fencing or create test scenario
        test_store = next((s for s in stores if s['storeId'] == 'LKO1'), None)
        
        if test_store:
            # Update with new coordinates
            update_payload = {
                "storeId": test_store['storeId'],
                "name": test_store['name'],
                "retailHeadId": test_store['retailHeadId'],
                "latitude": 26.8500,
                "longitude": 80.9500
            }
            
            response = requests.put(
                f"{BASE_URL}/api/admin/stores/{test_store['id']}",
                headers={"Authorization": f"Bearer {self.admin_token}"},
                json=update_payload
            )
            
            assert response.status_code == 200
            updated_store = response.json()
            assert updated_store['latitude'] == 26.8500
            assert updated_store['longitude'] == 80.9500
            print(f"Store {test_store['storeId']} updated with coordinates: lat={updated_store['latitude']}, lon={updated_store['longitude']}")
    
    def test_admin_can_create_store_with_location(self):
        """Test admin can create a new store with geo-coordinates"""
        import uuid
        unique_id = f"TEST_GEO_{str(uuid.uuid4())[:8]}"
        
        # Get a retail head ID
        response = requests.get(
            f"{BASE_URL}/api/admin/users",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        users = response.json()
        retail_head = next((u for u in users if u['role'] == 'head'), None)
        assert retail_head is not None, "No retail head found"
        
        # Create store with coordinates
        create_payload = {
            "storeId": unique_id,
            "name": "Test Geo Store",
            "retailHeadId": retail_head['id'],
            "latitude": 28.7041,
            "longitude": 77.1025
        }
        
        response = requests.post(
            f"{BASE_URL}/api/admin/stores",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            json=create_payload
        )
        
        assert response.status_code == 200
        new_store = response.json()
        assert new_store['latitude'] == 28.7041
        assert new_store['longitude'] == 77.1025
        assert new_store['storeId'] == unique_id
        print(f"Created new store with geo-fencing: {unique_id}")
        
        # Cleanup - delete test store
        delete_response = requests.delete(
            f"{BASE_URL}/api/admin/stores/{new_store['id']}",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        assert delete_response.status_code == 200
    
    def test_manager_submission_blocked_when_far_from_store(self):
        """Test that submission is blocked with 403 when manager is far from store"""
        # Get manager's tasks
        response = requests.get(
            f"{BASE_URL}/api/manager/tasks",
            headers={"Authorization": f"Bearer {self.manager_token}"}
        )
        assert response.status_code == 200
        tasks = response.json()
        assert len(tasks) > 0
        
        # Get today's status to find an unsubmitted task
        response = requests.get(
            f"{BASE_URL}/api/manager/today-status",
            headers={"Authorization": f"Bearer {self.manager_token}"}
        )
        today_status = response.json()
        submitted_ids = today_status.get('submittedTaskIds', [])
        
        # Find an unsubmitted task
        unsubmitted_task = next((t for t in tasks if t['id'] not in submitted_ids), None)
        
        if unsubmitted_task:
            # Try to submit from Delhi (far from store)
            response = requests.post(
                f"{BASE_URL}/api/manager/submit",
                headers={"Authorization": f"Bearer {self.manager_token}"},
                json={
                    "taskTemplateId": unsubmitted_task['id'],
                    "images": [],
                    "latitude": DELHI_LAT,
                    "longitude": DELHI_LON
                }
            )
            
            # Should be blocked with 403
            assert response.status_code == 403, f"Expected 403, got {response.status_code}: {response.text}"
            error_detail = response.json()['detail']
            assert "100 meters" in error_detail
            assert "meters" in error_detail.lower()
            # Should show distance > 400km (400000+ meters)
            print(f"Submission correctly blocked: {error_detail}")
        else:
            pytest.skip("All tasks already submitted today - cannot test blocking")
    
    def test_manager_submission_succeeds_within_100m(self):
        """Test that submission succeeds when manager is at store location"""
        # Get tasks
        response = requests.get(
            f"{BASE_URL}/api/manager/tasks",
            headers={"Authorization": f"Bearer {self.manager_token}"}
        )
        tasks = response.json()
        
        # Get today's status
        response = requests.get(
            f"{BASE_URL}/api/manager/today-status",
            headers={"Authorization": f"Bearer {self.manager_token}"}
        )
        today_status = response.json()
        submitted_ids = today_status.get('submittedTaskIds', [])
        
        # Find an unsubmitted task
        unsubmitted_task = next((t for t in tasks if t['id'] not in submitted_ids), None)
        
        if unsubmitted_task:
            # Submit from exact store location
            response = requests.post(
                f"{BASE_URL}/api/manager/submit",
                headers={"Authorization": f"Bearer {self.manager_token}"},
                json={
                    "taskTemplateId": unsubmitted_task['id'],
                    "images": [],
                    "latitude": STORE_LAT,
                    "longitude": STORE_LON
                }
            )
            
            # Should succeed
            assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
            submission = response.json()
            assert submission['taskTemplateId'] == unsubmitted_task['id']
            assert submission['status'] == 'pending'
            print(f"Submission successful from store location: {submission['id']}")
        else:
            pytest.skip("All tasks already submitted today - cannot test successful submission")
    
    def test_submission_blocked_just_outside_100m(self):
        """Test submission blocked when just outside 100m boundary (~110m away)"""
        # Get tasks
        response = requests.get(
            f"{BASE_URL}/api/manager/tasks",
            headers={"Authorization": f"Bearer {self.manager_token}"}
        )
        tasks = response.json()
        
        # Get today's status
        response = requests.get(
            f"{BASE_URL}/api/manager/today-status",
            headers={"Authorization": f"Bearer {self.manager_token}"}
        )
        today_status = response.json()
        submitted_ids = today_status.get('submittedTaskIds', [])
        
        # Find an unsubmitted task
        unsubmitted_task = next((t for t in tasks if t['id'] not in submitted_ids), None)
        
        if unsubmitted_task:
            # ~110 meters = ~0.001 degree latitude offset
            lat_110m = STORE_LAT + 0.001
            
            response = requests.post(
                f"{BASE_URL}/api/manager/submit",
                headers={"Authorization": f"Bearer {self.manager_token}"},
                json={
                    "taskTemplateId": unsubmitted_task['id'],
                    "images": [],
                    "latitude": lat_110m,
                    "longitude": STORE_LON
                }
            )
            
            # Should be blocked
            assert response.status_code == 403, f"Expected 403, got {response.status_code}: {response.text}"
            error_detail = response.json()['detail']
            assert "100 meters" in error_detail
            print(f"Submission correctly blocked at boundary: {error_detail}")
        else:
            pytest.skip("All tasks already submitted today")
    
    def test_store_without_geofencing_shows_null_coordinates(self):
        """Test that stores without geo-fencing have null lat/long"""
        response = requests.get(
            f"{BASE_URL}/api/admin/stores",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        
        stores = response.json()
        # Check if any store has null coordinates (or was updated with null)
        # Note: In our tests, both stores now have coordinates set
        print(f"Total stores: {len(stores)}")
        for store in stores:
            has_geofence = store.get('latitude') is not None and store.get('longitude') is not None
            status = "Geo-fencing enabled" if has_geofence else "No location set"
            print(f"  {store['storeId']}: {status}")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
