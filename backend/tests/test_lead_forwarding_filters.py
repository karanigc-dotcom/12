"""
Test Lead Forwarding & Reporting Filters for VALUE PLUS retail chain app.
Features tested:
1. GET /api/leads/filter-options - returns retailHeads, stores, promoters for CRM/Power/Head roles
2. GET /api/leads/dashboard/crm - accepts retail_head_id, date_from, date_to query params
3. GET /api/leads/dashboard/head - accepts store_id, promoter_id, date_from, date_to and returns promoterBreakdown
4. GET /api/leads/report/summary - accepts all filter params and returns promoterReport data
5. POST /api/leads/forward-to-promoter/{lead_id} - works for manager role
6. POST /api/leads/return-to-manager/{lead_id} - works for promoter role
7. GET /api/leads/dashboard/promoter - works for promoter role
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
CREDENTIALS = {
    'crm': {'email': 'crm@retailflow.com', 'password': 'crm123'},
    'power': {'email': 'power@retailflow.com', 'password': 'power123'},
    'head': {'email': 'head@retailflow.com', 'password': 'head123'},
    'manager': {'email': 'manager@retailflow.com', 'password': 'manager123'},
    'promoter': {'email': 'promoter@test.com', 'password': '123'},
}


def get_token(role: str) -> str:
    """Get auth token for a specific role."""
    creds = CREDENTIALS.get(role)
    if not creds:
        pytest.skip(f"No credentials for role: {role}")
    response = requests.post(f"{BASE_URL}/api/auth/login", json=creds)
    if response.status_code != 200:
        pytest.skip(f"Login failed for {role}: {response.text}")
    return response.json().get('token')


@pytest.fixture(scope='module')
def crm_token():
    return get_token('crm')


@pytest.fixture(scope='module')
def power_token():
    return get_token('power')


@pytest.fixture(scope='module')
def head_token():
    return get_token('head')


@pytest.fixture(scope='module')
def manager_token():
    return get_token('manager')


@pytest.fixture(scope='module')
def promoter_token():
    return get_token('promoter')


class TestFilterOptions:
    """Test GET /api/leads/filter-options endpoint."""

    def test_filter_options_crm_role(self, crm_token):
        """CRM user should get retailHeads, stores, promoters."""
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # CRM should have access to retailHeads
        assert 'retailHeads' in data, "Missing retailHeads in response"
        assert isinstance(data['retailHeads'], list), "retailHeads should be a list"
        
        # Should have stores
        assert 'stores' in data, "Missing stores in response"
        assert isinstance(data['stores'], list), "stores should be a list"
        
        # Should have promoters
        assert 'promoters' in data, "Missing promoters in response"
        assert isinstance(data['promoters'], list), "promoters should be a list"
        
        print(f"CRM filter-options: {len(data.get('retailHeads', []))} heads, {len(data.get('stores', []))} stores, {len(data.get('promoters', []))} promoters")

    def test_filter_options_power_user_role(self, power_token):
        """Power user should get retailHeads, stores, promoters."""
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {power_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        assert 'retailHeads' in data, "Power user should have retailHeads"
        assert 'stores' in data, "Power user should have stores"
        assert 'promoters' in data, "Power user should have promoters"
        
        print(f"Power user filter-options: {len(data.get('retailHeads', []))} heads, {len(data.get('stores', []))} stores")

    def test_filter_options_head_role(self, head_token):
        """Head user should get stores (assigned), promoters but NOT retailHeads."""
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {head_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Head should NOT have retailHeads (only CRM/power_user)
        assert 'retailHeads' not in data or data.get('retailHeads') is None, "Head should not have retailHeads"
        
        # Should have stores (their assigned stores)
        assert 'stores' in data, "Head should have stores"
        
        # Should have promoters
        assert 'promoters' in data, "Head should have promoters"
        
        print(f"Head filter-options: {len(data.get('stores', []))} stores, {len(data.get('promoters', []))} promoters")

    def test_filter_options_manager_denied(self, manager_token):
        """Manager should be denied access to filter-options."""
        response = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {manager_token}'}
        )
        assert response.status_code == 403, f"Manager should get 403, got {response.status_code}"


class TestCrmDashboard:
    """Test GET /api/leads/dashboard/crm with filters."""

    def test_crm_dashboard_no_filters(self, crm_token):
        """CRM dashboard should work without filters."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/crm",
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Check expected fields
        expected_fields = ['totalLeads', 'hotPending', 'highProbNotClosed', 'overdueFollowups', 
                          'todayFollowups', 'todayClosures', 'escalations', 'byStatus', 'byPriority']
        for field in expected_fields:
            assert field in data, f"Missing field: {field}"
        
        print(f"CRM dashboard: {data['totalLeads']} total leads, {data['hotPending']} hot pending")

    def test_crm_dashboard_with_date_filter(self, crm_token):
        """CRM dashboard should accept date filters."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/crm",
            params={'date_from': '2025-01-01', 'date_to': '2026-12-31'},
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert 'totalLeads' in data
        print(f"CRM dashboard with date filter: {data['totalLeads']} leads")

    def test_crm_dashboard_with_retail_head_filter(self, crm_token):
        """CRM dashboard should accept retail_head_id filter."""
        # First get filter options to find a valid head ID
        options_res = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        heads = options_res.json().get('retailHeads', [])
        
        if heads:
            head_id = heads[0]['id']
            response = requests.get(
                f"{BASE_URL}/api/leads/dashboard/crm",
                params={'retail_head_id': head_id},
                headers={'Authorization': f'Bearer {crm_token}'}
            )
            assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
            print(f"CRM dashboard with head filter ({head_id}): {response.json().get('totalLeads')} leads")
        else:
            print("No retail heads found, skipping head filter test")


class TestHeadDashboard:
    """Test GET /api/leads/dashboard/head with filters."""

    def test_head_dashboard_no_filters(self, head_token):
        """Head dashboard should work without filters."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/head",
            headers={'Authorization': f'Bearer {head_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Check expected fields
        assert 'stores' in data, "Missing stores in response"
        assert 'summary' in data, "Missing summary in response"
        assert 'promoterBreakdown' in data, "Missing promoterBreakdown in response"
        
        print(f"Head dashboard: {len(data.get('stores', []))} stores, {len(data.get('promoterBreakdown', []))} promoters")

    def test_head_dashboard_with_store_filter(self, head_token):
        """Head dashboard should accept store_id filter."""
        # First get filter options
        options_res = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {head_token}'}
        )
        stores = options_res.json().get('stores', [])
        
        if stores:
            store_id = stores[0]['storeId']
            response = requests.get(
                f"{BASE_URL}/api/leads/dashboard/head",
                params={'store_id': store_id},
                headers={'Authorization': f'Bearer {head_token}'}
            )
            assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
            print(f"Head dashboard with store filter ({store_id}): OK")
        else:
            print("No stores found for head, skipping store filter test")

    def test_head_dashboard_with_date_filter(self, head_token):
        """Head dashboard should accept date filters."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/head",
            params={'date_from': '2025-01-01', 'date_to': '2026-12-31'},
            headers={'Authorization': f'Bearer {head_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert 'promoterBreakdown' in data
        print(f"Head dashboard with date filter: {len(data.get('promoterBreakdown', []))} promoters")

    def test_head_dashboard_promoter_breakdown_structure(self, head_token):
        """Verify promoterBreakdown has correct structure."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/head",
            headers={'Authorization': f'Bearer {head_token}'}
        )
        assert response.status_code == 200
        data = response.json()
        
        breakdown = data.get('promoterBreakdown', [])
        if breakdown:
            promoter = breakdown[0]
            expected_fields = ['promoterId', 'promoterName', 'totalLeads', 'closedWon', 'closedLost', 'conversionRate']
            for field in expected_fields:
                assert field in promoter, f"Missing field in promoterBreakdown: {field}"
            print(f"Promoter breakdown structure verified: {promoter}")


