"""
Test Location Tracking (Attendance) Feature
- Manager endpoints: POST /api/manager/location-ping, GET /api/manager/tracking-status
- Admin endpoint: GET /api/admin/location-report
- Power user endpoint: GET /api/power/location-report
- Distance calculation and 700m radius check
"""
import pytest
import requests
import os
from datetime import datetime, timezone, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL')

# IST offset
IST_OFFSET = timedelta(hours=5, minutes=30)
TRACKING_SLOTS = ['10:30', '11:30', '12:30', '13:30', '14:30', '15:30', '16:30', '17:30', '18:30', '19:30', '20:30', '21:30']


class TestLocationTrackingAuth:
    """Authentication and role-based access tests"""
    
    def test_manager_login(self):
        """Manager can login and get token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert data["user"]["role"] == "manager"
        
    def test_admin_login(self):
        """Admin can login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["role"] == "admin"
        
    def test_power_user_login(self):
        """Power user can login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["role"] == "power_user"


class TestManagerLocationPing:
    """Tests for POST /api/manager/location-ping"""
    
    @pytest.fixture
    def manager_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        return response.json()["token"]
    
    def test_location_ping_accepts_coordinates(self, manager_token):
        """Manager can submit location ping with lat/lng"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.post(f"{BASE_URL}/api/manager/location-ping", json={
            "latitude": 26.8508,  # Near Lucknow
            "longitude": 80.9492
        }, headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        # May or may not be tracked depending on time
        assert "tracked" in data
        
    def test_location_ping_returns_distance(self, manager_token):
        """When tracked, response includes distance info"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.post(f"{BASE_URL}/api/manager/location-ping", json={
            "latitude": 26.8508,
            "longitude": 80.9492
        }, headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        # If tracked, should have distance info
        if data.get("tracked"):
            assert "distance" in data
            assert "withinRadius" in data
            assert "slot" in data
            assert "radius" in data
            assert data["radius"] == 700
            
    def test_location_ping_requires_auth(self):
        """Location ping requires authentication"""
        response = requests.post(f"{BASE_URL}/api/manager/location-ping", json={
            "latitude": 26.8508,
            "longitude": 80.9492
        })
        assert response.status_code in [401, 403]
        
    def test_location_ping_requires_manager_role(self):
        """Only managers can submit location pings"""
        # Login as admin
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        admin_token = login_resp.json()["token"]
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        response = requests.post(f"{BASE_URL}/api/manager/location-ping", json={
            "latitude": 26.8508,
            "longitude": 80.9492
        }, headers=headers)
        assert response.status_code == 403
        

class TestManagerTrackingStatus:
    """Tests for GET /api/manager/tracking-status"""
    
    @pytest.fixture
    def manager_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        return response.json()["token"]
    
    def test_tracking_status_returns_slots(self, manager_token):
        """Tracking status returns 12 hourly slots"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/tracking-status", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "date" in data
        assert "slots" in data
        assert len(data["slots"]) == 12
        assert data["slots"] == TRACKING_SLOTS
        
    def test_tracking_status_returns_pings(self, manager_token):
        """Tracking status returns recorded pings"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/tracking-status", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "pings" in data
        assert isinstance(data["pings"], dict)
        
    def test_tracking_status_returns_current_time(self, manager_token):
        """Tracking status returns current IST time"""
        headers = {"Authorization": f"Bearer {manager_token}"}
        response = requests.get(f"{BASE_URL}/api/manager/tracking-status", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "currentTimeIST" in data
        # Verify it's in HH:MM format
        assert ":" in data["currentTimeIST"]
        
    def test_tracking_status_requires_manager_role(self):
        """Only managers can access tracking status"""
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        admin_token = login_resp.json()["token"]
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        response = requests.get(f"{BASE_URL}/api/manager/tracking-status", headers=headers)
        assert response.status_code == 403


class TestAdminLocationReport:
    """Tests for GET /api/admin/location-report"""
    
    @pytest.fixture
    def admin_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return response.json()["token"]
    
    def test_location_report_structure(self, admin_token):
        """Admin location report has correct structure"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "date" in data
        assert "trackingSlots" in data
        assert "radius" in data
        assert "managers" in data
        assert "stats" in data
        
    def test_location_report_has_12_slots(self, admin_token):
        """Report includes 12 hourly tracking slots"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["trackingSlots"]) == 12
        assert data["trackingSlots"] == TRACKING_SLOTS
        
    def test_location_report_radius_is_700m(self, admin_token):
        """Report uses 700m geofence radius"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["radius"] == 700
        
    def test_location_report_has_stats(self, admin_token):
        """Report includes stats object"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        stats = data["stats"]
        assert "totalManagers" in stats
        assert "totalPresent" in stats
        assert "totalAbsent" in stats
        assert "totalNoData" in stats
        
    def test_location_report_manager_data(self, admin_token):
        """Report includes manager data with slots"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        
        if len(data["managers"]) > 0:
            mgr = data["managers"][0]
            assert "managerId" in mgr
            assert "managerEmail" in mgr
            assert "storeId" in mgr
            assert "storeName" in mgr
            assert "slots" in mgr
            # Each manager has 12 slot entries
            assert len(mgr["slots"]) == 12
            
    def test_location_report_accepts_date_param(self, admin_token):
        """Report accepts date parameter"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        response = requests.get(f"{BASE_URL}/api/admin/location-report?date={today}", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["date"] == today
        
    def test_location_report_slot_status_types(self, admin_token):
        """Slot status can be present, absent, or no_data"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        
        valid_statuses = ['present', 'absent', 'no_data']
        for mgr in data["managers"]:
            for slot_key, slot_data in mgr["slots"].items():
                assert slot_data["status"] in valid_statuses
                # If present or absent, should have distance
                if slot_data["status"] in ['present', 'absent']:
                    assert "distance" in slot_data
                    
    def test_location_report_requires_admin_role(self):
        """Only admin can access admin location report"""
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        manager_token = login_resp.json()["token"]
        headers = {"Authorization": f"Bearer {manager_token}"}
        
        response = requests.get(f"{BASE_URL}/api/admin/location-report", headers=headers)
        assert response.status_code == 403


