"""
Test suite for Code Quality Refactoring - Iteration 30
Tests all role logins and key API endpoints after second round of code quality fixes.
Fixes: empty catch blocks, fetch() to useCallback conversions, array-index-as-key, console.log removal
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
CREDENTIALS = {
    'admin': {'email': 'admin@retailflow.com', 'password': 'admin123'},
    'crm': {'email': 'crm@retailflow.com', 'password': 'crm123'},
    'head': {'email': 'head@retailflow.com', 'password': 'head123'},
    'manager': {'email': 'manager@retailflow.com', 'password': 'manager123'},
    'power_user': {'email': 'power@retailflow.com', 'password': 'power123'},
    'incharge': {'email': 'incharge@retailflow.com', 'password': 'incharge123'},
}


class TestAuthLogin:
    """Test login for all roles"""
    
    def test_admin_login(self):
        """Admin login should return token and user data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['admin'])
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'admin'
        print(f"PASS: Admin login - role={data['user']['role']}")
    
    def test_crm_login(self):
        """CRM login should return token and user data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['crm'])
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'crm'
        print(f"PASS: CRM login - role={data['user']['role']}")
    
    def test_head_login(self):
        """Head login should return token and user data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['head'])
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'head'
        print(f"PASS: Head login - role={data['user']['role']}")
    
    def test_manager_login(self):
        """Manager login should return token and user data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['manager'])
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'manager'
        print(f"PASS: Manager login - role={data['user']['role']}")
    
    def test_power_user_login(self):
        """Power User login should return token and user data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['power_user'])
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'power_user'
        print(f"PASS: Power User login - role={data['user']['role']}")
    
    def test_incharge_login(self):
        """Promoter Incharge login should return token and user data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['incharge'])
        assert response.status_code == 200
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'promoter_incharge'
        print(f"PASS: Incharge login - role={data['user']['role']}")


class TestCRMDashboard:
    """Test CRM dashboard API"""
    
    @pytest.fixture
    def crm_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['crm'])
        return response.json()['token']
    
    def test_crm_dashboard(self, crm_token):
        """CRM dashboard should return lead statistics"""
        headers = {'Authorization': f'Bearer {crm_token}'}
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/crm", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert 'totalLeads' in data
        assert 'hotPending' in data
        assert 'byStatus' in data
        assert 'byPriority' in data
        print(f"PASS: CRM Dashboard - totalLeads={data['totalLeads']}, hotPending={data['hotPending']}")


class TestAdminAPIs:
    """Test Admin APIs"""
    
    @pytest.fixture
    def admin_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['admin'])
        return response.json()['token']
    
    def test_admin_stores(self, admin_token):
        """Admin should be able to get stores list"""
        headers = {'Authorization': f'Bearer {admin_token}'}
        response = requests.get(f"{BASE_URL}/api/admin/stores", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Admin stores - count={len(data)}")
    
    def test_admin_users(self, admin_token):
        """Admin should be able to get users list"""
        headers = {'Authorization': f'Bearer {admin_token}'}
        response = requests.get(f"{BASE_URL}/api/admin/users", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Admin users - count={len(data)}")
    
    def test_admin_tasks(self, admin_token):
        """Admin should be able to get tasks list"""
        headers = {'Authorization': f'Bearer {admin_token}'}
        response = requests.get(f"{BASE_URL}/api/admin/tasks", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Admin tasks - count={len(data)}")
    
    def test_admin_newsflash(self, admin_token):
        """Admin should be able to get newsflash list"""
        headers = {'Authorization': f'Bearer {admin_token}'}
        response = requests.get(f"{BASE_URL}/api/admin/newsflash", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Admin newsflash - count={len(data)}")


class TestHeadAPIs:
    """Test Head APIs"""
    
    @pytest.fixture
    def head_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['head'])
        return response.json()['token']
    
    def test_head_visit_stores(self, head_token):
        """Head should be able to get visit stores"""
        headers = {'Authorization': f'Bearer {head_token}'}
        response = requests.get(f"{BASE_URL}/api/head/visit-stores", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Head visit-stores - count={len(data)}")
    
    def test_head_promoters(self, head_token):
        """Head should be able to get promoters list"""
        headers = {'Authorization': f'Bearer {head_token}'}
        response = requests.get(f"{BASE_URL}/api/head/promoters", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Head promoters - count={len(data)}")
    
    def test_head_leads_dashboard(self, head_token):
        """Head should be able to get leads dashboard"""
        headers = {'Authorization': f'Bearer {head_token}'}
        response = requests.get(f"{BASE_URL}/api/leads/dashboard/head", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert 'summary' in data or 'stores' in data
        print(f"PASS: Head leads dashboard")


class TestManagerAPIs:
    """Test Manager APIs"""
    
    @pytest.fixture
    def manager_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['manager'])
        return response.json()['token']
    
    def test_manager_tasks(self, manager_token):
        """Manager should be able to get tasks"""
        headers = {'Authorization': f'Bearer {manager_token}'}
        response = requests.get(f"{BASE_URL}/api/manager/tasks", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Manager tasks - count={len(data)}")
    
    def test_manager_today_status(self, manager_token):
        """Manager should be able to get today status"""
        headers = {'Authorization': f'Bearer {manager_token}'}
        response = requests.get(f"{BASE_URL}/api/manager/today-status", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert 'tasks' in data or 'submissions' in data or isinstance(data, dict)
        print(f"PASS: Manager today-status")


class TestPowerUserAPIs:
    """Test Power User APIs"""
    
    @pytest.fixture
    def power_token(self):
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['power_user'])
        return response.json()['token']
    
    def test_power_user_analytics(self, power_token):
        """Power User should be able to get analytics"""
        headers = {'Authorization': f'Bearer {power_token}'}
        response = requests.get(f"{BASE_URL}/api/power/analytics", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        print(f"PASS: Power User analytics")
    
    def test_power_user_stores(self, power_token):
        """Power User should be able to get stores"""
        headers = {'Authorization': f'Bearer {power_token}'}
        response = requests.get(f"{BASE_URL}/api/power/stores", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"PASS: Power User stores - count={len(data)}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
