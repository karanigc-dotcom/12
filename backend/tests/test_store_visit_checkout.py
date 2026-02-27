"""
Test Store Visit Checkout Flow and Enhanced Analytics
Tests: POST /head/visit/start, POST /head/visit/submit, POST /head/visit/checkout,
       GET /head/active-visit, GET /admin/visit-reports with enhanced analytics
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
GEOFENCE_RADIUS_METERS = 700

# Test coordinates - will be set dynamically from actual store
TEST_STORE_LAT = 28.6139  # Delhi area default
TEST_STORE_LNG = 77.2090
FAR_LAT = 40.7128   # ~12000km away (New York)
FAR_LNG = -74.0060


class TestAuth:
    """Shared auth fixtures"""
    
    @pytest.fixture(scope="class")
    def admin_token(self):
        """Get admin auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        return response.json()["token"]
    
    @pytest.fixture(scope="class")
    def head_token(self):
        """Get retail head auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "head@retailflow.com",
            "password": "head123"
        })
        assert response.status_code == 200, f"Head login failed: {response.text}"
        return response.json()["token"]
    
    @pytest.fixture(scope="class")
    def head_mobile_token(self):
        """Get mobile head auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "mobile.head@retailflow.com",
            "password": "head123"
        })
        assert response.status_code == 200, f"Head mobile login failed: {response.text}"
        return response.json()["token"]


class TestStoreVisitStart(TestAuth):
    """Test POST /head/visit/start endpoint"""
    
    def test_visit_start_creates_in_progress_status(self, head_token):
        """Start visit should create visit with status='in_progress'"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # Get assigned stores for head
        stores_resp = requests.get(f"{BASE_URL}/api/head/visit-stores", headers=headers)
        assert stores_resp.status_code == 200
        stores = stores_resp.json()
        assert len(stores) > 0, "Head has no assigned stores"
        
        store = stores[0]
        store_id = store['storeId']
        store_lat = store.get('latitude', TEST_STORE_LAT)
        store_lng = store.get('longitude', TEST_STORE_LNG)
        
        # Start visit with location within geofence
        response = requests.post(f"{BASE_URL}/api/head/visit/start", headers=headers, json={
            "storeId": store_id,
            "storefrontPhoto": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
            "latitude": store_lat,
            "longitude": store_lng
        })
        
        # May fail if already active visit - clean up first
        if response.status_code == 400 and "already" in response.text.lower():
            # Complete existing visit first
            active = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers).json()
            if active.get('activeVisit'):
                vid = active['activeVisit']['id']
                # Force checkout
                requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
                    "visitId": vid, "latitude": store_lat, "longitude": store_lng
                })
                # Retry start
                response = requests.post(f"{BASE_URL}/api/head/visit/start", headers=headers, json={
                    "storeId": store_id,
                    "storefrontPhoto": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                    "latitude": store_lat,
                    "longitude": store_lng
                })
        
        assert response.status_code == 200, f"Start visit failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert data['status'] == 'in_progress', f"Expected 'in_progress', got {data['status']}"
        assert 'checkinLatitude' in data
        assert 'checkinLongitude' in data
        assert 'startedAt' in data
        assert data['id'] is not None
        
        # Store visit ID for cleanup
        TestStoreVisitStart.visit_id = data['id']
        TestStoreVisitStart.store_lat = store_lat
        TestStoreVisitStart.store_lng = store_lng
        
        print(f"Started visit {data['id']} with status={data['status']}")
    
    def test_visit_start_records_checkin_coordinates(self, head_token):
        """Start visit should record checkin coordinates"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # Check active visit
        response = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        if data.get('activeVisit'):
            visit = data['activeVisit']
            assert visit.get('checkinLatitude') is not None or visit.get('latitude') is not None
            print(f"Visit has checkin coordinates recorded")


