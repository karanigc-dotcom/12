"""
Voice Notes Dashboard API Tests - Iteration 34
Tests the GET /api/leads/voice-notes-dashboard endpoint for all 4 roles:
- Admin: Full access with filter options
- Power User: Scoped to assigned retail heads' stores
- Retail Head: Scoped to assigned stores
- Store Manager: Scoped to own store only
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
CREDENTIALS = {
    'admin': {'email': 'admin@retailflow.com', 'password': 'admin123'},
    'power': {'email': 'power@retailflow.com', 'password': 'power123'},
    'head': {'email': 'head@retailflow.com', 'password': 'head123'},
    'manager': {'email': 'manager@retailflow.com', 'password': 'manager123'},
    'crm': {'email': 'crm@retailflow.com', 'password': 'crm123'},
    'promoter': {'email': 'promoter@test.com', 'password': '123'},
}


def get_auth_token(role: str) -> str:
    """Get JWT token for a specific role."""
    creds = CREDENTIALS.get(role)
    if not creds:
        pytest.skip(f"No credentials for role: {role}")
    
    response = requests.post(f"{BASE_URL}/api/auth/login", json=creds)
    if response.status_code != 200:
        pytest.skip(f"Login failed for {role}: {response.status_code} - {response.text}")
    
    return response.json().get('token')


class TestVoiceNotesDashboardEndpoint:
    """Tests for GET /api/leads/voice-notes-dashboard"""
    
    def test_admin_access_returns_200(self):
        """Admin should have full access to voice notes dashboard"""
        token = get_auth_token('admin')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Verify response structure
        assert 'totalNotes' in data, "Response should contain totalNotes"
        assert 'sentimentCounts' in data, "Response should contain sentimentCounts"
        assert 'sentimentTrend' in data, "Response should contain sentimentTrend"
        assert 'topActions' in data, "Response should contain topActions"
        assert 'recentNotes' in data, "Response should contain recentNotes"
        
        # Verify sentimentCounts structure
        sc = data['sentimentCounts']
        assert 'positive' in sc, "sentimentCounts should have positive"
        assert 'neutral' in sc, "sentimentCounts should have neutral"
        assert 'negative' in sc, "sentimentCounts should have negative"
        
        # Verify types
        assert isinstance(data['totalNotes'], int), "totalNotes should be int"
        assert isinstance(data['sentimentTrend'], list), "sentimentTrend should be list"
        assert isinstance(data['topActions'], list), "topActions should be list"
        assert isinstance(data['recentNotes'], list), "recentNotes should be list"
        
        print(f"Admin dashboard: totalNotes={data['totalNotes']}, sentimentCounts={sc}")
    
    def test_power_user_access_returns_200(self):
        """Power user should have access scoped to assigned retail heads' stores"""
        token = get_auth_token('power')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'totalNotes' in data
        assert 'sentimentCounts' in data
        assert 'sentimentTrend' in data
        assert 'topActions' in data
        assert 'recentNotes' in data
        
        print(f"Power user dashboard: totalNotes={data['totalNotes']}")
    
    def test_head_access_returns_200(self):
        """Retail head should have access scoped to assigned stores"""
        token = get_auth_token('head')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'totalNotes' in data
        assert 'sentimentCounts' in data
        
        print(f"Head dashboard: totalNotes={data['totalNotes']}")
    
    def test_manager_access_returns_200(self):
        """Store manager should have access scoped to own store only"""
        token = get_auth_token('manager')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'totalNotes' in data
        assert 'sentimentCounts' in data
        
        print(f"Manager dashboard: totalNotes={data['totalNotes']}")
    
    def test_crm_access_returns_200(self):
        """CRM user should have full access (same as admin)"""
        token = get_auth_token('crm')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert 'totalNotes' in data
        
        print(f"CRM dashboard: totalNotes={data['totalNotes']}")
    
    def test_promoter_access_returns_403(self):
        """Promoter should NOT have access to voice notes dashboard"""
        token = get_auth_token('promoter')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 403, f"Expected 403 for promoter, got {response.status_code}: {response.text}"
        print("Promoter correctly denied access (403)")
    
    def test_unauthenticated_returns_401(self):
        """Unauthenticated request should return 401"""
        response = requests.get(f"{BASE_URL}/api/leads/voice-notes-dashboard")
        
        assert response.status_code == 401, f"Expected 401, got {response.status_code}"
        print("Unauthenticated request correctly denied (401)")


class TestVoiceNotesDashboardFilters:
    """Tests for filter parameters on voice notes dashboard"""
    
    def test_admin_with_date_filter(self):
        """Admin can filter by date range"""
        token = get_auth_token('admin')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            params={'date_from': '2025-01-01', 'date_to': '2026-12-31'},
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert 'totalNotes' in data
        print(f"Admin with date filter: totalNotes={data['totalNotes']}")
    
    def test_admin_with_store_filter(self):
        """Admin can filter by store_id"""
        token = get_auth_token('admin')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            params={'store_id': 'STORE001'},
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert 'totalNotes' in data
        print(f"Admin with store filter: totalNotes={data['totalNotes']}")
    
    def test_admin_with_retail_head_filter(self):
        """Admin can filter by retail_head_id"""
        token = get_auth_token('admin')
        response = requests.get(
            f"{BASE_URL}/api/leads/voice-notes-dashboard",
            params={'retail_head_id': 'some-head-id'},
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert 'totalNotes' in data
        print(f"Admin with retail_head filter: totalNotes={data['totalNotes']}")


class TestFilterOptionsEndpoint:
    """Tests for GET /api/leads/filter-options (used by VoiceNotesDashboard)"""
    
    def test_admin_filter_options(self):
        """Admin should get full filter options including retailHeads and stores"""
        token = get_auth_token('admin')
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        # Admin should see retailHeads
        assert 'retailHeads' in data, "Admin should see retailHeads filter option"
        assert 'stores' in data, "Admin should see stores filter option"
        
        print(f"Admin filter options: {len(data.get('retailHeads', []))} heads, {len(data.get('stores', []))} stores")
    
    def test_power_user_filter_options(self):
        """Power user should get filter options scoped to assigned heads"""
        token = get_auth_token('power')
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'stores' in data
        
        print(f"Power user filter options: {len(data.get('stores', []))} stores")
    
    def test_head_filter_options(self):
        """Head should get filter options scoped to assigned stores"""
        token = get_auth_token('head')
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert 'stores' in data
        
        print(f"Head filter options: {len(data.get('stores', []))} stores")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