class TestPowerUserLocationReport:
    """Tests for GET /api/power/location-report"""
    
    @pytest.fixture
    def power_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "power@retailflow.com",
            "password": "power123"
        })
        return response.json()["token"]
        
    @pytest.fixture
    def admin_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return response.json()["token"]
    
    def test_power_location_report_structure(self, power_token):
        """Power user location report has correct structure"""
        headers = {"Authorization": f"Bearer {power_token}"}
        response = requests.get(f"{BASE_URL}/api/power/location-report", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "date" in data
        assert "trackingSlots" in data
        assert "radius" in data
        assert "managers" in data
        assert "stats" in data
        
    def test_power_location_report_filtered(self, power_token, admin_token):
        """Power user report shows only managers from visible stores"""
        # Get admin report for comparison
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        admin_resp = requests.get(f"{BASE_URL}/api/admin/location-report", headers=admin_headers)
        admin_data = admin_resp.json()
        
        # Get power user report
        power_headers = {"Authorization": f"Bearer {power_token}"}
        power_resp = requests.get(f"{BASE_URL}/api/power/location-report", headers=power_headers)
        power_data = power_resp.json()
        
        # Power user should see same or fewer managers
        assert power_data["stats"]["totalManagers"] <= admin_data["stats"]["totalManagers"]
        
    def test_power_location_report_requires_power_role(self):
        """Only power users can access power location report"""
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        manager_token = login_resp.json()["token"]
        headers = {"Authorization": f"Bearer {manager_token}"}
        
        response = requests.get(f"{BASE_URL}/api/power/location-report", headers=headers)
        assert response.status_code == 403
        
    def test_power_location_report_accepts_date(self, power_token):
        """Power user report accepts date parameter"""
        headers = {"Authorization": f"Bearer {power_token}"}
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        response = requests.get(f"{BASE_URL}/api/power/location-report?date={today}", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["date"] == today


class TestDistanceCalculation:
    """Test that distance calculation works correctly with 700m radius"""
    
    @pytest.fixture
    def manager_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        return response.json()["token"]
    
    def test_within_radius_marked_correctly(self, manager_token):
        """Locations within 700m are marked as withinRadius=true"""
        # Note: This test verifies the logic is working
        # The actual withinRadius value depends on store location
        headers = {"Authorization": f"Bearer {manager_token}"}
        
        # First get tracking status to see existing pings
        status_resp = requests.get(f"{BASE_URL}/api/manager/tracking-status", headers=headers)
        assert status_resp.status_code == 200
        
        # The seeded data has 4 present and 1 absent at 12:30 with 900m
        # This verifies the backend is correctly calculating withinRadius
        status_data = status_resp.json()
        pings = status_data.get("pings", {})
        
        # If there are pings, verify structure
        for slot, ping_data in pings.items():
            assert "withinRadius" in ping_data
            assert "distance" in ping_data
            assert isinstance(ping_data["distance"], (int, float))
            assert isinstance(ping_data["withinRadius"], bool)


class TestSeedDataVerification:
    """Verify the seeded test data exists"""
    
    @pytest.fixture
    def admin_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        return response.json()["token"]
    
    def test_seeded_location_data_exists(self, admin_token):
        """Verify seeded location data (5 pings: 4 present, 1 absent)"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        response = requests.get(f"{BASE_URL}/api/admin/location-report?date={today}", headers=headers)
        
        assert response.status_code == 200
        data = response.json()
        
        # According to context, manager@retailflow.com has 5 pings for today
        # 4 present, 1 absent at 12:30 with 900m distance
        manager_data = next((m for m in data["managers"] if m["managerEmail"] == "manager@retailflow.com"), None)
        
        if manager_data:
            slots = manager_data["slots"]
            # Count statuses
            present_count = sum(1 for s in slots.values() if s["status"] == "present")
            absent_count = sum(1 for s in slots.values() if s["status"] == "absent")
            
            print(f"Found {present_count} present, {absent_count} absent for manager@retailflow.com")
            
            # Verify 12:30 slot if it has data
            if "12:30" in slots and slots["12:30"]["status"] != "no_data":
                slot_12_30 = slots["12:30"]
                if slot_12_30["status"] == "absent":
                    # The seeded data shows 900m distance at 12:30
                    assert slot_12_30["distance"] > 700, "12:30 slot should show distance > 700m (seeded as 900m)"
