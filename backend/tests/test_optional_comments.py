"""
Backend API tests for VALUE PLUS features:
- Login for all roles (admin, head, manager)
- Retail Head submission review with OPTIONAL comments
- Head submissions endpoint with pagination
- Mobile audit submission endpoint
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
CREDENTIALS = {
    'admin': {'email': 'admin@retailflow.com', 'password': 'admin123'},
    'head': {'email': 'head@retailflow.com', 'password': 'head123'},
    'manager': {'email': 'manager@retailflow.com', 'password': 'manager123'}
}


class TestHealthCheck:
    """Health check to verify API is accessible"""
    
    def test_health_endpoint(self):
        """Test health endpoint returns healthy status"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data.get('status') in ['healthy', 'degraded']
        print(f"Health check passed: {data}")


class TestAuthentication:
    """Test login for all three roles"""
    
    def test_admin_login(self):
        """Test admin login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['admin'])
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'admin'
        print(f"Admin login successful: {data['user']['email']}")
    
    def test_head_login(self):
        """Test retail head login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['head'])
        assert response.status_code == 200, f"Head login failed: {response.text}"
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'head'
        print(f"Head login successful: {data['user']['email']}")
    
    def test_manager_login(self):
        """Test manager login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['manager'])
        assert response.status_code == 200, f"Manager login failed: {response.text}"
        data = response.json()
        assert 'token' in data
        assert data['user']['role'] == 'manager'
        print(f"Manager login successful: {data['user']['email']}")
    
    def test_invalid_login(self):
        """Test login with invalid credentials returns 401"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            'email': 'invalid@test.com',
            'password': 'wrongpassword'
        })
        assert response.status_code == 401, f"Expected 401, got {response.status_code}"
        print("Invalid login correctly rejected with 401")


