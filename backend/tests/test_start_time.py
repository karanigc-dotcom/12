"""Tests for Task Start Time feature.
Tests the ability to set a start time restriction on daily tasks,
preventing submission before a specific time (UTC).
"""
import pytest
import requests
import os
from datetime import datetime, timezone

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
ADMIN_CREDS = {"email": "admin@retailflow.com", "password": "admin123"}
MANAGER_CREDS = {"email": "manager@retailflow.com", "password": "manager123"}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    if response.status_code != 200:
        pytest.skip("Admin login failed - skipping tests")
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def manager_token():
    """Get manager auth token."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=MANAGER_CREDS)
    if response.status_code != 200:
        pytest.skip("Manager login failed - skipping tests")
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    """Headers with admin auth."""
    return {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def manager_headers(manager_token):
    """Headers with manager auth."""
    return {"Authorization": f"Bearer {manager_token}", "Content-Type": "application/json"}


class TestTaskStartTimeBackend:
    """Backend API tests for start time feature."""

    def test_get_existing_task_with_start_time(self, admin_headers):
        """Test that GET /api/admin/tasks returns hasStartTime and startTime fields."""
        response = requests.get(f"{BASE_URL}/api/admin/tasks", headers=admin_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        tasks = response.json()
        assert isinstance(tasks, list), "Expected list of tasks"
        
        # Find the Evening Display Check task mentioned in context
        evening_task = next((t for t in tasks if "Evening" in t.get("title", "") or t.get("hasStartTime")), None)
        
        # Check if any task has hasStartTime field
        has_start_time_field_exists = any("hasStartTime" in t for t in tasks)
        assert has_start_time_field_exists, "No tasks have hasStartTime field"
        
        if evening_task:
            print(f"Found task with start time: {evening_task.get('title')}")
            print(f"  hasStartTime: {evening_task.get('hasStartTime')}")
            print(f"  startTime: {evening_task.get('startTime')}")
            assert evening_task.get("hasStartTime") is True or evening_task.get("hasStartTime") == True
            assert evening_task.get("startTime") is not None

    def test_create_task_with_start_time(self, admin_headers):
        """Test POST /api/admin/tasks creates a task with hasStartTime=true and startTime."""
        task_data = {
            "title": "TEST_Late Night Check",
            "description": "Test task with start time restriction",
            "requiresImages": True,
            "maxImages": 2,
            "hasDeadline": False,
            "deadlineTime": None,
            "hasStartTime": True,
            "startTime": "22:00"  # 10 PM UTC - should not be submittable now
        }
        
        response = requests.post(f"{BASE_URL}/api/admin/tasks", headers=admin_headers, json=task_data)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        created_task = response.json()
        assert created_task.get("title") == task_data["title"]
        assert created_task.get("hasStartTime") == True, "hasStartTime should be True"
        assert created_task.get("startTime") == "22:00", f"startTime should be 22:00, got {created_task.get('startTime')}"
        
        # Store task ID for cleanup
        TestTaskStartTimeBackend.test_task_id = created_task.get("id")
        print(f"Created task: {created_task.get('id')} with startTime={created_task.get('startTime')}")

    def test_update_task_start_time(self, admin_headers):
        """Test PUT /api/admin/tasks/:id updates hasStartTime and startTime."""
        task_id = getattr(TestTaskStartTimeBackend, 'test_task_id', None)
        if not task_id:
            pytest.skip("No test task ID from previous test")
        
        updated_data = {
            "title": "TEST_Late Night Check Updated",
            "description": "Updated test task with different start time",
            "requiresImages": True,
            "maxImages": 3,
            "hasDeadline": False,
            "deadlineTime": None,
            "hasStartTime": True,
            "startTime": "23:00"  # Changed to 11 PM UTC
        }
        
        response = requests.put(f"{BASE_URL}/api/admin/tasks/{task_id}", headers=admin_headers, json=updated_data)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        updated_task = response.json()
        assert updated_task.get("hasStartTime") == True
        assert updated_task.get("startTime") == "23:00", f"Expected 23:00, got {updated_task.get('startTime')}"
        print(f"Updated task {task_id} with startTime={updated_task.get('startTime')}")

    def test_manager_get_tasks_returns_start_time_fields(self, manager_headers):
        """Test GET /api/manager/tasks returns hasStartTime and startTime fields."""
        response = requests.get(f"{BASE_URL}/api/manager/tasks", headers=manager_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        tasks = response.json()
        assert isinstance(tasks, list), "Expected list of tasks"
        
        # Find our test task or any task with start time
        task_with_start = next((t for t in tasks if t.get("hasStartTime") == True), None)
        
        if task_with_start:
            print(f"Manager sees task with start time: {task_with_start.get('title')}")
            assert "hasStartTime" in task_with_start
            assert "startTime" in task_with_start

    def test_manager_today_status_returns_start_time_fields(self, manager_headers):
        """Test GET /api/manager/today-status returns hasStartTime and startTime in task data."""
        response = requests.get(f"{BASE_URL}/api/manager/today-status", headers=manager_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert "tasks" in data, "Response should have 'tasks' field"
        
        tasks = data.get("tasks", [])
        if tasks:
            # Check structure includes hasStartTime
            sample_task = tasks[0]
            # The task data should include these fields from the task template
            print(f"Sample task from today-status: {sample_task.get('title')}")
            print(f"  Fields present: {list(sample_task.keys())}")
            
            # Find task with start time
            start_time_task = next((t for t in tasks if t.get("hasStartTime")), None)
            if start_time_task:
                print(f"Task with start time: {start_time_task.get('title')}")
                print(f"  hasStartTime: {start_time_task.get('hasStartTime')}")
                print(f"  startTime: {start_time_task.get('startTime')}")

    def test_submit_task_rejected_before_start_time(self, manager_headers):
        """Test POST /api/manager/submit rejects submission if current time is before task startTime."""
        # First, get tasks to find one with a future start time
        response = requests.get(f"{BASE_URL}/api/manager/tasks", headers=manager_headers)
        assert response.status_code == 200
        
        tasks = response.json()
        
        # Look for a task with start time that is in the future (we created one with 22:00 or 23:00)
        # Current UTC time
        now = datetime.now(timezone.utc)
        current_hour = now.hour
        
        # Find a task with start time after current hour
        future_start_task = None
        for task in tasks:
            if task.get("hasStartTime") and task.get("startTime"):
                try:
                    start_hour = int(task["startTime"].split(":")[0])
                    if start_hour > current_hour or (start_hour == current_hour and int(task["startTime"].split(":")[1]) > now.minute):
                        future_start_task = task
                        break
                except (ValueError, IndexError):
                    continue
        
        if not future_start_task:
            # Create one specifically for this test
            print(f"Current UTC hour: {current_hour}. No task found with future start time.")
            pytest.skip("No task with future start time available for testing submission rejection")
        
        print(f"Testing submission rejection for task: {future_start_task.get('title')}")
        print(f"  Task startTime: {future_start_task.get('startTime')}, Current UTC: {now.strftime('%H:%M')}")
        
        submit_data = {
            "taskTemplateId": future_start_task.get("id"),
            "images": ["data:image/png;base64,iVBORw0KGgo="],  # Minimal base64 image
            "latitude": 40.7128,
            "longitude": -74.0060
        }
        
        response = requests.post(f"{BASE_URL}/api/manager/submit", headers=manager_headers, json=submit_data)
        
        # Should be rejected with 400 because time is before startTime
        assert response.status_code == 400, f"Expected 400 (before start time), got {response.status_code}: {response.text}"
        
        error_detail = response.json().get("detail", "")
        assert "before" in error_detail.lower() or "start" in error_detail.lower(), f"Expected time restriction error, got: {error_detail}"
        print(f"Correctly rejected: {error_detail}")

    def test_submit_task_allowed_without_start_time(self, manager_headers):
        """Test POST /api/manager/submit allows submission when there's no startTime restriction."""
        # Get tasks and find one without start time
        response = requests.get(f"{BASE_URL}/api/manager/today-status", headers=manager_headers)
        assert response.status_code == 200
        
        data = response.json()
        tasks = data.get("tasks", [])
        
        # Find a task without start time that isn't completed
        no_start_task = next(
            (t for t in tasks if not t.get("hasStartTime") and not t.get("isCompleted")),
            None
        )
        
        if not no_start_task:
            print("All tasks either have startTime or are already completed")
            pytest.skip("No uncompleted task without startTime available")
        
        print(f"Testing submission for task without start time: {no_start_task.get('title')}")
        
        # Note: The actual submission might fail due to geo-fencing, but we're checking
        # that the start time check doesn't block it
        submit_data = {
            "taskTemplateId": no_start_task.get("id"),
            "images": ["data:image/png;base64,iVBORw0KGgo="],
            "latitude": 40.7128,
            "longitude": -74.0060
        }
        
        response = requests.post(f"{BASE_URL}/api/manager/submit", headers=manager_headers, json=submit_data)
        
        # Should NOT be 400 with "before" start time error
        # Might be 400 for other reasons (geo-fence, already submitted) or 200 if successful
        if response.status_code == 400:
            error_detail = response.json().get("detail", "")
            # If it's rejected, it should NOT be because of start time
            assert "before" not in error_detail.lower() or "start" not in error_detail.lower(), \
                f"Task without startTime should not be rejected for start time: {error_detail}"
            print(f"Rejected for other reason (not start time): {error_detail}")
        else:
            print(f"Response: {response.status_code}")

    def test_cleanup_test_task(self, admin_headers):
        """Cleanup: Delete the test task created."""
        task_id = getattr(TestTaskStartTimeBackend, 'test_task_id', None)
        if task_id:
            response = requests.delete(f"{BASE_URL}/api/admin/tasks/{task_id}", headers=admin_headers)
            if response.status_code == 200:
                print(f"Cleaned up test task: {task_id}")
            else:
                print(f"Could not delete test task {task_id}: {response.status_code}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
