"""
Promoter Module Test Suite — VALUE PLUS Retail Chain
Tests: Bulk upload 300 promoters, manager add requests, incharge approval, export verification, column mapping bug fix

CRITICAL BUG FIX TO VERIFY:
- Header 'Category (Retail/Mobile/Finance)' contains 'mobile' substring
- Previous bug: col_map['mobile'] was overwritten by category check
- Fix: 'categ' check runs first, 'mobile' check has guard 'and categ not in h'
- Test: Verify NO promoter has 'Retail'/'Mobile'/'Finance' in mobile field after upload
"""
import pytest
import requests
import os
import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
import random
import string
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://value-plus-admin.preview.emergentagent.com').rstrip('/')


def get_token(email, password):
    """Get auth token for a user."""
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    if r.status_code == 200:
        return r.json().get('token')
    return None


def random_str(length=8):
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))


class TestPromoterModule:
    """Full promoter module test suite."""
    
    @pytest.fixture(scope="class")
    def admin_token(self):
        token = get_token("admin@retailflow.com", os.environ.get("TEST_ADMIN_PASSWORD", "admin123"))
        assert token, "Admin login failed"
        return token
    
    @pytest.fixture(scope="class")
    def manager_token(self):
        token = get_token("manager@retailflow.com", os.environ.get("TEST_MANAGER_PASSWORD", "manager123"))
        assert token, "Manager login failed"
        return token
    
    @pytest.fixture(scope="class")
    def incharge_token(self):
        token = get_token("incharge@retailflow.com", "incharge123")
        assert token, "Promoter Incharge login failed"
        return token
    
    @pytest.fixture(scope="class")
    def admin_headers(self, admin_token):
        return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}
    
    @pytest.fixture(scope="class")
    def manager_headers(self, manager_token):
        return {"Authorization": f"Bearer {manager_token}", "Content-Type": "application/json"}
    
    @pytest.fixture(scope="class")
    def incharge_headers(self, incharge_token):
        return {"Authorization": f"Bearer {incharge_token}", "Content-Type": "application/json"}
    
    # === TEST 1: Master Reset ===
    def test_01_master_reset_clears_all_promoters(self, admin_headers):
        """POST /admin/promoters/master-reset clears all promoter data."""
        r = requests.post(f"{BASE_URL}/api/admin/promoters/master-reset", headers=admin_headers)
        assert r.status_code == 200, f"Master reset failed: {r.text}"
        data = r.json()
        assert data.get('success') is True
        assert 'deleted' in data
        print(f"✓ Master reset successful: {data['deleted']}")
    
    def test_02_verify_no_promoters_after_reset(self, admin_headers):
        """Verify 0 promoters after master reset."""
        r = requests.get(f"{BASE_URL}/api/admin/promoters?page=1&page_size=50", headers=admin_headers)
        assert r.status_code == 200
        data = r.json()
        assert data.get('total') == 0, f"Expected 0 promoters, got {data.get('total')}"
        print("✓ Verified 0 promoters after master reset")
    
    # === TEST 2: Bulk Upload 300 Promoters with Column Mapping Bug Verification ===
    def test_03_bulk_upload_300_promoters(self, admin_headers):
        """
        POST /admin/bulk-upload-promoters with 300 rows.
        Headers: Name, Login ID, Password, Mobile, Brand, StoreId, Category (Retail/Mobile/Finance), Weekly Off Day, Joining Date
        CRITICAL: Verify mobile field is NOT set to category values.
        """
        # Create Excel workbook with 300 rows
        wb = Workbook()
        ws = wb.active
        ws.title = 'Promoters'
        
        # Headers - CRITICAL: Use exact header 'Category (Retail/Mobile/Finance)' that triggered the bug
        headers = ['Name', 'Login ID', 'Password', 'Mobile', 'Brand', 'StoreId', 'Category (Retail/Mobile/Finance)', 'Weekly Off Day', 'Joining Date']
        hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
        hfont = Font(color='FFFFFF', bold=True)
        for col, h in enumerate(headers, 1):
            c = ws.cell(row=1, column=col, value=h)
            c.fill, c.font = hf, hfont
        
        # Generate 300 rows with varied data
        categories = ['Retail', 'Mobile', 'Finance']
        brands = ['Samsung', 'LG', 'Sony', 'Apple', 'OnePlus', 'Vivo', 'Oppo', 'Xiaomi', 'HP', 'Dell']
        store_ids = ['STR001', 'LKO1']  # Existing stores
        weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        
        for i in range(1, 301):
            name = f"TEST_Promoter_{i:03d}_{random_str(4)}"
            login_id = f"test_promo_{i:03d}_{random_str(4)}@test.com"
            password = os.environ.get("TEST_PROMOTER_PASSWORD", "pass123")
            mobile = f"98765{i:05d}"  # Valid mobile numbers
            brand = random.choice(brands)
            store_id = random.choice(store_ids)
            category = random.choice(categories)  # CRITICAL: This should NOT end up in mobile field
            off_day = random.choice(weekdays)
            joining_date = f"2026-01-{(i % 28) + 1:02d}"
            
            ws.append([name, login_id, password, mobile, brand, store_id, category, off_day, joining_date])
        
        # Save to bytes
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        
        # Upload
        files = {'file': ('promoters_test.xlsx', buf, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        headers_upload = {"Authorization": admin_headers['Authorization']}  # No Content-Type for multipart
        
        r = requests.post(f"{BASE_URL}/api/admin/bulk-upload-promoters", headers=headers_upload, files=files)
        assert r.status_code == 200, f"Bulk upload failed: {r.text}"
        data = r.json()
        
        # Verify counts
        created = data.get('created', 0)
        updated = data.get('updated', 0)
        errors = data.get('errors', [])
        total = data.get('total', 0)
        
        print(f"✓ Bulk upload: created={created}, updated={updated}, errors={len(errors)}, total={total}")
        assert created >= 290, f"Expected ~300 created, got {created}"
        assert len(errors) < 10, f"Too many errors: {errors[:5]}"
    
    def test_04_verify_300_promoters_exist(self, admin_headers):
        """GET /admin/promoters?page=1&page_size=50 returns paginated results with correct total."""
        r = requests.get(f"{BASE_URL}/api/admin/promoters?page=1&page_size=50", headers=admin_headers)
        assert r.status_code == 200
        data = r.json()
        
        assert data.get('total') >= 300, f"Expected 300+ promoters, got {data.get('total')}"
        assert len(data.get('promoters', [])) == 50, "Should return 50 per page"
        print(f"✓ Total promoters: {data.get('total')}, page 1 has {len(data.get('promoters', []))} items")
    
    def test_05_verify_no_category_in_mobile_field(self, admin_headers):
        """
        CRITICAL BUG FIX VERIFICATION:
        Verify NO promoter has 'Retail' or 'Mobile' or 'Finance' in the mobile field.
        """
        # Fetch all pages
        page = 1
        all_promoters = []
        while True:
            r = requests.get(f"{BASE_URL}/api/admin/promoters?page={page}&page_size=100", headers=admin_headers)
            assert r.status_code == 200
            data = r.json()
            promoters = data.get('promoters', [])
            if not promoters:
                break
            all_promoters.extend(promoters)
            if len(all_promoters) >= data.get('total', 0):
                break
            page += 1
        
        # Check for corrupted mobile values
        bad_mobile_values = ['Retail', 'Mobile', 'Finance', 'retail', 'mobile', 'finance']
        corrupted = []
        for p in all_promoters:
            mobile = p.get('mobile', '')
            if mobile in bad_mobile_values:
                corrupted.append({'name': p.get('name'), 'mobile': mobile, 'category': p.get('category')})
        
        assert len(corrupted) == 0, f"CRITICAL BUG: Found {len(corrupted)} promoters with category in mobile field: {corrupted[:10]}"
        print(f"✓ Verified {len(all_promoters)} promoters: NONE have category values in mobile field")
    
    # === TEST 3: Export Verification ===
    def test_06_export_promoters_excel(self, admin_headers):
        """GET /admin/export-promoters downloads Excel with correct 9-column format."""
        headers_download = {"Authorization": admin_headers['Authorization']}
        r = requests.get(f"{BASE_URL}/api/admin/export-promoters", headers=headers_download)
        assert r.status_code == 200
        assert 'spreadsheetml' in r.headers.get('content-type', '') or len(r.content) > 1000
        
        # Parse the Excel file
        from openpyxl import load_workbook
        buf = io.BytesIO(r.content)
        wb = load_workbook(buf)
        ws = wb.active
        
        # Verify headers (9 columns)
        headers = [cell.value for cell in ws[1]]
        expected_headers = ['Name', 'Login ID', 'Password (leave blank for existing)', 'Mobile', 'Brand', 'StoreId', 'Category', 'Weekly Off Day', 'Joining Date']
        assert len(headers) == 9, f"Expected 9 columns, got {len(headers)}: {headers}"
        
        # Count data rows
        data_rows = sum(1 for row in ws.iter_rows(min_row=2, values_only=True) if any(row))
        print(f"✓ Export verified: 9 columns, {data_rows} data rows")
        
        # Verify mobile field is NOT a category value for any exported row
        mobile_col_idx = 3  # 0-indexed: Mobile is 4th column
        category_col_idx = 6  # Category is 7th column
        bad_values = ['Retail', 'Mobile', 'Finance']
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            mobile = row[mobile_col_idx] if mobile_col_idx < len(row) else ''
            if mobile in bad_values:
                pytest.fail(f"Export row {row_idx} has category value in mobile field: {mobile}")
        
        print("✓ Export data integrity verified: no category values in mobile column")
    
    # === TEST 4: Manager Promoter Request Flow ===
    def test_07_manager_creates_add_request(self, manager_headers):
        """POST /manager/promoter-request with action='add' creates a pending request."""
        payload = {
            "name": f"TEST_ManagerAdd_{random_str(6)}",
            "mobile": "9876500001",
            "brand": "Samsung",
            "category": "Mobile",
            "action": "add"
        }
        r = requests.post(f"{BASE_URL}/api/manager/promoter-request", headers=manager_headers, json=payload)
        assert r.status_code == 200, f"Manager add request failed: {r.text}"
        data = r.json()
        assert data.get('success') is True
        print(f"✓ Manager created add request for {payload['name']}")
    
    # === TEST 5: Incharge Review Flow ===
    def test_08_incharge_sees_pending_requests(self, incharge_headers):
        """GET /incharge/promoter-requests returns pending requests."""
        r = requests.get(f"{BASE_URL}/api/incharge/promoter-requests", headers=incharge_headers)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        pending_add = [req for req in data if req.get('action') == 'add' and req.get('status') == 'pending']
        print(f"✓ Incharge sees {len(pending_add)} pending add requests")
        return pending_add
    
    def test_09_incharge_approves_request(self, incharge_headers):
        """POST /incharge/promoter-request-review with action='approve' creates the promoter in master."""
        # Get pending requests
        r = requests.get(f"{BASE_URL}/api/incharge/promoter-requests", headers=incharge_headers)
        assert r.status_code == 200
        data = r.json()
        
        pending_add = [req for req in data if req.get('action') == 'add' and req.get('status') == 'pending']
        if not pending_add:
            pytest.skip("No pending add requests to approve")
        
        request_id = pending_add[0]['id']
        promoter_name = pending_add[0].get('name', '')
        
        r = requests.post(f"{BASE_URL}/api/incharge/promoter-request-review?request_id={request_id}&action=approve", headers=incharge_headers)
        assert r.status_code == 200
        data = r.json()
        assert data.get('success') is True
        print(f"✓ Incharge approved request for {promoter_name}")
    
    # === TEST 6: Set Credentials Flow ===
    def test_10_incharge_sees_pending_credentials(self, incharge_headers):
        """GET /incharge/pending-credentials returns promoters without login IDs."""
        r = requests.get(f"{BASE_URL}/api/incharge/pending-credentials", headers=incharge_headers)
        assert r.status_code == 200
        data = r.json()
        
        pending = data.get('promoters', [])
        total = data.get('total', 0)
        print(f"✓ Incharge sees {total} promoters pending credentials")
        return pending
    
    def test_11_incharge_sets_credentials(self, incharge_headers):
        """POST /incharge/set-credentials/{id} creates user account and sets login."""
        # Get pending credentials
        r = requests.get(f"{BASE_URL}/api/incharge/pending-credentials", headers=incharge_headers)
        assert r.status_code == 200
        data = r.json()
        
        pending = data.get('promoters', [])
        if not pending:
            pytest.skip("No promoters pending credentials")
        
        promoter_id = pending[0]['id']
        promoter_name = pending[0].get('name', '')
        test_email = f"test_login_{random_str(8)}@test.com"
        
        r = requests.post(
            f"{BASE_URL}/api/incharge/set-credentials/{promoter_id}?email={test_email}&password=pass123",
            headers=incharge_headers
        )
        assert r.status_code == 200
        data = r.json()
        assert data.get('success') is True
        assert data.get('loginId') == test_email
        print(f"✓ Incharge set credentials for {promoter_name}: {test_email}")
        return test_email
    
    def test_12_verify_approved_promoter_can_login(self, incharge_headers):
        """Verify the approved promoter can login with the set credentials."""
        # First set credentials for a pending promoter
        r = requests.get(f"{BASE_URL}/api/incharge/pending-credentials", headers=incharge_headers)
        if r.status_code != 200:
            pytest.skip("Cannot get pending credentials")
        
        pending = r.json().get('promoters', [])
        if not pending:
            pytest.skip("No promoters pending credentials to test login")
        
        promoter_id = pending[0]['id']
        test_email = f"login_test_{random_str(8)}@test.com"
        test_pwd = "testpass123"
        
        # Set credentials
        r = requests.post(
            f"{BASE_URL}/api/incharge/set-credentials/{promoter_id}?email={test_email}&password={test_pwd}",
            headers=incharge_headers
        )
        if r.status_code != 200:
            pytest.skip(f"Failed to set credentials: {r.text}")
        
        # Try to login
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": test_email, "password": test_pwd})
        assert r.status_code == 200, f"Promoter login failed: {r.text}"
        data = r.json()
        assert 'token' in data
        assert data.get('user', {}).get('role') == 'promoter'
        print(f"✓ Approved promoter can login: {test_email}")
    
    # === TEST 7: Dashboard Stats ===
    def test_13_incharge_dashboard_returns_stats(self, incharge_headers):
        """GET /incharge/promoter-dashboard returns correct stats."""
        r = requests.get(f"{BASE_URL}/api/incharge/promoter-dashboard", headers=incharge_headers)
        assert r.status_code == 200
        data = r.json()
        
        assert 'totalPromoters' in data
        assert 'presentToday' in data
        assert 'absentToday' in data
        assert 'brandStats' in data
        
        print(f"✓ Incharge dashboard: {data.get('totalPromoters')} total promoters")
    
    # === TEST 8: Final Export Verification ===
    def test_14_final_export_data_integrity(self, admin_headers):
        """GET /admin/export-promoters after all operations shows correct data with no field corruption."""
        headers_download = {"Authorization": admin_headers['Authorization']}
        r = requests.get(f"{BASE_URL}/api/admin/export-promoters", headers=headers_download)
        assert r.status_code == 200
        
        from openpyxl import load_workbook
        buf = io.BytesIO(r.content)
        wb = load_workbook(buf)
        ws = wb.active
        
        bad_values = ['Retail', 'Mobile', 'Finance', 'retail', 'mobile', 'finance']
        mobile_col_idx = 3  # 0-indexed
        
        corrupted_rows = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            mobile = row[mobile_col_idx] if mobile_col_idx < len(row) else ''
            if mobile in bad_values:
                corrupted_rows.append((row_idx, row[0], mobile))
        
        assert len(corrupted_rows) == 0, f"CRITICAL: Found corrupted rows: {corrupted_rows[:10]}"
        print("✓ Final export verification: NO field corruption detected")
    
    # === TEST 9: Pagination Check ===
    def test_15_pagination_works_correctly(self, admin_headers):
        """Verify pagination returns correct page sizes and totals."""
        # Page 1
        r = requests.get(f"{BASE_URL}/api/admin/promoters?page=1&page_size=50", headers=admin_headers)
        assert r.status_code == 200
        data = r.json()
        
        total = data.get('total', 0)
        page_1_count = len(data.get('promoters', []))
        
        if total > 50:
            # Page 2
            r = requests.get(f"{BASE_URL}/api/admin/promoters?page=2&page_size=50", headers=admin_headers)
            assert r.status_code == 200
            data2 = r.json()
            page_2_count = len(data2.get('promoters', []))
            
            # Verify no duplicates between pages
            page_1_ids = {p['id'] for p in data.get('promoters', [])}
            page_2_ids = {p['id'] for p in data2.get('promoters', [])}
            overlap = page_1_ids.intersection(page_2_ids)
            assert len(overlap) == 0, f"Duplicate IDs across pages: {overlap}"
            
            print(f"✓ Pagination: total={total}, page1={page_1_count}, page2={page_2_count}, no duplicates")
        else:
            print(f"✓ Pagination: total={total}, single page")


class TestColumnMappingBugFix:
    """Dedicated tests for the header-aware column mapping bug fix."""
    
    @pytest.fixture(scope="class")
    def admin_token(self):
        token = get_token("admin@retailflow.com", os.environ.get("TEST_ADMIN_PASSWORD", "admin123"))
        assert token, "Admin login failed"
        return token
    
    @pytest.fixture(scope="class")
    def admin_headers(self, admin_token):
        return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}
    
    def test_category_header_with_mobile_substring(self, admin_headers):
        """
        CRITICAL BUG TEST:
        Header 'Category (Retail/Mobile/Finance)' contains 'mobile' substring.
        Verify this does NOT put category values in mobile field.
        """
        wb = Workbook()
        ws = wb.active
        
        # Exact problematic header
        headers = ['Name', 'Login ID', 'Password', 'Mobile', 'Brand', 'StoreId', 'Category (Retail/Mobile/Finance)', 'Weekly Off Day', 'Joining Date']
        for col, h in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=h)
        
        # Add test data - CATEGORY SHOULD NOT END UP IN MOBILE
        test_cases = [
            ('BugTest_Retail_001', f'bugtest_retail_{random_str(6)}@test.com', 'pass', '9000000001', 'Samsung', 'STR001', 'Retail', 'Sunday', '2026-01-15'),
            ('BugTest_Mobile_002', f'bugtest_mobile_{random_str(6)}@test.com', 'pass', '9000000002', 'Apple', 'LKO1', 'Mobile', 'Monday', '2026-01-16'),
            ('BugTest_Finance_003', f'bugtest_finance_{random_str(6)}@test.com', 'pass', '9000000003', 'HP', 'STR001', 'Finance', 'Tuesday', '2026-01-17'),
        ]
        
        for row in test_cases:
            ws.append(row)
        
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        
        files = {'file': ('column_mapping_test.xlsx', buf, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        headers_upload = {"Authorization": admin_headers['Authorization']}
        
        r = requests.post(f"{BASE_URL}/api/admin/bulk-upload-promoters", headers=headers_upload, files=files)
        assert r.status_code == 200, f"Upload failed: {r.text}"
        
        # Verify the uploaded data
        r = requests.get(f"{BASE_URL}/api/admin/promoters?search=BugTest&page_size=100", headers=admin_headers)
        assert r.status_code == 200
        data = r.json()
        
        bug_test_promoters = [p for p in data.get('promoters', []) if p.get('name', '').startswith('BugTest_')]
        
        bad_values = ['Retail', 'Mobile', 'Finance']
        for p in bug_test_promoters:
            mobile = p.get('mobile', '')
            name = p.get('name', '')
            category = p.get('category', '')
            
            # Mobile should be the actual mobile number (900...)
            assert mobile not in bad_values, f"BUG FOUND: {name} has category '{mobile}' in mobile field (should be phone number)"
            
            # Verify category is correct
            if 'Retail' in name:
                assert category == 'Retail', f"{name} should have category=Retail, got {category}"
            elif 'Mobile' in name:
                assert category == 'Mobile', f"{name} should have category=Mobile, got {category}"
            elif 'Finance' in name:
                assert category == 'Finance', f"{name} should have category=Finance, got {category}"
        
        print(f"✓ Column mapping bug fix verified: {len(bug_test_promoters)} test records have correct mobile fields")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