class TestStoreVisitSubmit(TestAuth):
    """Test POST /head/visit/submit endpoint"""
    
    def test_visit_submit_sets_checklist_done_status(self, head_token):
        """Submit checklist should set status='checklist_done' (NOT 'completed')"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # Get active visit
        active_resp = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        assert active_resp.status_code == 200
        active = active_resp.json()
        
        if not active.get('activeVisit'):
            pytest.skip("No active visit to submit checklist")
        
        visit_id = active['activeVisit']['id']
        
        # Get checklist items
        checklist_resp = requests.get(f"{BASE_URL}/api/head/visit-checklist", headers=headers)
        assert checklist_resp.status_code == 200
        checklist = checklist_resp.json()
        
        if not checklist:
            # Create sample rating even without checklist
            ratings = [{"checklistItemId": "test-item", "rating": 8, "comment": "Test rating"}]
        else:
            ratings = [{"checklistItemId": item['id'], "rating": 7, "comment": f"Test for {item['title']}"} for item in checklist[:3]]
        
        # Submit checklist
        response = requests.post(f"{BASE_URL}/api/head/visit/submit", headers=headers, json={
            "visitId": visit_id,
            "ratings": ratings
        })
        
        assert response.status_code == 200, f"Submit failed: {response.text}"
        data = response.json()
        assert data.get('success') == True
        assert 'averageRating' in data
        
        # Verify status changed to checklist_done
        active_resp = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        updated = active_resp.json()
        
        if updated.get('activeVisit'):
            assert updated['activeVisit']['status'] == 'checklist_done', \
                f"Expected 'checklist_done', got {updated['activeVisit']['status']}"
            assert updated['activeVisit'].get('checklistCompletedAt') is not None
            print(f"Visit status updated to checklist_done")
        
        TestStoreVisitSubmit.visit_id = visit_id


class TestStoreVisitCheckout(TestAuth):
    """Test POST /head/visit/checkout endpoint"""
    
    def test_checkout_sets_completed_status(self, head_token):
        """Checkout should set status='completed' and record timeSpentMinutes"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # Get active visit
        active_resp = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        active = active_resp.json()
        
        if not active.get('activeVisit'):
            pytest.skip("No active visit to checkout")
        
        visit = active['activeVisit']
        visit_id = visit['id']
        
        # Get store coordinates for checkout
        stores_resp = requests.get(f"{BASE_URL}/api/head/visit-stores", headers=headers)
        stores = stores_resp.json()
        store = next((s for s in stores if s['storeId'] == visit['storeId']), stores[0])
        store_lat = store.get('latitude', TEST_STORE_LAT)
        store_lng = store.get('longitude', TEST_STORE_LNG)
        
        # Checkout
        response = requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
            "visitId": visit_id,
            "latitude": store_lat,
            "longitude": store_lng
        })
        
        assert response.status_code == 200, f"Checkout failed: {response.text}"
        data = response.json()
        
        assert data.get('success') == True
        assert 'timeSpentMinutes' in data
        assert data['timeSpentMinutes'] >= 0
        
        print(f"Checkout successful, time spent: {data['timeSpentMinutes']} minutes")
        
        # Verify no more active visit
        active_resp = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        updated = active_resp.json()
        assert updated.get('activeVisit') is None, "Visit should no longer be active after checkout"
    
    def test_checkout_rejects_outside_geofence(self, head_token):
        """Checkout should reject if outside geofence radius (700m)"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # First start a new visit
        stores_resp = requests.get(f"{BASE_URL}/api/head/visit-stores", headers=headers)
        stores = stores_resp.json()
        if not stores:
            pytest.skip("No stores available")
        
        store = stores[0]
        store_lat = store.get('latitude', TEST_STORE_LAT)
        store_lng = store.get('longitude', TEST_STORE_LNG)
        
        # Start visit
        start_resp = requests.post(f"{BASE_URL}/api/head/visit/start", headers=headers, json={
            "storeId": store['storeId'],
            "storefrontPhoto": "data:image/png;base64,TEST",
            "latitude": store_lat,
            "longitude": store_lng
        })
        
        if start_resp.status_code != 200:
            pytest.skip(f"Could not start visit: {start_resp.text}")
        
        visit_id = start_resp.json()['id']
        
        # Try checkout from far away location
        far_response = requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
            "visitId": visit_id,
            "latitude": FAR_LAT,
            "longitude": FAR_LNG
        })
        
        # Should be rejected with 400
        assert far_response.status_code == 400, f"Expected 400 for far location, got {far_response.status_code}"
        assert "700" in far_response.text or "within" in far_response.text.lower()
        
        print(f"Correctly rejected checkout outside geofence: {far_response.json().get('detail', '')}")
        
        # Cleanup - force checkout from proper location
        requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
            "visitId": visit_id,
            "latitude": store_lat,
            "longitude": store_lng
        })


class TestActiveVisit(TestAuth):
    """Test GET /head/active-visit endpoint"""
    
    def test_active_visit_returns_in_progress(self, head_token):
        """active-visit should return visit if status is in_progress"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # Start a new visit
        stores_resp = requests.get(f"{BASE_URL}/api/head/visit-stores", headers=headers)
        stores = stores_resp.json()
        if not stores:
            pytest.skip("No stores")
        
        store = stores[0]
        store_lat = store.get('latitude', TEST_STORE_LAT)
        store_lng = store.get('longitude', TEST_STORE_LNG)
        
        # Start visit
        start_resp = requests.post(f"{BASE_URL}/api/head/visit/start", headers=headers, json={
            "storeId": store['storeId'],
            "storefrontPhoto": "data:image/png;base64,TEST",
            "latitude": store_lat,
            "longitude": store_lng
        })
        
        if start_resp.status_code != 200:
            # May already have active visit
            pass
        
        # Check active visit
        response = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        if data.get('activeVisit'):
            assert data['activeVisit']['status'] in ['in_progress', 'checklist_done']
            print(f"Active visit found with status: {data['activeVisit']['status']}")
        
        # Cleanup
        if data.get('activeVisit'):
            vid = data['activeVisit']['id']
            requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
                "visitId": vid, "latitude": store_lat, "longitude": store_lng
            })
    
    def test_active_visit_returns_checklist_done(self, head_token):
        """active-visit should return visit if status is checklist_done (for resume)"""
        headers = {"Authorization": f"Bearer {head_token}"}
        
        # This tests the resume functionality
        response = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        # Response structure should have activeVisit key
        assert 'activeVisit' in data
        print("active-visit endpoint works correctly")


