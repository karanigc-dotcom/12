"""
Push Notification Endpoints Tests
Tests for VAPID public key, subscribe, and unsubscribe endpoints
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestPushNotifications:
    """Push notification endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        self.manager_credentials = {"email": "manager@retailflow.com", "password": "manager123"}
        self.admin_credentials = {"email": "admin@retailflow.com", "password": "admin123"}
        self.mock_subscription = {
            "subscription": {
                "endpoint": "https://mock-push-service.example.com/test-subscription-pytest",
                "keys": {
                    "p256dh": "BGVJRGJNwUYyYl3x6FUe4D4wP3pW2Vz3p1rEHp_KNM5b5G7W6X8F9QA_BCJ2K3L4M5N6",
                    "auth": "dGVzdC1hdXRoLWtleQ"
                }
            }
        }
    
    def get_auth_token(self, credentials):
        """Helper to get auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=credentials)
        if response.status_code == 200:
            return response.json().get("token")
        return None
    
    # ============ VAPID Public Key Tests ============
    
    def test_vapid_public_key_returns_200(self):
        """Test that VAPID public key endpoint returns 200"""
        response = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        assert response.status_code == 200
        print(f"PASS: VAPID public key endpoint returns 200")
    
    def test_vapid_public_key_returns_key(self):
        """Test that VAPID public key endpoint returns a publicKey field"""
        response = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        data = response.json()
        assert "publicKey" in data
        assert isinstance(data["publicKey"], str)
        assert len(data["publicKey"]) > 0
        print(f"PASS: VAPID public key returned: {data['publicKey'][:20]}...")
    
    def test_vapid_public_key_no_auth_required(self):
        """Test that VAPID public key endpoint does not require authentication"""
        # No auth header
        response = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        assert response.status_code == 200
        print(f"PASS: VAPID public key endpoint accessible without auth")
    
    # ============ Push Subscribe Tests ============
    
    def test_subscribe_requires_auth(self):
        """Test that subscribe endpoint requires authentication"""
        response = requests.post(f"{BASE_URL}/api/push/subscribe", json=self.mock_subscription)
        assert response.status_code in [401, 403]
        print(f"PASS: Subscribe endpoint requires auth (status: {response.status_code})")
    
    def test_subscribe_success(self):
        """Test successful subscription"""
        token = self.get_auth_token(self.manager_credentials)
        assert token is not None, "Failed to get auth token"
        
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.post(
            f"{BASE_URL}/api/push/subscribe",
            json=self.mock_subscription,
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert "message" in data
        print(f"PASS: Subscription created successfully")
    
    def test_subscribe_without_subscription_data(self):
        """Test subscribe fails without subscription data"""
        token = self.get_auth_token(self.manager_credentials)
        headers = {"Authorization": f"Bearer {token}"}
        
        response = requests.post(
            f"{BASE_URL}/api/push/subscribe",
            json={},
            headers=headers
        )
        
        assert response.status_code == 400
        print(f"PASS: Subscribe fails without subscription data (status: 400)")
    
    def test_subscribe_updates_existing(self):
        """Test that subscribing again updates existing subscription"""
        token = self.get_auth_token(self.manager_credentials)
        headers = {"Authorization": f"Bearer {token}"}
        
        # First subscription
        response1 = requests.post(
            f"{BASE_URL}/api/push/subscribe",
            json=self.mock_subscription,
            headers=headers
        )
        assert response1.status_code == 200
        
        # Second subscription with different endpoint
        updated_subscription = {
            "subscription": {
                "endpoint": "https://mock-push-service.example.com/test-subscription-updated",
                "keys": {
                    "p256dh": "NEW_KEY_HERE_NEW_KEY_HERE",
                    "auth": "newAuthKey"
                }
            }
        }
        response2 = requests.post(
            f"{BASE_URL}/api/push/subscribe",
            json=updated_subscription,
            headers=headers
        )
        assert response2.status_code == 200
        assert response2.json().get("success") == True
        print(f"PASS: Subscription updated successfully")
    
    # ============ Push Unsubscribe Tests ============
    
    def test_unsubscribe_requires_auth(self):
        """Test that unsubscribe endpoint requires authentication"""
        response = requests.post(f"{BASE_URL}/api/push/unsubscribe")
        assert response.status_code in [401, 403]
        print(f"PASS: Unsubscribe endpoint requires auth (status: {response.status_code})")
    
    def test_unsubscribe_success(self):
        """Test successful unsubscription"""
        token = self.get_auth_token(self.manager_credentials)
        headers = {"Authorization": f"Bearer {token}"}
        
        # First subscribe
        requests.post(
            f"{BASE_URL}/api/push/subscribe",
            json=self.mock_subscription,
            headers=headers
        )
        
        # Then unsubscribe
        response = requests.post(
            f"{BASE_URL}/api/push/unsubscribe",
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        print(f"PASS: Unsubscription successful")
    
    def test_unsubscribe_idempotent(self):
        """Test that unsubscribe is idempotent (can be called multiple times)"""
        token = self.get_auth_token(self.manager_credentials)
        headers = {"Authorization": f"Bearer {token}"}
        
        # Unsubscribe twice - should not fail
        response1 = requests.post(f"{BASE_URL}/api/push/unsubscribe", headers=headers)
        response2 = requests.post(f"{BASE_URL}/api/push/unsubscribe", headers=headers)
        
        assert response1.status_code == 200
        assert response2.status_code == 200
        print(f"PASS: Unsubscribe is idempotent")
    
    # ============ Multi-role Tests ============
    
    def test_admin_can_subscribe(self):
        """Test that admin can also subscribe to notifications"""
        token = self.get_auth_token(self.admin_credentials)
        headers = {"Authorization": f"Bearer {token}"}
        
        admin_subscription = {
            "subscription": {
                "endpoint": "https://mock-push-service.example.com/admin-subscription",
                "keys": {
                    "p256dh": "ADMIN_KEY",
                    "auth": "adminAuth"
                }
            }
        }
        
        response = requests.post(
            f"{BASE_URL}/api/push/subscribe",
            json=admin_subscription,
            headers=headers
        )
        
        assert response.status_code == 200
        print(f"PASS: Admin can subscribe to notifications")
        
        # Cleanup
        requests.post(f"{BASE_URL}/api/push/unsubscribe", headers=headers)


class TestBackgroundDeadlineTask:
    """Tests to verify background task configuration"""
    
    def test_tasks_with_deadline_exist(self):
        """Verify that tasks with deadlines can be created/exist"""
        credentials = {"email": "admin@retailflow.com", "password": "admin123"}
        response = requests.post(f"{BASE_URL}/api/auth/login", json=credentials)
        token = response.json().get("token")
        headers = {"Authorization": f"Bearer {token}"}
        
        # Get existing tasks
        response = requests.get(f"{BASE_URL}/api/admin/tasks", headers=headers)
        assert response.status_code == 200
        print(f"PASS: Can retrieve tasks (background task can query these)")
    
    def test_manager_today_status(self):
        """Test manager today status endpoint works (used by deadline checker)"""
        credentials = {"email": "manager@retailflow.com", "password": "manager123"}
        response = requests.post(f"{BASE_URL}/api/auth/login", json=credentials)
        token = response.json().get("token")
        headers = {"Authorization": f"Bearer {token}"}
        
        response = requests.get(f"{BASE_URL}/api/manager/today-status", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "totalTasks" in data
        assert "completedTasks" in data
        print(f"PASS: Manager today status works (used for deadline checking)")
