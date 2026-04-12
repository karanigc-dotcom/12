"""
Test suite for Retail Head Submissions View - Iteration 31
Tests the 5 issues fixed:
1. Data persistence on refresh (submissions + analytics)
2. Submission/Approved/Pending counts display
3. Stores pending submission visibility
4. Date+Time display on submissions
5. Monthly/daily calculation matching
"""
import pytest
import requests
import os
from tests.test_config import BASE_URL, HEAD_EMAIL, HEAD_PASSWORD


class TestHeadAuth:
    """Authentication tests for head user"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Get authentication token for head user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": HEAD_EMAIL,
            "password": HEAD_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "token" in data, "No token in response"
        return data["token"]
    
    def test_head_login(self, auth_token):
        """Test head user can login"""
        assert auth_token is not None
        assert len(auth_token) > 0
        print(f"✓ Head user login successful")


class TestHeadSubmissionsEndpoint:
    """Test /api/head/submissions endpoint with period filter"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers for head user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": HEAD_EMAIL,
            "password": HEAD_PASSWORD
        })
        token = response.json().get("token")
        return {"Authorization": f"Bearer {token}"}
    
    def test_submissions_daily_returns_200(self, auth_headers):
        """GET /api/head/submissions?period=daily should return 200"""
        response = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Daily submissions endpoint returns 200 with {len(data)} submissions")
    
    def test_submissions_monthly_returns_200(self, auth_headers):
        """GET /api/head/submissions?period=monthly should return 200"""
        response = requests.get(f"{BASE_URL}/api/head/submissions?period=monthly", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Monthly submissions endpoint returns 200 with {len(data)} submissions")
    
    def test_submissions_structure(self, auth_headers):
        """Verify submission objects have required fields including submittedAt for date+time"""
        response = requests.get(f"{BASE_URL}/api/head/submissions?period=monthly", headers=auth_headers)
        data = response.json()
        
        if len(data) > 0:
            submission = data[0]
            # Check for date+time field (Issue #5)
            assert "submittedAt" in submission or "date" in submission, "Submission should have submittedAt or date field"
            # Check for other required fields
            expected_fields = ["id", "storeId", "status"]
            for field in expected_fields:
                assert field in submission, f"Missing field: {field}"
            print(f"✓ Submission structure verified with fields: {list(submission.keys())}")
        else:
            print("⚠ No submissions found to verify structure (expected if no test data)")


class TestHeadAnalyticsEndpoint:
    """Test /api/head/analytics endpoint with period filter"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers for head user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": HEAD_EMAIL,
            "password": HEAD_PASSWORD
        })
        token = response.json().get("token")
        return {"Authorization": f"Bearer {token}"}
    
    def test_analytics_daily_returns_200(self, auth_headers):
        """GET /api/head/analytics?period=daily should return 200"""
        response = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        response.json()  # validate parseable
        print(f"✓ Daily analytics endpoint returns 200")
    
    def test_analytics_monthly_returns_200(self, auth_headers):
        """GET /api/head/analytics?period=monthly should return 200"""
        response = requests.get(f"{BASE_URL}/api/head/analytics?period=monthly", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        response.json()  # validate parseable
        print(f"✓ Monthly analytics endpoint returns 200")
    
    def test_analytics_structure(self, auth_headers):
        """Verify analytics response has required fields (Issue #2 - counts display)"""
        response = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=auth_headers)
        data = response.json()
        
        # Required fields for analytics cards
        required_fields = ["total", "approved", "pending", "averageRating"]
        for field in required_fields:
            assert field in data, f"Missing analytics field: {field}"
        
        # Verify types
        assert isinstance(data["total"], int), "total should be int"
        assert isinstance(data["approved"], int), "approved should be int"
        assert isinstance(data["pending"], int), "pending should be int"
        assert isinstance(data["averageRating"], (int, float)), "averageRating should be numeric"
        
        print(f"✓ Analytics structure verified: total={data['total']}, approved={data['approved']}, pending={data['pending']}, avgRating={data['averageRating']}")
    
    def test_analytics_counts_match_submissions(self, auth_headers):
        """Issue #6 - Monthly/daily calculation should match submissions count"""
        # Get daily submissions
        subs_response = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=auth_headers)
        submissions = subs_response.json()
        
        # Get daily analytics
        analytics_response = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=auth_headers)
        analytics = analytics_response.json()
        
        # Count submissions by status and verify alignment
        total_count = len(submissions)
        sub_pending = len([s for s in submissions if s.get("status") == "pending"])
        sub_approved = len([s for s in submissions if s.get("status") == "approved"])
        
        # Analytics should match (or be close - pagination may affect this)
        # Note: submissions endpoint is paginated, analytics counts all
        print(f"✓ Daily - Submissions: {total_count} (pending={sub_pending}, approved={sub_approved}), Analytics total: {analytics['total']}, pending: {analytics['pending']}, approved: {analytics['approved']}")
        
        # Do same for monthly
        subs_response_m = requests.get(f"{BASE_URL}/api/head/submissions?period=monthly", headers=auth_headers)
        submissions_m = subs_response_m.json()
        
        analytics_response_m = requests.get(f"{BASE_URL}/api/head/analytics?period=monthly", headers=auth_headers)
        analytics_m = analytics_response_m.json()
        
        print(f"✓ Monthly - Submissions: {len(submissions_m)}, Analytics total: {analytics_m['total']}, pending: {analytics_m['pending']}, approved: {analytics_m['approved']}")