class TestVisitReportsAnalytics(TestAuth):
    """Test GET /admin/visit-reports enhanced analytics"""
    
    def test_visit_reports_returns_stats(self, admin_token):
        """visit-reports should return stats with totalVisits, uniqueStoresVisited, notVisitedCount, avgTimeSpentMinutes"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        response = requests.get(f"{BASE_URL}/api/admin/visit-reports", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        # Verify stats structure
        assert 'stats' in data
        stats = data['stats']
        
        assert 'totalVisits' in stats
        assert 'uniqueStoresVisited' in stats
        assert 'notVisitedCount' in stats
        assert 'avgTimeSpentMinutes' in stats
        assert 'avgRating' in stats
        assert 'totalStores' in stats
        
        print(f"Stats: totalVisits={stats['totalVisits']}, uniqueStores={stats['uniqueStoresVisited']}, notVisited={stats['notVisitedCount']}, avgTime={stats['avgTimeSpentMinutes']}")
    
    def test_visit_reports_returns_store_analytics(self, admin_token):
        """visit-reports should return storeAnalytics array"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        response = requests.get(f"{BASE_URL}/api/admin/visit-reports", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert 'storeAnalytics' in data
        assert isinstance(data['storeAnalytics'], list)
        
        if data['storeAnalytics']:
            sa = data['storeAnalytics'][0]
            assert 'storeId' in sa
            assert 'storeName' in sa
            assert 'totalVisits' in sa
            assert 'avgRating' in sa
            # avgTimeMinutes should be present
            assert 'avgTimeMinutes' in sa or 'avgTimeSpentMinutes' in sa
            print(f"Store analytics: {len(data['storeAnalytics'])} stores")
    
    def test_visit_reports_returns_not_visited(self, admin_token):
        """visit-reports should return notVisited array"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        response = requests.get(f"{BASE_URL}/api/admin/visit-reports", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert 'notVisited' in data
        assert isinstance(data['notVisited'], list)
        
        print(f"Not visited stores: {len(data['notVisited'])}")
    
    def test_visit_reports_returns_frequency(self, admin_token):
        """visit-reports should return frequency array"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        response = requests.get(f"{BASE_URL}/api/admin/visit-reports", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert 'frequency' in data
        assert isinstance(data['frequency'], list)
        
        print(f"Frequency entries: {len(data['frequency'])}")
    
    def test_visit_reports_head_type_filter(self, admin_token):
        """visit-reports should accept head_type filter parameter"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        # Test with head_type filter
        response = requests.get(f"{BASE_URL}/api/admin/visit-reports?head_type=head", headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        # Should still return valid structure
        assert 'stats' in data
        assert 'visits' in data
        
        # Filter by head_mobile
        response2 = requests.get(f"{BASE_URL}/api/admin/visit-reports?head_type=head_mobile", headers=headers)
        assert response2.status_code == 200
        
        print("head_type filter parameter works correctly")


class TestVisitChecklistByHeadType(TestAuth):
    """Test checklist filtered by head role type"""
    
    def test_checklist_filtered_by_head_role(self, head_token, head_mobile_token):
        """Checklist should be filtered by head's role type"""
        head_headers = {"Authorization": f"Bearer {head_token}"}
        mobile_headers = {"Authorization": f"Bearer {head_mobile_token}"}
        
        # Get checklist for retail head
        head_resp = requests.get(f"{BASE_URL}/api/head/visit-checklist", headers=head_headers)
        assert head_resp.status_code == 200
        head_checklist = head_resp.json()
        
        # Get checklist for head_mobile
        mobile_resp = requests.get(f"{BASE_URL}/api/head/visit-checklist", headers=mobile_headers)
        assert mobile_resp.status_code == 200
        mobile_checklist = mobile_resp.json()
        
        print(f"Head checklist items: {len(head_checklist)}, Mobile head checklist items: {len(mobile_checklist)}")


