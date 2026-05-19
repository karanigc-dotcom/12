"""
Test suite for code quality refactoring iteration 29
Tests all role logins and key API endpoints to ensure nothing is broken
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://ig-automation-v2.preview.emergentagent.com')

# Test credentials
CREDENTIALS = {
    'admin': {'email': 'admin@retailflow.com', 'password': 'admin123'},
    'crm': {'email': 'crm@retailflow.com', 'password': 'crm123'},
    'power': {'email': 'power@retailflow.com', 'password': 'power123'},
    'head': {'email': 'head@retailflow.com', 'password': 'head123'},
    'manager': {'email': 'manager@retailflow.com', 'password': 'manager123'},
    'incharge': {'email': 'incharge@retailflow.com', 'password': 'incharge123'},
    'promoter': {'email': 'promoter@test.com', 'password': '123'},
}


class TestRoleLogins:
    """Test all role logins work correctly"""
    
    @pytest.mark.parametrize("role,creds", CREDENTIALS.items())
    def test_login_all_roles(self, role, creds):
        """Test login for all roles"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=creds,
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 200, f"Login failed for {role}: {response.text}"
        data = response.json()
        assert "token" in data, f"No token in response for {role}"
        assert "user" in data, f"No user in response for {role}"
        assert data["user"]["email"] == creds["email"], f"Email mismatch for {role}"


class TestCRMEndpoints:
    """Test CRM-specific endpoints"""
    
    @pytest.fixture
    def crm_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=CREDENTIALS['crm'],
            headers={"Content-Type": "application/json"}
        )
        return response.json()["token"]
    
    def test_crm_dashboard(self, crm_token):
        """Test CRM dashboard endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/crm",
            headers={"Authorization": f"Bearer {crm_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "totalLeads" in data
        assert "hotPending" in data
        assert "byStatus" in data
        assert "byPriority" in data
    
    def test_filter_options(self, crm_token):
        """Test filter options endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={"Authorization": f"Bearer {crm_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "retailHeads" in data
        assert "stores" in data
        assert "promoters" in data
    
    def test_report_summary(self, crm_token):
        """Test report summary endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={"Authorization": f"Bearer {crm_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "totalLeads" in data
        assert "storeReport" in data


class TestHeadEndpoints:
    """Test Head-specific endpoints"""
    
    @pytest.fixture
    def head_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=CREDENTIALS['head'],
            headers={"Content-Type": "application/json"}
        )
        return response.json()["token"]
    
    def test_head_dashboard(self, head_token):
        """Test Head dashboard endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/head",
            headers={"Authorization": f"Bearer {head_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "stores" in data
        assert "promoterBreakdown" in data
        assert "summary" in data


class TestAdminEndpoints:
    """Test Admin-specific endpoints"""
    
    @pytest.fixture
    def admin_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=CREDENTIALS['admin'],
            headers={"Content-Type": "application/json"}
        )
        return response.json()["token"]
    
    def test_admin_stores(self, admin_token):
        """Test admin stores endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/admin/stores",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestManagerEndpoints:
    """Test Manager-specific endpoints"""
    
    @pytest.fixture
    def manager_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=CREDENTIALS['manager'],
            headers={"Content-Type": "application/json"}
        )
        return response.json()["token"]
    
    def test_manager_tasks(self, manager_token):
        """Test manager tasks endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/manager/tasks",
            headers={"Authorization": f"Bearer {manager_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_manager_today_status(self, manager_token):
        """Test manager today status endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/manager/today-status",
            headers={"Authorization": f"Bearer {manager_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "totalTasks" in data or "tasks" in data


class TestPromoterEndpoints:
    """Test Promoter-specific endpoints"""
    
    @pytest.fixture
    def promoter_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=CREDENTIALS['promoter'],
            headers={"Content-Type": "application/json"}
        )
        return response.json()["token"]
    
    def test_promoter_dashboard(self, promoter_token):
        """Test promoter dashboard endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/promoter",
            headers={"Authorization": f"Bearer {promoter_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "totalLeads" in data
        assert "activeLeads" in data


class TestInchargeEndpoints:
    """Test Promoter Incharge-specific endpoints"""
    
    @pytest.fixture
    def incharge_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json=CREDENTIALS['incharge'],
            headers={"Content-Type": "application/json"}
        )
        return response.json()["token"]
    
    def test_incharge_promoter_dashboard(self, incharge_token):
        """Test incharge promoter dashboard endpoint"""
        response = requests.get(
            f"{BASE_URL}/api/incharge/promoter-dashboard",
            headers={"Authorization": f"Bearer {incharge_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "totalPromoters" in data