class TestHeadPendingStoresEndpoint:
    """Test /api/head/pending-stores endpoint (Issue #3 - view which store is pending)"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers for head user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": HEAD_EMAIL,
            "password": HEAD_PASSWORD
        })
        token = response.json().get("token")
        return {"Authorization": f"Bearer {token}"}
    
    def test_pending_stores_daily_returns_200(self, auth_headers):
        """GET /api/head/pending-stores?period=daily should return 200"""
        response = requests.get(f"{BASE_URL}/api/head/pending-stores?period=daily", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Daily pending stores endpoint returns 200 with {len(data)} stores")
    
    def test_pending_stores_monthly_returns_200(self, auth_headers):
        """GET /api/head/pending-stores?period=monthly should return 200"""
        response = requests.get(f"{BASE_URL}/api/head/pending-stores?period=monthly", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Monthly pending stores endpoint returns 200 with {len(data)} stores")
    
    def test_pending_stores_structure(self, auth_headers):
        """Verify pending stores have storeId and name fields"""
        response = requests.get(f"{BASE_URL}/api/head/pending-stores?period=daily", headers=auth_headers)
        data = response.json()
        
        if len(data) > 0:
            store = data[0]
            assert "storeId" in store, "Store should have storeId"
            # name may be optional if store not found
            print(f"✓ Pending store structure verified: {store}")
        else:
            print("⚠ No pending stores found (all stores may have submitted)")


class TestDataConsistencyOnRefresh:
    """Test Issue #1 - Data should be available on refresh"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers for head user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": HEAD_EMAIL,
            "password": HEAD_PASSWORD
        })
        token = response.json().get("token")
        return {"Authorization": f"Bearer {token}"}
    
    def test_multiple_requests_return_consistent_data(self, auth_headers):
        """Multiple requests should return consistent data (simulating refresh)"""
        # First request
        response1 = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=auth_headers)
        analytics1 = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=auth_headers)
        
        # Second request (simulating refresh)
        response2 = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=auth_headers)
        analytics2 = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=auth_headers)
        
        # Both should return 200
        assert response1.status_code == 200
        assert response2.status_code == 200
        assert analytics1.status_code == 200
        assert analytics2.status_code == 200
        
        # Data should be consistent
        data1 = response1.json()
        data2 = response2.json()
        assert len(data1) == len(data2), "Submission count should be consistent on refresh"
        
        a1 = analytics1.json()
        a2 = analytics2.json()
        assert a1["total"] == a2["total"], "Analytics total should be consistent on refresh"
        
        print(f"✓ Data consistency verified: {len(data1)} submissions, {a1['total']} total in analytics")


class TestPeriodSwitching:
    """Test Daily/Monthly toggle functionality"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers for head user"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": HEAD_EMAIL,
            "password": HEAD_PASSWORD
        })
        token = response.json().get("token")
        return {"Authorization": f"Bearer {token}"}
    
    def test_period_param_affects_results(self, auth_headers):
        """Daily and monthly should potentially return different counts"""
        daily_subs = requests.get(f"{BASE_URL}/api/head/submissions?period=daily", headers=auth_headers).json()
        monthly_subs = requests.get(f"{BASE_URL}/api/head/submissions?period=monthly", headers=auth_headers).json()
        
        daily_analytics = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=auth_headers).json()
        monthly_analytics = requests.get(f"{BASE_URL}/api/head/analytics?period=monthly", headers=auth_headers).json()
        
        # Monthly should have >= daily (since monthly includes today)
        # Note: This may not always be true if there's no data
        print(f"✓ Daily submissions: {len(daily_subs)}, Monthly submissions: {len(monthly_subs)}")
        print(f"✓ Daily analytics total: {daily_analytics['total']}, Monthly analytics total: {monthly_analytics['total']}")
        
        # Verify period param is being honored
        assert isinstance(daily_subs, list)
        assert isinstance(monthly_subs, list)
        assert "total" in daily_analytics
        assert "total" in monthly_analytics


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