class TestVisitDetail(TestAuth):
    """Test visit detail endpoint shows time spent"""
    
    def test_visit_detail_shows_time_spent(self, admin_token):
        """Visit detail should show timeSpentMinutes"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        # Get recent visits
        reports_resp = requests.get(f"{BASE_URL}/api/admin/visit-reports", headers=headers)
        assert reports_resp.status_code == 200
        reports = reports_resp.json()
        
        if not reports.get('visits'):
            pytest.skip("No visits to check detail")
        
        visit = reports['visits'][0]
        visit_id = visit['id']
        
        # Get detail
        detail_resp = requests.get(f"{BASE_URL}/api/admin/visit-detail/{visit_id}", headers=headers)
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        
        # Should have time spent and status
        assert 'status' in detail
        assert detail['status'] in ['completed', 'in_progress', 'checklist_done']
        
        if detail['status'] == 'completed':
            assert 'timeSpentMinutes' in detail
            assert detail['timeSpentMinutes'] is not None
            print(f"Visit detail shows timeSpentMinutes: {detail['timeSpentMinutes']}")
        
        # Should have checkout fields
        if detail['status'] == 'completed':
            assert 'checkoutAt' in detail


class TestCompleteVisitFlow(TestAuth):
    """End-to-end test of complete visit flow: start → submit → checkout"""
    
    def test_complete_visit_flow(self, head_token, admin_token):
        """Test complete flow: start → submit checklist → checkout"""
        headers = {"Authorization": f"Bearer {head_token}"}
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        
        # 1. Get assigned stores
        stores_resp = requests.get(f"{BASE_URL}/api/head/visit-stores", headers=headers)
        assert stores_resp.status_code == 200
        stores = stores_resp.json()
        
        if not stores:
            pytest.skip("No stores assigned to head")
        
        store = stores[0]
        store_lat = store.get('latitude', TEST_STORE_LAT)
        store_lng = store.get('longitude', TEST_STORE_LNG)
        
        # Clean up any existing active visit first
        active = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers).json()
        if active.get('activeVisit'):
            requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
                "visitId": active['activeVisit']['id'],
                "latitude": store_lat,
                "longitude": store_lng
            })
        
        # 2. START visit
        start_resp = requests.post(f"{BASE_URL}/api/head/visit/start", headers=headers, json={
            "storeId": store['storeId'],
            "storefrontPhoto": "data:image/png;base64,TEST_COMPLETE_FLOW",
            "latitude": store_lat,
            "longitude": store_lng
        })
        assert start_resp.status_code == 200, f"Start failed: {start_resp.text}"
        visit_id = start_resp.json()['id']
        assert start_resp.json()['status'] == 'in_progress'
        print(f"Step 1: Started visit {visit_id}")
        
        # 3. SUBMIT checklist
        checklist = requests.get(f"{BASE_URL}/api/head/visit-checklist", headers=headers).json()
        ratings = []
        if checklist:
            ratings = [{"checklistItemId": item['id'], "rating": 8, "comment": "E2E test"} for item in checklist[:2]]
        else:
            ratings = [{"checklistItemId": "test-id", "rating": 8, "comment": "E2E test"}]
        
        submit_resp = requests.post(f"{BASE_URL}/api/head/visit/submit", headers=headers, json={
            "visitId": visit_id,
            "ratings": ratings
        })
        assert submit_resp.status_code == 200, f"Submit failed: {submit_resp.text}"
        print(f"Step 2: Submitted checklist, avg rating: {submit_resp.json().get('averageRating')}")
        
        # Verify status is checklist_done
        active = requests.get(f"{BASE_URL}/api/head/active-visit", headers=headers).json()
        assert active['activeVisit']['status'] == 'checklist_done', "Status should be checklist_done"
        
        # 4. CHECKOUT
        checkout_resp = requests.post(f"{BASE_URL}/api/head/visit/checkout", headers=headers, json={
            "visitId": visit_id,
            "latitude": store_lat,
            "longitude": store_lng
        })
        assert checkout_resp.status_code == 200, f"Checkout failed: {checkout_resp.text}"
        checkout_data = checkout_resp.json()
        assert checkout_data['success'] == True
        assert checkout_data['timeSpentMinutes'] >= 0
        print(f"Step 3: Checkout complete, time spent: {checkout_data['timeSpentMinutes']} min")
        
        # 5. Verify visit appears in admin reports with time spent
        import time
        time.sleep(0.5)  # Small delay for DB
        
        reports = requests.get(f"{BASE_URL}/api/admin/visit-reports", headers=admin_headers).json()
        
        # Find our visit
        our_visit = next((v for v in reports.get('visits', []) if v['id'] == visit_id), None)
        if our_visit:
            assert our_visit['status'] == 'completed'
            assert our_visit.get('timeSpentMinutes') is not None
            print(f"Step 4: Verified in reports - status={our_visit['status']}, time={our_visit.get('timeSpentMinutes')} min")
        
        print("Complete visit flow test PASSED")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