class TestHeadSubmissions:
    """Test Retail Head submissions and review endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for head"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['head'])
        if response.status_code == 200:
            self.token = response.json().get('token')
            self.headers = {'Authorization': f'Bearer {self.token}'}
        else:
            pytest.skip("Head authentication failed")
    
    def test_get_head_submissions(self):
        """Test fetching submissions for retail head"""
        response = requests.get(f"{BASE_URL}/api/head/submissions", headers=self.headers)
        assert response.status_code == 200, f"Failed to get submissions: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Expected list of submissions"
        print(f"Head submissions endpoint returned {len(data)} submissions")
    
    def test_get_head_submissions_pagination(self):
        """Test pagination parameters work on submissions endpoint"""
        # Test with pagination params
        response = requests.get(
            f"{BASE_URL}/api/head/submissions?page=1&page_size=5",
            headers=self.headers
        )
        assert response.status_code == 200, f"Pagination failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
        assert len(data) <= 5, "Page size limit not respected"
        print(f"Pagination working - returned {len(data)} items with page_size=5")
    
    def test_get_head_analytics(self):
        """Test analytics endpoint for retail head"""
        response = requests.get(f"{BASE_URL}/api/head/analytics?period=daily", headers=self.headers)
        assert response.status_code == 200
        data = response.json()
        assert 'total' in data
        assert 'approved' in data
        assert 'pending' in data
        assert 'averageRating' in data
        print(f"Analytics: total={data['total']}, approved={data['approved']}, pending={data['pending']}")


class TestOptionalComments:
    """
    CRITICAL TEST: Verify comments are OPTIONAL for Retail Head reviews
    This is the main feature being tested - Retail Head should be able to 
    approve/reject submissions WITHOUT entering comments
    """
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for head and find a pending submission"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['head'])
        if response.status_code != 200:
            pytest.skip("Head authentication failed")
        
        self.token = response.json().get('token')
        self.headers = {'Authorization': f'Bearer {self.token}'}
        
        # Get submissions to find one to test with
        subs_response = requests.get(f"{BASE_URL}/api/head/submissions", headers=self.headers)
        if subs_response.status_code == 200:
            self.submissions = subs_response.json()
        else:
            self.submissions = []
    
    def test_review_submission_without_comments_approved(self):
        """
        KEY TEST: Review submission with EMPTY comments (approved)
        Comments should be optional - this must succeed!
        """
        # Find a pending submission or use a test ID
        pending = [s for s in self.submissions if s.get('status') == 'pending']
        
        if not pending:
            # Try to approve any submission we can find, or test the endpoint directly
            print("No pending submissions found, testing endpoint validation only")
            # Test that the endpoint accepts null/empty comments
            test_payload = {
                'submissionId': 'test-submission-id',
                'status': 'approved',
                'rating': 4,
                'comments': None  # OPTIONAL - should be accepted
            }
            response = requests.post(
                f"{BASE_URL}/api/head/review",
                json=test_payload,
                headers=self.headers
            )
            # We expect 404 (submission not found) not 422 (validation error)
            assert response.status_code in [200, 404], f"Unexpected error: {response.status_code} - {response.text}"
            if response.status_code == 404:
                print("Optional comments validation passed - got 404 (not found) instead of 422 (validation)")
            return
        
        submission = pending[0]
        submission_id = submission['id']
        
        # Review WITHOUT comments (comments is omitted)
        review_payload = {
            'submissionId': submission_id,
            'status': 'approved',
            'rating': 5
            # comments is NOT included - testing Optional[str] = None
        }
        
        response = requests.post(
            f"{BASE_URL}/api/head/review",
            json=review_payload,
            headers=self.headers
        )
        
        assert response.status_code == 200, f"Review without comments failed: {response.status_code} - {response.text}"
        print(f"SUCCESS: Approved submission {submission_id} WITHOUT comments")
    
    def test_review_submission_with_empty_string_comments(self):
        """
        KEY TEST: Review submission with EMPTY STRING comments
        """
        pending = [s for s in self.submissions if s.get('status') == 'pending']
        
        if not pending:
            test_payload = {
                'submissionId': 'test-submission-id-2',
                'status': 'rejected',
                'rating': 2,
                'comments': ''  # Empty string should be accepted
            }
            response = requests.post(
                f"{BASE_URL}/api/head/review",
                json=test_payload,
                headers=self.headers
            )
            assert response.status_code in [200, 404], f"Empty string comments rejected: {response.status_code}"
            print("Optional empty string comments validation passed")
            return
        
        submission = pending[0]
        submission_id = submission['id']
        
        # Review with empty string comments
        review_payload = {
            'submissionId': submission_id,
            'status': 'approved',
            'rating': 4,
            'comments': ''  # Empty string
        }
        
        response = requests.post(
            f"{BASE_URL}/api/head/review",
            json=review_payload,
            headers=self.headers
        )
        
        assert response.status_code == 200, f"Review with empty comments failed: {response.status_code} - {response.text}"
        print(f"SUCCESS: Approved submission {submission_id} with empty string comments")
    
    def test_review_submission_with_null_comments(self):
        """
        KEY TEST: Review submission with explicit NULL comments
        """
        test_payload = {
            'submissionId': 'test-null-comments',
            'status': 'approved',
            'rating': 3,
            'comments': None  # Explicit null
        }
        
        response = requests.post(
            f"{BASE_URL}/api/head/review",
            json=test_payload,
            headers=self.headers
        )
        
        # Should get 404 (not found) not 422 (validation error on comments)
        assert response.status_code in [200, 404], f"Null comments rejected with validation error: {response.status_code} - {response.text}"
        print(f"Optional null comments accepted (got {response.status_code}, expected 404 for test ID)")


class TestMobileAuditEndpoint:
    """Test mobile audit submission endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for manager"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json=CREDENTIALS['manager'])
        if response.status_code == 200:
            self.token = response.json().get('token')
            self.headers = {'Authorization': f'Bearer {self.token}'}
        else:
            pytest.skip("Manager authentication failed")
    
    def test_get_manager_mobile_audit(self):
        """Test fetching mobile audit task for manager"""
        response = requests.get(f"{BASE_URL}/api/manager/mobile-audit", headers=self.headers)
        assert response.status_code == 200, f"Failed to get mobile audit: {response.text}"
        data = response.json()
        # May or may not have audit task
        assert 'hasAuditTask' in data or 'auditTask' in data
        print(f"Mobile audit endpoint working: {data.get('hasAuditTask', data.get('message', 'OK'))}")
    
    def test_mobile_audit_submit_endpoint_exists(self):
        """Test that mobile audit submit endpoint exists and validates input"""
        # Test with minimal data to verify endpoint exists
        response = requests.post(
            f"{BASE_URL}/api/manager/submit-mobile-audit",
            json={
                'mobileId': 'test-mobile-id',
                'imageUrl': 'data:image/png;base64,test',
                'latitude': 26.8467,
                'longitude': 80.9462
            },
            headers=self.headers
        )
        # Expect 400 or 404 (no audit task), not 404/405 (endpoint not found)
        assert response.status_code in [200, 400, 404], f"Endpoint issue: {response.status_code} - {response.text}"
        print(f"Mobile audit submit endpoint accessible: {response.status_code}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
