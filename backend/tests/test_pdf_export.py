"""
PDF Export Feature Tests - VALUE PLUS Retail Reporting System
Tests all 12 PDF export endpoints across admin, head, and manager roles.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials from test_credentials.md
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
HEAD_CREDS = {"email": "head@retailflow.com", "password": "head123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Admin authentication failed")


@pytest.fixture(scope="module")
def head_token():
    """Get head authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=HEAD_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Head authentication failed")


@pytest.fixture(scope="module")
def manager_token():
    """Get manager authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS)
    if response.status_code == 200:
        return response.json().get("token")
    pytest.skip("Manager authentication failed")


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


class TestAdminPdfExport:
    """Admin PDF export endpoint tests"""

    def test_admin_task_summary_pdf(self, admin_token):
        """Test GET /api/admin/export-task-summary-pdf returns valid PDF"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-task-summary-pdf",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert len(response.content) > 1000, "PDF content too small, likely empty"
        # Check PDF magic bytes
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_admin_analytics_pdf_monthly(self, admin_token):
        """Test GET /api/admin/export-analytics-pdf?period=monthly returns valid PDF"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-analytics-pdf?period=monthly",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert len(response.content) > 1000, "PDF content too small"
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_admin_analytics_pdf_daily(self, admin_token):
        """Test GET /api/admin/export-analytics-pdf?period=daily returns valid PDF"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-analytics-pdf?period=daily",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_admin_attendance_pdf(self, admin_token):
        """Test GET /api/admin/export-attendance-pdf returns valid PDF"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-attendance-pdf",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_admin_audit_pdf(self, admin_token):
        """Test GET /api/admin/export-audit-pdf returns valid PDF"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-audit-pdf",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"


class TestHeadPdfExport:
    """Head PDF export endpoint tests"""

    def test_head_task_summary_pdf(self, head_token):
        """Test GET /api/head/export-task-summary-pdf returns valid PDF for head user"""
        response = requests.get(
            f"{BASE_URL}/api/head/export-task-summary-pdf",
            headers=auth_headers(head_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_head_analytics_pdf_monthly(self, head_token):
        """Test GET /api/head/export-analytics-pdf?period=monthly returns valid PDF for head user"""
        response = requests.get(
            f"{BASE_URL}/api/head/export-analytics-pdf?period=monthly",
            headers=auth_headers(head_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_head_attendance_pdf(self, head_token):
        """Test GET /api/head/export-attendance-pdf returns valid PDF for head user"""
        response = requests.get(
            f"{BASE_URL}/api/head/export-attendance-pdf",
            headers=auth_headers(head_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_head_audit_pdf(self, head_token):
        """Test GET /api/head/export-audit-pdf returns valid PDF for head user"""
        response = requests.get(
            f"{BASE_URL}/api/head/export-audit-pdf",
            headers=auth_headers(head_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"


class TestManagerPdfExport:
    """Manager PDF export endpoint tests"""

    def test_manager_task_summary_pdf(self, manager_token):
        """Test GET /api/manager/export-task-summary-pdf returns valid PDF for manager user"""
        response = requests.get(
            f"{BASE_URL}/api/manager/export-task-summary-pdf",
            headers=auth_headers(manager_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"

    def test_manager_attendance_pdf(self, manager_token):
        """Test GET /api/manager/export-attendance-pdf returns valid PDF for manager user"""
        response = requests.get(
            f"{BASE_URL}/api/manager/export-attendance-pdf",
            headers=auth_headers(manager_token)
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get('Content-Type') == 'application/pdf'
        assert response.content[:4] == b'%PDF', "Response is not a valid PDF"


class TestRoleIsolation:
    """Role-based access control tests for PDF endpoints"""

    def test_manager_cannot_access_admin_analytics_pdf(self, manager_token):
        """Test manager cannot access /api/admin/export-analytics-pdf (403)"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-analytics-pdf",
            headers=auth_headers(manager_token)
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}"

    def test_head_cannot_access_admin_analytics_pdf(self, head_token):
        """Test head cannot access /api/admin/export-analytics-pdf (403)"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-analytics-pdf",
            headers=auth_headers(head_token)
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}"

    def test_manager_cannot_access_admin_audit_pdf(self, manager_token):
        """Test manager cannot access /api/admin/export-audit-pdf (403)"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-audit-pdf",
            headers=auth_headers(manager_token)
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}"

    def test_manager_cannot_access_head_analytics_pdf(self, manager_token):
        """Test manager cannot access /api/head/export-analytics-pdf (403)"""
        response = requests.get(
            f"{BASE_URL}/api/head/export-analytics-pdf",
            headers=auth_headers(manager_token)
        )
        assert response.status_code == 403, f"Expected 403, got {response.status_code}"

    def test_unauthenticated_cannot_access_pdf(self):
        """Test unauthenticated user cannot access PDF endpoints (401 or 403)"""
        response = requests.get(f"{BASE_URL}/api/admin/export-task-summary-pdf")
        assert response.status_code in [401, 403], f"Expected 401 or 403, got {response.status_code}"


class TestPdfContentValidation:
    """Validate PDF content structure"""

    def test_admin_task_summary_pdf_has_content(self, admin_token):
        """Verify task summary PDF has meaningful content"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-task-summary-pdf",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200
        # PDF should have reasonable size (at least 1KB - may be small if no data for today)
        assert len(response.content) > 1000, f"PDF too small: {len(response.content)} bytes"
        # Check Content-Disposition header for filename
        content_disp = response.headers.get('Content-Disposition', '')
        assert 'ValuePlus_TaskSummary' in content_disp, f"Missing expected filename in header: {content_disp}"

    def test_admin_analytics_pdf_has_content(self, admin_token):
        """Verify analytics PDF has meaningful content"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-analytics-pdf?period=monthly",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200
        # PDF should have reasonable size (at least 1KB - may be small if no data)
        assert len(response.content) > 1000, f"PDF too small: {len(response.content)} bytes"
        content_disp = response.headers.get('Content-Disposition', '')
        assert 'ValuePlus_Analytics' in content_disp, f"Missing expected filename in header: {content_disp}"

    def test_admin_attendance_pdf_has_content(self, admin_token):
        """Verify attendance PDF has meaningful content"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-attendance-pdf",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200
        content_disp = response.headers.get('Content-Disposition', '')
        assert 'ValuePlus_Attendance' in content_disp, f"Missing expected filename in header: {content_disp}"

    def test_admin_audit_pdf_has_content(self, admin_token):
        """Verify audit PDF has meaningful content"""
        response = requests.get(
            f"{BASE_URL}/api/admin/export-audit-pdf",
            headers=auth_headers(admin_token)
        )
        assert response.status_code == 200
        content_disp = response.headers.get('Content-Disposition', '')
        assert 'ValuePlus_AuditReport' in content_disp, f"Missing expected filename in header: {content_disp}"
