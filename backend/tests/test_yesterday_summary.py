"""
Test suite for Admin Yesterday Summary API endpoint
Tests the GET /api/admin/yesterday-summary endpoint for the Admin Overview page
that shows task completion status by store with green tick logic
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestYesterdaySummaryAPI:
    """Tests for GET /api/admin/yesterday-summary endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures - login as admin"""
        self.session = requests.Session()
        self.session.headers.update({'Content-Type': 'application/json'})
        
        # Login as admin
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        
        if login_response.status_code != 200:
            pytest.skip("Admin login failed - skipping tests")
        
        token = login_response.json().get('token')
        self.session.headers.update({'Authorization': f'Bearer {token}'})
    
    def test_endpoint_returns_200(self):
        """Test that endpoint returns 200 status code"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Endpoint returns 200 status code")
    
    def test_response_contains_required_fields(self):
        """Test that response contains date, tasks, stores, and stats fields"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        # Verify main structure
        assert 'date' in data, "Response missing 'date' field"
        assert 'tasks' in data, "Response missing 'tasks' field"
        assert 'stores' in data, "Response missing 'stores' field"
        assert 'stats' in data, "Response missing 'stats' field"
        
        print(f"PASS: Response contains all required fields - date: {data['date']}")
    
    def test_date_is_yesterday(self):
        """Test that date field is yesterday's date"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        # Calculate expected yesterday date
        yesterday = (datetime.utcnow() - timedelta(days=1)).strftime('%Y-%m-%d')
        
        assert data['date'] == yesterday, f"Expected date {yesterday}, got {data['date']}"
        print(f"PASS: Date is correctly set to yesterday ({yesterday})")
    
    def test_tasks_array_structure(self):
        """Test that tasks array contains correct structure with id, title, hasDeadline"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        tasks = data.get('tasks', [])
        print(f"Found {len(tasks)} tasks in response")
        
        if tasks:
            for task in tasks:
                assert 'id' in task, "Task missing 'id' field"
                assert 'title' in task, "Task missing 'title' field"
                assert 'hasDeadline' in task, "Task missing 'hasDeadline' field"
                print(f"  - Task: {task['title']} (hasDeadline: {task['hasDeadline']})")
        
        print("PASS: Tasks array has correct structure")
    
    def test_stores_array_structure(self):
        """Test that stores array contains correct structure for each store"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stores = data.get('stores', [])
        print(f"Found {len(stores)} stores in response")
        
        if stores:
            for store in stores:
                assert 'storeId' in store, "Store missing 'storeId' field"
                assert 'storeName' in store, "Store missing 'storeName' field"
                assert 'retailHeadName' in store, "Store missing 'retailHeadName' field"
                assert 'tasks' in store, "Store missing 'tasks' field"
                assert 'mobileAudit' in store, "Store missing 'mobileAudit' field"
                print(f"  - Store: {store['storeName']} ({store['storeId']})")
        
        print("PASS: Stores array has correct structure")
    
    def test_store_task_status_fields(self):
        """Test that each task status in store has required fields including isGreen"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stores = data.get('stores', [])
        
        if stores:
            store = stores[0]
            tasks = store.get('tasks', [])
            
            if tasks:
                for task in tasks:
                    assert 'taskId' in task, "Task status missing 'taskId'"
                    assert 'taskTitle' in task, "Task status missing 'taskTitle'"
                    assert 'hasDeadline' in task, "Task status missing 'hasDeadline'"
                    assert 'submitted' in task, "Task status missing 'submitted'"
                    assert 'approved' in task, "Task status missing 'approved'"
                    assert 'onTime' in task, "Task status missing 'onTime'"
                    assert 'isGreen' in task, "Task status missing 'isGreen'"
                    
                    print(f"  Task '{task['taskTitle']}': submitted={task['submitted']}, approved={task['approved']}, onTime={task['onTime']}, isGreen={task['isGreen']}")
        
        print("PASS: Task status contains all required fields including isGreen")
    
    def test_mobile_audit_status_fields(self):
        """Test that mobileAudit status contains required fields including isGreen"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stores = data.get('stores', [])
        
        if stores:
            for store in stores:
                audit = store.get('mobileAudit', {})
                
                assert 'hasAudit' in audit, "Mobile audit missing 'hasAudit'"
                assert 'totalRequired' in audit, "Mobile audit missing 'totalRequired'"
                assert 'verified' in audit, "Mobile audit missing 'verified'"
                assert 'isGreen' in audit, "Mobile audit missing 'isGreen'"
                
                print(f"  Store '{store['storeName']}' audit: hasAudit={audit['hasAudit']}, verified={audit['verified']}/3, isGreen={audit['isGreen']}")
        
        print("PASS: Mobile audit status contains all required fields including isGreen")
    
    def test_stats_object_structure(self):
        """Test that stats object contains completion metrics"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stats = data.get('stats', {})
        
        assert 'totalStores' in stats, "Stats missing 'totalStores'"
        assert 'totalTasks' in stats, "Stats missing 'totalTasks'"
        assert 'completedTasks' in stats, "Stats missing 'completedTasks'"
        assert 'totalPossible' in stats, "Stats missing 'totalPossible'"
        assert 'completionRate' in stats, "Stats missing 'completionRate'"
        assert 'mobileAuditCompleted' in stats, "Stats missing 'mobileAuditCompleted'"
        assert 'mobileAuditRate' in stats, "Stats missing 'mobileAuditRate'"
        
        print(f"PASS: Stats structure correct - {stats['completedTasks']}/{stats['totalPossible']} tasks ({stats['completionRate']}% completion)")
    
    def test_green_tick_logic_time_bound_task(self):
        """Verify green tick logic: time-bound tasks require both onTime AND approved"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stores = data.get('stores', [])
        
        # Check that isGreen logic is correct for time-bound tasks
        for store in stores:
            for task in store.get('tasks', []):
                if task.get('hasDeadline'):
                    # For time-bound tasks: isGreen should only be True if BOTH onTime AND approved
                    if task.get('isGreen'):
                        assert task.get('approved') == True, f"Time-bound task isGreen=True but approved={task.get('approved')}"
                        assert task.get('onTime') == True, f"Time-bound task isGreen=True but onTime={task.get('onTime')}"
                        print(f"  Time-bound task '{task['taskTitle']}': isGreen=True (approved={task['approved']}, onTime={task['onTime']}) - CORRECT")
                    else:
                        # If isGreen is False for time-bound, either not approved OR not on time
                        if task.get('submitted'):
                            reason = []
                            if not task.get('approved'):
                                reason.append("not approved")
                            if not task.get('onTime'):
                                reason.append("not on time")
                            print(f"  Time-bound task '{task['taskTitle']}': isGreen=False ({', '.join(reason) if reason else 'logic correct'})")
        
        print("PASS: Green tick logic verified for time-bound tasks")
    
    def test_green_tick_logic_non_time_bound_task(self):
        """Verify green tick logic: non-time-bound tasks only require approved status"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stores = data.get('stores', [])
        
        # Check that isGreen logic is correct for non-time-bound tasks
        for store in stores:
            for task in store.get('tasks', []):
                if not task.get('hasDeadline'):
                    # For non-time-bound tasks: isGreen should match approved status
                    if task.get('isGreen'):
                        assert task.get('approved') == True, f"Non-time-bound task isGreen=True but approved={task.get('approved')}"
                        print(f"  Non-time-bound task '{task['taskTitle']}': isGreen=True (approved=True) - CORRECT")
                    else:
                        if task.get('submitted'):
                            print(f"  Non-time-bound task '{task['taskTitle']}': isGreen=False (approved={task.get('approved')})")
        
        print("PASS: Green tick logic verified for non-time-bound tasks")
    
    def test_mobile_audit_green_logic(self):
        """Verify mobile audit green logic: isGreen only when verified >= 3"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        stores = data.get('stores', [])
        
        for store in stores:
            audit = store.get('mobileAudit', {})
            verified_count = audit.get('verified', 0)
            is_green = audit.get('isGreen', False)
            
            # isGreen should be True only if verified >= 3
            if is_green:
                assert verified_count >= 3, f"Mobile audit isGreen=True but verified={verified_count} (expected >= 3)"
                print(f"  Store '{store['storeName']}': isGreen=True (verified={verified_count}/3) - CORRECT")
            else:
                if audit.get('hasAudit'):
                    assert verified_count < 3, f"Mobile audit isGreen=False but verified={verified_count} (expected < 3)"
                    print(f"  Store '{store['storeName']}': isGreen=False (verified={verified_count}/3) - CORRECT")
        
        print("PASS: Mobile audit green logic verified (isGreen when verified >= 3)")
    
    def test_unauthorized_access(self):
        """Test that unauthorized users cannot access the endpoint"""
        # Create a new session without auth
        unauth_session = requests.Session()
        unauth_session.headers.update({'Content-Type': 'application/json'})
        
        response = unauth_session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        assert response.status_code in [401, 403], f"Expected 401/403 for unauthorized access, got {response.status_code}"
        print("PASS: Unauthorized access properly blocked")