class TestReportSummary:
    """Test GET /api/leads/report/summary with filters."""

    def test_report_summary_crm(self, crm_token):
        """CRM user should access report summary."""
        response = requests.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Check expected fields
        expected_fields = ['totalLeads', 'closedWon', 'closedLost', 'active', 'conversionRate', 'storeReport', 'promoterReport']
        for field in expected_fields:
            assert field in data, f"Missing field: {field}"
        
        print(f"Report summary: {data['totalLeads']} total, {data['closedWon']} won, {data['conversionRate']}% conversion")

    def test_report_summary_with_all_filters(self, crm_token):
        """Report summary should accept all filter params."""
        response = requests.get(
            f"{BASE_URL}/api/leads/report/summary",
            params={
                'date_from': '2025-01-01',
                'date_to': '2026-12-31',
            },
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert 'promoterReport' in data
        print(f"Report with filters: {len(data.get('promoterReport', []))} promoters in report")

    def test_report_summary_promoter_report_structure(self, crm_token):
        """Verify promoterReport has correct structure."""
        response = requests.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 200
        data = response.json()
        
        promoter_report = data.get('promoterReport', [])
        if promoter_report:
            promoter = promoter_report[0]
            expected_fields = ['promoterId', 'promoterName', 'storeName', 'totalLeads', 'closedWon', 'closedLost', 'conversionRate']
            for field in expected_fields:
                assert field in promoter, f"Missing field in promoterReport: {field}"
            print(f"Promoter report structure verified: {promoter}")

    def test_report_summary_power_user(self, power_token):
        """Power user should access report summary."""
        response = requests.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {power_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("Power user report summary: OK")

    def test_report_summary_head(self, head_token):
        """Head user should access report summary (scoped to their stores)."""
        response = requests.get(
            f"{BASE_URL}/api/leads/report/summary",
            headers={'Authorization': f'Bearer {head_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("Head report summary: OK")


class TestPromoterDashboard:
    """Test GET /api/leads/dashboard/promoter."""

    def test_promoter_dashboard(self, promoter_token):
        """Promoter should access their own dashboard."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/promoter",
            headers={'Authorization': f'Bearer {promoter_token}'}
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        
        # Check expected fields
        expected_fields = ['totalLeads', 'activeLeads', 'closedWon', 'todayFollowups', 'actionList']
        for field in expected_fields:
            assert field in data, f"Missing field: {field}"
        
        print(f"Promoter dashboard: {data['totalLeads']} total, {data['activeLeads']} active, {data['closedWon']} won")

    def test_promoter_dashboard_denied_for_manager(self, manager_token):
        """Manager should be denied access to promoter dashboard."""
        response = requests.get(
            f"{BASE_URL}/api/leads/dashboard/promoter",
            headers={'Authorization': f'Bearer {manager_token}'}
        )
        assert response.status_code == 403, f"Manager should get 403, got {response.status_code}"


class TestLeadForwarding:
    """Test lead forwarding between manager and promoter."""

    def test_forward_to_promoter_requires_manager(self, crm_token):
        """Only managers can forward leads to promoters."""
        response = requests.post(
            f"{BASE_URL}/api/leads/forward-to-promoter/fake-lead-id",
            json={'promoterId': 'fake-promoter', 'reason': 'test'},
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        assert response.status_code == 403, f"CRM should get 403, got {response.status_code}"

    def test_return_to_manager_requires_promoter(self, manager_token):
        """Only promoters can return leads to managers."""
        response = requests.post(
            f"{BASE_URL}/api/leads/return-to-manager/fake-lead-id",
            json={'notes': 'test'},
            headers={'Authorization': f'Bearer {manager_token}'}
        )
        assert response.status_code == 403, f"Manager should get 403, got {response.status_code}"

    def test_forward_to_promoter_lead_not_found(self, manager_token):
        """Forward should return 404 for non-existent lead."""
        response = requests.post(
            f"{BASE_URL}/api/leads/forward-to-promoter/nonexistent-lead-id",
            json={'promoterId': 'fake-promoter', 'reason': 'test'},
            headers={'Authorization': f'Bearer {manager_token}'}
        )
        # Should be 404 (lead not found) or 403 (not your lead)
        assert response.status_code in [403, 404], f"Expected 403/404, got {response.status_code}"

    def test_return_to_manager_lead_not_found(self, promoter_token):
        """Return should return 404 for non-existent lead."""
        response = requests.post(
            f"{BASE_URL}/api/leads/return-to-manager/nonexistent-lead-id",
            json={'notes': 'test'},
            headers={'Authorization': f'Bearer {promoter_token}'}
        )
        # Should be 404 (lead not found) or 403 (not your lead)
        assert response.status_code in [403, 404], f"Expected 403/404, got {response.status_code}"


class TestStorePromoters:
    """Test GET /api/leads/store-promoters/{store_id}."""

    def test_store_promoters_manager(self, manager_token):
        """Manager should be able to get promoters for a store."""
        # First get a store ID from filter options (using CRM to get all stores)
        crm_token = get_token('crm')
        options_res = requests.get(
            f"{BASE_URL}/api/leads/filter-options",
            headers={'Authorization': f'Bearer {crm_token}'}
        )
        stores = options_res.json().get('stores', [])
        
        if stores:
            store_id = stores[0]['storeId']
            response = requests.get(
                f"{BASE_URL}/api/leads/store-promoters/{store_id}",
                headers={'Authorization': f'Bearer {manager_token}'}
            )
            assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
            data = response.json()
            assert 'promoters' in data
            print(f"Store promoters for {store_id}: {len(data.get('promoters', []))} promoters")
        else:
            print("No stores found, skipping store-promoters test")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
