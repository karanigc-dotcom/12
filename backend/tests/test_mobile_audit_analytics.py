"""
Test Mobile Audit Analytics Feature
Tests the mobileAuditAnalytics field in both admin and head detailed-analytics endpoints
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestMobileAuditAnalytics:
    """Tests for mobile audit analytics in detailed-analytics endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        self.admin_email = "admin@retailflow.com"
        self.admin_password = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        self.head_email = "head@retailflow.com"
        self.head_password = os.environ.get("TEST_HEAD_PASSWORD", "head123")
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def get_auth_token(self, email, password):
        """Helper to get auth token"""
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": email,
            "password": password
        })
        if response.status_code == 200:
            return response.json().get("token")
        return None
    
    # Admin Analytics Tests
    def test_admin_detailed_analytics_endpoint_returns_200(self):
        """Test that admin detailed analytics endpoint returns 200"""
        token = self.get_auth_token(self.admin_email, self.admin_password)
        assert token is not None, "Failed to get admin auth token"
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/admin/detailed-analytics")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Admin detailed analytics endpoint returns 200")
    
    def test_admin_detailed_analytics_contains_mobile_audit_field(self):
        """Test that admin analytics response contains mobileAuditAnalytics field"""
        token = self.get_auth_token(self.admin_email, self.admin_password)
        assert token is not None, "Failed to get admin auth token"
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/admin/detailed-analytics")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "mobileAuditAnalytics" in data, "mobileAuditAnalytics field missing from response"
        print("PASS: Admin analytics contains mobileAuditAnalytics field")
    
    def test_admin_mobile_audit_has_weekly_stats(self):
        """Test that admin mobile audit analytics has weekly stats"""
        token = self.get_auth_token(self.admin_email, self.admin_password)
        assert token is not None
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/admin/detailed-analytics")
        
        data = response.json()
        audit_analytics = data.get("mobileAuditAnalytics", {})
        weekly = audit_analytics.get("weekly", {})
        
        # Check weekly stats structure
        assert "totalAudits" in weekly, "weekly.totalAudits missing"
        assert "verifiedAudits" in weekly, "weekly.verifiedAudits missing"
        assert "needsReviewAudits" in weekly, "weekly.needsReviewAudits missing"
        assert "failedAudits" in weekly, "weekly.failedAudits missing"
        assert "correctPercentage" in weekly, "weekly.correctPercentage missing"
        
        # Verify types
        assert isinstance(weekly["totalAudits"], int), "totalAudits should be int"
        assert isinstance(weekly["correctPercentage"], (int, float)), "correctPercentage should be number"
        
        print(f"PASS: Admin weekly stats structure correct. Weekly: {weekly}")
    
    def test_admin_mobile_audit_has_monthly_stats(self):
        """Test that admin mobile audit analytics has monthly stats"""
        token = self.get_auth_token(self.admin_email, self.admin_password)
        assert token is not None
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/admin/detailed-analytics")
        
        data = response.json()
        audit_analytics = data.get("mobileAuditAnalytics", {})
        monthly = audit_analytics.get("monthly", {})
        
        # Check monthly stats structure
        assert "totalAudits" in monthly, "monthly.totalAudits missing"
        assert "verifiedAudits" in monthly, "monthly.verifiedAudits missing"
        assert "needsReviewAudits" in monthly, "monthly.needsReviewAudits missing"
        assert "failedAudits" in monthly, "monthly.failedAudits missing"
        assert "correctPercentage" in monthly, "monthly.correctPercentage missing"
        
        print(f"PASS: Admin monthly stats structure correct. Monthly: {monthly}")
    
    # Head Analytics Tests
    def test_head_detailed_analytics_endpoint_returns_200(self):
        """Test that head detailed analytics endpoint returns 200"""
        token = self.get_auth_token(self.head_email, self.head_password)
        assert token is not None, "Failed to get head auth token"
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/head/detailed-analytics")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Head detailed analytics endpoint returns 200")
    
    def test_head_detailed_analytics_contains_mobile_audit_field(self):
        """Test that head analytics response contains mobileAuditAnalytics field"""
        token = self.get_auth_token(self.head_email, self.head_password)
        assert token is not None
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/head/detailed-analytics")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "mobileAuditAnalytics" in data, "mobileAuditAnalytics field missing from response"
        print("PASS: Head analytics contains mobileAuditAnalytics field")
    
    def test_head_mobile_audit_has_weekly_stats(self):
        """Test that head mobile audit analytics has weekly stats"""
        token = self.get_auth_token(self.head_email, self.head_password)
        assert token is not None
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/head/detailed-analytics")
        
        data = response.json()
        audit_analytics = data.get("mobileAuditAnalytics", {})
        weekly = audit_analytics.get("weekly", {})
        
        # Check weekly stats structure
        assert "totalAudits" in weekly, "weekly.totalAudits missing"
        assert "verifiedAudits" in weekly, "weekly.verifiedAudits missing"
        assert "needsReviewAudits" in weekly, "weekly.needsReviewAudits missing"
        assert "failedAudits" in weekly, "weekly.failedAudits missing"
        assert "correctPercentage" in weekly, "weekly.correctPercentage missing"
        
        print(f"PASS: Head weekly stats structure correct. Weekly: {weekly}")
    
    def test_head_mobile_audit_has_monthly_stats(self):
        """Test that head mobile audit analytics has monthly stats"""
        token = self.get_auth_token(self.head_email, self.head_password)
        assert token is not None
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/head/detailed-analytics")
        
        data = response.json()
        audit_analytics = data.get("mobileAuditAnalytics", {})
        monthly = audit_analytics.get("monthly", {})
        
        # Check monthly stats structure
        assert "totalAudits" in monthly, "monthly.totalAudits missing"
        assert "verifiedAudits" in monthly, "monthly.verifiedAudits missing"
        assert "needsReviewAudits" in monthly, "monthly.needsReviewAudits missing"
        assert "failedAudits" in monthly, "monthly.failedAudits missing"
        assert "correctPercentage" in monthly, "monthly.correctPercentage missing"
        
        print(f"PASS: Head monthly stats structure correct. Monthly: {monthly}")
    
    def test_percentage_calculation_valid_range(self):
        """Test that correctPercentage is in valid range (0-100)"""
        # Test Admin
        token = self.get_auth_token(self.admin_email, self.admin_password)
        assert token is not None
        
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/admin/detailed-analytics")
        data = response.json()
        
        admin_weekly = data["mobileAuditAnalytics"]["weekly"]["correctPercentage"]
        admin_monthly = data["mobileAuditAnalytics"]["monthly"]["correctPercentage"]
        
        assert 0 <= admin_weekly <= 100, f"Admin weekly percentage out of range: {admin_weekly}"
        assert 0 <= admin_monthly <= 100, f"Admin monthly percentage out of range: {admin_monthly}"
        
        # Test Head
        token = self.get_auth_token(self.head_email, self.head_password)
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        response = self.session.get(f"{BASE_URL}/api/head/detailed-analytics")
        data = response.json()
        
        head_weekly = data["mobileAuditAnalytics"]["weekly"]["correctPercentage"]
        head_monthly = data["mobileAuditAnalytics"]["monthly"]["correctPercentage"]
        
        assert 0 <= head_weekly <= 100, f"Head weekly percentage out of range: {head_weekly}"
        assert 0 <= head_monthly <= 100, f"Head monthly percentage out of range: {head_monthly}"
        
        print(f"PASS: All percentages in valid range (0-100). Admin: W={admin_weekly}%, M={admin_monthly}%. Head: W={head_weekly}%, M={head_monthly}%")