class TestYesterdaySummaryWithData:
    """Tests with actual data scenarios - these document current state"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        self.session = requests.Session()
        self.session.headers.update({'Content-Type': 'application/json'})
        
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@retailflow.com",
            "password": "admin123"
        })
        
        if login_response.status_code != 200:
            pytest.skip("Admin login failed")
        
        token = login_response.json().get('token')
        self.session.headers.update({'Authorization': f'Bearer {token}'})
    
    def test_response_summary(self):
        """Document current response state"""
        response = self.session.get(f"{BASE_URL}/api/admin/yesterday-summary")
        data = response.json()
        
        print("\n=== Yesterday Summary Response Analysis ===")
        print(f"Date: {data.get('date')}")
        print(f"Tasks count: {len(data.get('tasks', []))}")
        print(f"Stores count: {len(data.get('stores', []))}")
        
        stats = data.get('stats', {})
        print(f"\nStats:")
        print(f"  - Total Stores: {stats.get('totalStores')}")
        print(f"  - Total Tasks: {stats.get('totalTasks')}")
        print(f"  - Completed Tasks (Green): {stats.get('completedTasks')}")
        print(f"  - Total Possible: {stats.get('totalPossible')}")
        print(f"  - Completion Rate: {stats.get('completionRate')}%")
        print(f"  - Mobile Audit Completed: {stats.get('mobileAuditCompleted')}")
        print(f"  - Mobile Audit Rate: {stats.get('mobileAuditRate')}%")
        
        print("\nTasks with hasDeadline flag:")
        for task in data.get('tasks', []):
            deadline_indicator = "[TIME-BOUND]" if task.get('hasDeadline') else "[NO DEADLINE]"
            print(f"  - {task.get('title')} {deadline_indicator}")
        
        print("\nStore Task Status Summary:")
        for store in data.get('stores', []):
            print(f"\n  Store: {store.get('storeName')} ({store.get('storeId')})")
            green_tasks = sum(1 for t in store.get('tasks', []) if t.get('isGreen'))
            submitted_tasks = sum(1 for t in store.get('tasks', []) if t.get('submitted'))
            print(f"    Tasks: {green_tasks} green / {submitted_tasks} submitted / {len(store.get('tasks', []))} total")
            
            audit = store.get('mobileAudit', {})
            audit_status = "GREEN" if audit.get('isGreen') else f"NOT GREEN ({audit.get('verified')}/3 verified)"
            print(f"    Mobile Audit: {audit_status}")
        
        assert response.status_code == 200
        print("\nPASS: Response summary documented successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
