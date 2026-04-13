"""
Test suite for Contacted Leads feature - Iteration 36
Tests:
1. Manager dashboard: contactedLeads count, contactedList array, actionList logic
2. Promoter dashboard: contactedLeads count, contactedList array
3. Head dashboard: summary with contacted/contactedRate, stores with contacted/contactedRate
4. Power dashboard: summary with contacted/contactedRate, stores/headBreakdown with contacted/contactedRate
5. CRM dashboard: contacted, contactedRate, closedWon, conversionRate fields
6. Report summary: contacted, contactedRate at top level and per store/promoter
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
CREDENTIALS = {
    'admin': {'email': 'admin@retailflow.com', 'password': 'admin123'},
    'crm': {'email': 'crm@retailflow.com', 'password': 'crm123'},
    'manager': {'email': 'manager@retailflow.com', 'password': 'manager123'},
    'head': {'email': 'head@retailflow.com', 'password': 'head123'},
    'power': {'email': 'power@retailflow.com', 'password': 'power123'},
}


@pytest.fixture(scope='module')
def api_client():
    """Shared requests session"""
    session = requests.Session()
    session.headers.update({'Content-Type': 'application/json'})
    return session


def get_token(api_client, role):
    """Get authentication token for a role"""
    creds = CREDENTIALS.get(role)
    if not creds:
        pytest.skip(f"No credentials for role: {role}")
    response = api_client.post(f"{BASE_URL}/api/auth/login", json=creds)
    if response.status_code == 200:
        return response.json().get('token')
    pytest.skip(f"Authentication failed for {role}: {response.status_code}")


class TestCRMDashboard:
    """Test CRM dashboard contacted fields"""
    
    def test_crm_dashboard_returns_contacted_fields(self, api_client):
        """CRM dashboard should return contacted, contactedRate, closedWon, conversionRate"""
        token = get_token(api_client, 'crm')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/crm",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify required fields exist
        assert 'totalLeads' in data, "Missing totalLeads field"
        assert 'contacted' in data, "Missing contacted field"
        assert 'contactedRate' in data, "Missing contactedRate field"
        assert 'closedWon' in data, "Missing closedWon field"
        assert 'conversionRate' in data, "Missing conversionRate field"
        assert 'hotPending' in data, "Missing hotPending field"
        
        # Verify data types
        assert isinstance(data['totalLeads'], int), "totalLeads should be int"
        assert isinstance(data['contacted'], int), "contacted should be int"
        assert isinstance(data['contactedRate'], (int, float)), "contactedRate should be numeric"
        assert isinstance(data['closedWon'], int), "closedWon should be int"
        assert isinstance(data['conversionRate'], (int, float)), "conversionRate should be numeric"
        
        # Verify rate calculations are reasonable
        if data['totalLeads'] > 0:
            expected_contacted_rate = round(data['contacted'] / data['totalLeads'] * 100, 1)
            assert abs(data['contactedRate'] - expected_contacted_rate) < 0.2, \
                f"contactedRate mismatch: expected ~{expected_contacted_rate}, got {data['contactedRate']}"
        
        print(f"CRM Dashboard: total={data['totalLeads']}, contacted={data['contacted']} ({data['contactedRate']}%), won={data['closedWon']} ({data['conversionRate']}%)")


class TestManagerDashboard:
    """Test Manager dashboard contacted fields and actionList logic"""
    
    def test_manager_dashboard_returns_contacted_fields(self, api_client):
        """Manager dashboard should return contactedLeads count and contactedList array"""
        token = get_token(api_client, 'manager')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/manager",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify required fields exist
        assert 'hotLeads' in data, "Missing hotLeads field"
        assert 'todayFollowups' in data, "Missing todayFollowups field"
        assert 'escalations' in data, "Missing escalations field"
        assert 'totalLeads' in data, "Missing totalLeads field"
        assert 'contactedLeads' in data, "Missing contactedLeads field"
        assert 'actionList' in data, "Missing actionList field"
        assert 'contactedList' in data, "Missing contactedList field"
        
        # Verify data types
        assert isinstance(data['contactedLeads'], int), "contactedLeads should be int"
        assert isinstance(data['actionList'], list), "actionList should be list"
        assert isinstance(data['contactedList'], list), "contactedList should be list"
        
        print(f"Manager Dashboard: total={data['totalLeads']}, contacted={data['contactedLeads']}, actionList={len(data['actionList'])}, contactedList={len(data['contactedList'])}")
    
    def test_manager_contacted_list_excludes_new_and_closed(self, api_client):
        """contactedList should only contain leads with status NOT in ['New', 'Closed Won', 'Closed Lost']"""
        token = get_token(api_client, 'manager')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/manager",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        excluded_statuses = ['New', 'Closed Won', 'Closed Lost']
        for lead in data['contactedList']:
            assert lead.get('status') not in excluded_statuses, \
                f"contactedList contains lead with status '{lead.get('status')}' which should be excluded"
        
        print(f"Manager contactedList: {len(data['contactedList'])} leads, all with valid contacted statuses")
    
    def test_manager_action_list_logic(self, api_client):
        """actionList should contain: New hot leads + any non-closed leads with follow-up today"""
        token = get_token(api_client, 'manager')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/manager",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        
        for lead in data['actionList']:
            status = lead.get('status', '')
            priority = lead.get('priority', '')
            follow_up = lead.get('nextFollowUpDate', '')
            
            # Lead should be either: (Hot AND New) OR (has follow-up today AND not closed)
            is_new_hot = (priority == 'Hot' and status == 'New')
            has_today_followup = (follow_up == today and status not in ['Closed Won', 'Closed Lost'])
            
            assert is_new_hot or has_today_followup, \
                f"actionList contains invalid lead: status={status}, priority={priority}, followUp={follow_up}"
        
        print(f"Manager actionList: {len(data['actionList'])} leads with valid action criteria")


class TestPromoterDashboard:
    """Test Promoter dashboard contacted fields"""
    
    def test_promoter_dashboard_returns_contacted_fields(self, api_client):
        """Promoter dashboard should return contactedLeads count and contactedList array"""
        # Use promoter credentials from test_credentials.md
        response = api_client.post(f"{BASE_URL}/api/auth/login", json={
            'email': 'promoter@test.com',
            'password': '123'
        })
        
        if response.status_code != 200:
            pytest.skip("Promoter login failed - may not have test promoter user")
        
        token = response.json().get('token')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/promoter",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify required fields exist
        assert 'totalLeads' in data, "Missing totalLeads field"
        assert 'activeLeads' in data, "Missing activeLeads field"
        assert 'closedWon' in data, "Missing closedWon field"
        assert 'contactedLeads' in data, "Missing contactedLeads field"
        assert 'todayFollowups' in data, "Missing todayFollowups field"
        assert 'actionList' in data, "Missing actionList field"
        assert 'contactedList' in data, "Missing contactedList field"
        
        # Verify data types
        assert isinstance(data['contactedLeads'], int), "contactedLeads should be int"
        assert isinstance(data['contactedList'], list), "contactedList should be list"
        
        print(f"Promoter Dashboard: total={data['totalLeads']}, contacted={data['contactedLeads']}, contactedList={len(data['contactedList'])}")


class TestHeadDashboard:
    """Test Head dashboard contacted fields"""
    
    def test_head_dashboard_summary_has_contacted_fields(self, api_client):
        """Head dashboard summary should have contacted, contactedRate, closedWon, conversionRate"""
        token = get_token(api_client, 'head')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/head",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify summary structure
        assert 'summary' in data, "Missing summary field"
        summary = data['summary']
        
        assert 'totalLeads' in summary, "Missing totalLeads in summary"
        assert 'contacted' in summary, "Missing contacted in summary"
        assert 'contactedRate' in summary, "Missing contactedRate in summary"
        assert 'closedWon' in summary, "Missing closedWon in summary"
        assert 'conversionRate' in summary, "Missing conversionRate in summary"
        assert 'hotLeads' in summary, "Missing hotLeads in summary"
        assert 'overdueFollowups' in summary, "Missing overdueFollowups in summary"
        
        print(f"Head Summary: total={summary['totalLeads']}, contacted={summary['contacted']} ({summary['contactedRate']}%), won={summary['closedWon']} ({summary['conversionRate']}%)")
    
    def test_head_dashboard_stores_have_contacted_fields(self, api_client):
        """Head dashboard stores should have contacted and contactedRate per store"""
        token = get_token(api_client, 'head')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/head",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'stores' in data, "Missing stores field"
        
        for store in data['stores']:
            assert 'storeId' in store, "Missing storeId in store"
            assert 'storeName' in store, "Missing storeName in store"
            assert 'totalLeads' in store, "Missing totalLeads in store"
            assert 'contacted' in store, "Missing contacted in store"
            assert 'contactedRate' in store, "Missing contactedRate in store"
            assert 'closedWon' in store, "Missing closedWon in store"
            assert 'conversionRate' in store, "Missing conversionRate in store"
            
            # Verify rate calculation
            if store['totalLeads'] > 0:
                expected_rate = round(store['contacted'] / store['totalLeads'] * 100, 1)
                assert abs(store['contactedRate'] - expected_rate) < 0.2, \
                    f"Store {store['storeId']} contactedRate mismatch"
        
        print(f"Head Dashboard: {len(data['stores'])} stores with contacted fields")


class TestPowerDashboard:
    """Test Power User dashboard contacted fields"""
    
    def test_power_dashboard_summary_has_contacted_fields(self, api_client):
        """Power dashboard summary should have contacted, contactedRate, closedWon, conversionRate"""
        token = get_token(api_client, 'power')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/power",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify summary structure
        assert 'summary' in data, "Missing summary field"
        summary = data['summary']
        
        assert 'totalLeads' in summary, "Missing totalLeads in summary"
        assert 'contacted' in summary, "Missing contacted in summary"
        assert 'contactedRate' in summary, "Missing contactedRate in summary"
        assert 'closedWon' in summary, "Missing closedWon in summary"
        assert 'conversionRate' in summary, "Missing conversionRate in summary"
        
        print(f"Power Summary: total={summary['totalLeads']}, contacted={summary['contacted']} ({summary['contactedRate']}%), won={summary['closedWon']} ({summary['conversionRate']}%)")
    
    def test_power_dashboard_stores_have_contacted_fields(self, api_client):
        """Power dashboard stores should have contacted and contactedRate per store"""
        token = get_token(api_client, 'power')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/power",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'stores' in data, "Missing stores field"
        
        for store in data['stores']:
            assert 'contacted' in store, f"Missing contacted in store {store.get('storeId')}"
            assert 'contactedRate' in store, f"Missing contactedRate in store {store.get('storeId')}"
        
        print(f"Power Dashboard: {len(data['stores'])} stores with contacted fields")
    
    def test_power_dashboard_head_breakdown_has_contacted_fields(self, api_client):
        """Power dashboard headBreakdown should have contacted and contactedRate per head"""
        token = get_token(api_client, 'power')
        response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/power",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'headBreakdown' in data, "Missing headBreakdown field"
        
        for head in data['headBreakdown']:
            assert 'contacted' in head, f"Missing contacted in head {head.get('retailHeadId')}"
            assert 'contactedRate' in head, f"Missing contactedRate in head {head.get('retailHeadId')}"
        
        print(f"Power Dashboard: {len(data['headBreakdown'])} heads with contacted fields")


class TestReportSummary:
    """Test Lead Report Summary contacted fields"""
    
    def test_report_summary_has_contacted_fields(self, api_client):
        """Report summary should have contacted, contactedRate at top level"""
        token = get_token(api_client, 'crm')
        response = api_client.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Verify top-level fields
        assert 'totalLeads' in data, "Missing totalLeads field"
        assert 'contacted' in data, "Missing contacted field"
        assert 'contactedRate' in data, "Missing contactedRate field"
        assert 'closedWon' in data, "Missing closedWon field"
        assert 'conversionRate' in data, "Missing conversionRate field"
        
        print(f"Report Summary: total={data['totalLeads']}, contacted={data['contacted']} ({data['contactedRate']}%), won={data['closedWon']} ({data['conversionRate']}%)")
    
    def test_report_summary_store_report_has_contacted_fields(self, api_client):
        """Report summary storeReport should have contacted, contactedRate per store"""
        token = get_token(api_client, 'crm')
        response = api_client.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'storeReport' in data, "Missing storeReport field"
        
        for store in data['storeReport']:
            assert 'contacted' in store, f"Missing contacted in store {store.get('storeId')}"
            assert 'contactedRate' in store, f"Missing contactedRate in store {store.get('storeId')}"
        
        print(f"Report Summary: {len(data['storeReport'])} stores with contacted fields")
    
    def test_report_summary_promoter_report_has_contacted_fields(self, api_client):
        """Report summary promoterReport should have contacted, contactedRate per promoter"""
        token = get_token(api_client, 'crm')
        response = api_client.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'promoterReport' in data, "Missing promoterReport field"
        
        for promoter in data['promoterReport']:
            assert 'contacted' in promoter, f"Missing contacted in promoter {promoter.get('promoterId')}"
            assert 'contactedRate' in promoter, f"Missing contactedRate in promoter {promoter.get('promoterId')}"
        
        print(f"Report Summary: {len(data['promoterReport'])} promoters with contacted fields")


class TestDataConsistency:
    """Test data consistency across endpoints"""
    
    def test_crm_and_report_totals_match(self, api_client):
        """CRM dashboard and report summary should have consistent totals"""
        token = get_token(api_client, 'crm')
        
        crm_response = api_client.get(
            f"{BASE_URL}/api/leads/dashboard/crm",
            headers={'Authorization': f'Bearer {token}'}
        )
        report_response = api_client.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {token}'}
        )
        
        assert crm_response.status_code == 200
        assert report_response.status_code == 200
        
        crm_data = crm_response.json()
        report_data = report_response.json()
        
        # Totals should match (both are unfiltered CRM views)
        assert crm_data['totalLeads'] == report_data['totalLeads'], \
            f"Total leads mismatch: CRM={crm_data['totalLeads']}, Report={report_data['totalLeads']}"
        assert crm_data['contacted'] == report_data['contacted'], \
            f"Contacted mismatch: CRM={crm_data['contacted']}, Report={report_data['contacted']}"
        assert crm_data['closedWon'] == report_data['closedWon'], \
            f"ClosedWon mismatch: CRM={crm_data['closedWon']}, Report={report_data['closedWon']}"
        
        print(f"Data consistency verified: total={crm_data['totalLeads']}, contacted={crm_data['contacted']}, won={crm_data['closedWon']}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
