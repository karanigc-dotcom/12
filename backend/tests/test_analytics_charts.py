"""
Test cases for Analytics Charts (7-day and 30-day) and Photo Cleanup features
- Admin detailed analytics with 7-day and 30-day charts
- Retail Head detailed analytics with 7-day and 30-day charts  
- Admin photo cleanup endpoint
- Export Excel functionality
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://task-manager-pro-24.preview.emergentagent.com')

class TestAuthentication:
    """Test authentication for different roles"""
    
    def test_admin_login(self):
        """Test admin can login successfully"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data["user"]["role"] == "admin", "User role is not admin"
        print(f"Admin login successful, role: {data['user']['role']}")
    
    def test_head_login(self):
        """Test retail head can login successfully"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert response.status_code == 200, f"Head login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data["user"]["role"] == "head", "User role is not head"
        print(f"Head login successful, role: {data['user']['role']}")
    
    def test_manager_login(self):
        """Test manager can login successfully"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "manager@retailflow.com",
            "password": "manager123"
        })
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        assert data["user"]["role"] == "manager", "User role is not manager"
        print(f"Manager login successful, role: {data['user']['role']}")


class TestAdminDetailedAnalytics:
    """Test Admin analytics endpoints with 7-day and 30-day charts"""
    
    @pytest.fixture
    def admin_token(self):
        """Get admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Admin authentication failed")
    
    def test_admin_detailed_analytics_returns_200(self, admin_token):
        """Test admin detailed analytics endpoint returns 200"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/detailed-analytics", headers=headers)
        assert response.status_code == 200, f"Admin detailed analytics failed: {response.text}"
        print("Admin detailed analytics endpoint returned 200 OK")
    
    def test_admin_detailed_analytics_contains_chart_data(self, admin_token):
        """Test admin detailed analytics contains 7-day chart data"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/detailed-analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert "chartData" in data, "chartData (7-day) missing from response"
        assert isinstance(data["chartData"], list), "chartData should be a list"
        assert len(data["chartData"]) == 7, f"chartData should have 7 entries, got {len(data['chartData'])}"
        
        # Validate structure of chart data
        if data["chartData"]:
            first_entry = data["chartData"][0]
            assert "date" in first_entry, "chartData entry missing 'date'"
            assert "completed" in first_entry, "chartData entry missing 'completed'"
            assert "pending" in first_entry, "chartData entry missing 'pending'"
        
        print(f"7-day chartData contains {len(data['chartData'])} entries with correct structure")
    
    def test_admin_detailed_analytics_contains_monthly_chart_data(self, admin_token):
        """Test admin detailed analytics contains 30-day monthly chart data"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/detailed-analytics?period=monthly", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert "monthlyChartData" in data, "monthlyChartData (30-day) missing from response"
        assert isinstance(data["monthlyChartData"], list), "monthlyChartData should be a list"
        assert len(data["monthlyChartData"]) == 30, f"monthlyChartData should have 30 entries, got {len(data['monthlyChartData'])}"
        
        # Validate structure of monthly chart data
        if data["monthlyChartData"]:
            first_entry = data["monthlyChartData"][0]
            assert "date" in first_entry, "monthlyChartData entry missing 'date'"
            assert "completed" in first_entry, "monthlyChartData entry missing 'completed'"
            assert "pending" in first_entry, "monthlyChartData entry missing 'pending'"
            assert "total" in first_entry, "monthlyChartData entry missing 'total'"
        
        print(f"30-day monthlyChartData contains {len(data['monthlyChartData'])} entries with correct structure")
    
    def test_admin_detailed_analytics_contains_summary(self, admin_token):
        """Test admin detailed analytics contains submission summary"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/detailed-analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        # Check all summary fields exist
        assert "totalSubmissions" in data, "totalSubmissions missing"
        assert "approvedSubmissions" in data, "approvedSubmissions missing"
        assert "rejectedSubmissions" in data, "rejectedSubmissions missing"
        assert "pendingSubmissions" in data, "pendingSubmissions missing"
        assert "storeSummary" in data, "storeSummary missing"
        
        print(f"Summary: total={data['totalSubmissions']}, approved={data['approvedSubmissions']}, rejected={data['rejectedSubmissions']}, pending={data['pendingSubmissions']}")


class TestHeadDetailedAnalytics:
    """Test Retail Head analytics endpoints with 7-day and 30-day charts"""
    
    @pytest.fixture
    def head_token(self):
        """Get retail head authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Head authentication failed")
    
    def test_head_detailed_analytics_returns_200(self, head_token):
        """Test head detailed analytics endpoint returns 200"""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/detailed-analytics", headers=headers)
        assert response.status_code == 200, f"Head detailed analytics failed: {response.text}"
        print("Head detailed analytics endpoint returned 200 OK")
    
    def test_head_detailed_analytics_contains_chart_data(self, head_token):
        """Test head detailed analytics contains 7-day chart data"""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/detailed-analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert "chartData" in data, "chartData (7-day) missing from response"
        assert isinstance(data["chartData"], list), "chartData should be a list"
        assert len(data["chartData"]) == 7, f"chartData should have 7 entries, got {len(data['chartData'])}"
        
        # Validate structure of chart data
        if data["chartData"]:
            first_entry = data["chartData"][0]
            assert "date" in first_entry, "chartData entry missing 'date'"
            assert "completed" in first_entry, "chartData entry missing 'completed'"
            assert "pending" in first_entry, "chartData entry missing 'pending'"
        
        print(f"7-day chartData contains {len(data['chartData'])} entries with correct structure")
    
    def test_head_detailed_analytics_contains_monthly_chart_data(self, head_token):
        """Test head detailed analytics contains 30-day monthly chart data"""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/detailed-analytics?period=monthly", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert "monthlyChartData" in data, "monthlyChartData (30-day) missing from response"
        assert isinstance(data["monthlyChartData"], list), "monthlyChartData should be a list"
        assert len(data["monthlyChartData"]) == 30, f"monthlyChartData should have 30 entries, got {len(data['monthlyChartData'])}"
        
        # Validate structure of monthly chart data
        if data["monthlyChartData"]:
            first_entry = data["monthlyChartData"][0]
            assert "date" in first_entry, "monthlyChartData entry missing 'date'"
            assert "completed" in first_entry, "monthlyChartData entry missing 'completed'"
            assert "pending" in first_entry, "monthlyChartData entry missing 'pending'"
            assert "total" in first_entry, "monthlyChartData entry missing 'total'"
        
        print(f"30-day monthlyChartData contains {len(data['monthlyChartData'])} entries with correct structure")
    
    def test_head_detailed_analytics_contains_store_summary(self, head_token):
        """Test head detailed analytics contains store summary"""
        headers = {"Authorization": f"Bearer {head_token}"}
        response = requests.get(f"{BASE_URL}/api/head/detailed-analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        # Check all fields exist
        assert "onTimeCount" in data, "onTimeCount missing"
        assert "lateCount" in data, "lateCount missing"
        assert "notSubmittedCount" in data, "notSubmittedCount missing"
        assert "storeSummary" in data, "storeSummary missing"
        assert "totalStores" in data, "totalStores missing"
        assert "totalTasks" in data, "totalTasks missing"
        
        print(f"Head analytics: onTime={data['onTimeCount']}, late={data['lateCount']}, stores={data['totalStores']}")


class TestPhotoCleanup:
    """Test Admin photo cleanup endpoint"""
    
    @pytest.fixture
    def admin_token(self):
        """Get admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Admin authentication failed")
    
    def test_cleanup_endpoint_returns_200(self, admin_token):
        """Test admin cleanup endpoint returns 200"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.post(f"{BASE_URL}/api/admin/cleanup-old-photos", headers=headers)
        assert response.status_code == 200, f"Cleanup endpoint failed: {response.text}"
        data = response.json()
        
        assert "success" in data, "success field missing from response"
        assert data["success"] == True, "Cleanup was not successful"
        assert "message" in data, "message field missing from response"
        assert "affected" in data, "affected field missing from response"
        
        print(f"Photo cleanup successful: {data['message']}, affected={data['affected']}")
    
    def test_cleanup_requires_admin(self):
        """Test cleanup endpoint requires admin role"""
        # Try without auth
        response = requests.post(f"{BASE_URL}/api/admin/cleanup-old-photos")
        assert response.status_code in [401, 403], "Cleanup should require authentication"
        print("Cleanup endpoint correctly requires authentication")
    
    def test_cleanup_requires_admin_role(self):
        """Test cleanup endpoint rejects non-admin users"""
        # Login as head
        login_response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        if login_response.status_code != 200:
            pytest.skip("Head login failed")
        
        head_token = login_response.json().get("token")
        headers = {"Authorization": f"Bearer {head_token}"}
        
        response = requests.post(f"{BASE_URL}/api/admin/cleanup-old-photos", headers=headers)
        assert response.status_code == 403, f"Non-admin should get 403, got {response.status_code}"
        print("Cleanup endpoint correctly rejects non-admin users")


class TestExportReport:
    """Test Excel export functionality for Admin"""
    
    @pytest.fixture
    def admin_token(self):
        """Get admin authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Admin authentication failed")
    
    def test_admin_export_returns_200(self, admin_token):
        """Test admin export endpoint returns 200"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        response = requests.get(f"{BASE_URL}/api/admin/export-report?period=monthly", headers=headers)
        assert response.status_code == 200, f"Admin export failed: {response.text}"
        
        # Check content type is Excel
        content_type = response.headers.get('Content-Type', '')
        assert 'spreadsheet' in content_type or 'application/vnd' in content_type, f"Expected Excel content type, got {content_type}"
        
        # Check content disposition header
        content_disposition = response.headers.get('Content-Disposition', '')
        assert 'attachment' in content_disposition, "Expected attachment content disposition"
        assert '.xlsx' in content_disposition, "Expected .xlsx filename"
        
        print(f"Admin export successful, Content-Type: {content_type}")
    
    def test_head_export_returns_200(self):
        """Test head export endpoint returns 200"""
        # Login as head
        login_response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        if login_response.status_code != 200:
            pytest.skip("Head login failed")
        
        head_token = login_response.json().get("token")
        headers = {"Authorization": f"Bearer {head_token}"}
        
        response = requests.get(f"{BASE_URL}/api/head/export-report?period=monthly", headers=headers)
        assert response.status_code == 200, f"Head export failed: {response.text}"
        
        # Check content type is Excel
        content_type = response.headers.get('Content-Type', '')
        assert 'spreadsheet' in content_type or 'application/vnd' in content_type, f"Expected Excel content type, got {content_type}"
        
        print(f"Head export successful, Content-Type: {content_type}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
