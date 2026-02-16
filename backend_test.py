import requests
import sys
from datetime import datetime
import json
import base64

class RetailFlowAPITester:
    def __init__(self, base_url="https://task-manager-pro-24.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.manager_token = None
        self.head_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_entities = {
            'users': [],
            'stores': [],
            'tasks': [],
            'submissions': []
        }

    def run_test(self, name, method, endpoint, expected_status, data=None, token=None, files=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                if files:
                    # Remove Content-Type for file uploads
                    headers.pop('Content-Type', None)
                    response = requests.post(url, headers=headers, files=files)
                else:
                    response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    return success, response.json()
                except:
                    return success, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    print(f"Response: {response.json()}")
                except:
                    print(f"Response text: {response.text}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_admin_login(self):
        """Test admin login"""
        print("\n=== ADMIN AUTHENTICATION ===")
        success, response = self.run_test(
            "Admin Login",
            "POST",
            "auth/login",
            200,
            data={"email": "admin@retailflow.com", "password": "admin123"}
        )
        if success and 'token' in response:
            self.admin_token = response['token']
            print(f"Admin logged in successfully, role: {response['user']['role']}")
            return True
        return False

    def test_admin_user_management(self):
        """Test admin user management operations"""
        print("\n=== ADMIN USER MANAGEMENT ===")
        
        # Create retail head
        retail_head_data = {
            "email": f"head_{datetime.now().strftime('%H%M%S')}@test.com",
            "password": "testpass123",
            "role": "head",
            "assignedStores": []
        }
        success, response = self.run_test(
            "Create Retail Head",
            "POST",
            "admin/users",
            200,
            data=retail_head_data,
            token=self.admin_token
        )
        if success:
            self.created_entities['users'].append(response['id'])
            retail_head_id = response['id']
            print(f"Created retail head with ID: {retail_head_id}")
        else:
            return False

        # Get all users
        success, response = self.run_test(
            "Get All Users",
            "GET",
            "admin/users",
            200,
            token=self.admin_token
        )
        if not success:
            return False

        # Create store
        store_data = {
            "storeId": f"STR{datetime.now().strftime('%H%M%S')}",
            "name": f"Test Store {datetime.now().strftime('%H%M%S')}",
            "retailHeadId": retail_head_id
        }
        success, response = self.run_test(
            "Create Store",
            "POST",
            "admin/stores",
            200,
            data=store_data,
            token=self.admin_token
        )
        if success:
            self.created_entities['stores'].append(response['id'])
            store_id = response['storeId']
            store_name = response['name']
            print(f"Created store: {store_name} (ID: {store_id})")
        else:
            return False

        # Create store manager
        manager_data = {
            "email": f"manager_{datetime.now().strftime('%H%M%S')}@test.com",
            "password": "testpass123",
            "role": "manager",
            "storeId": store_id,
            "storeName": store_name
        }
        success, response = self.run_test(
            "Create Store Manager",
            "POST",
            "admin/users",
            200,
            data=manager_data,
            token=self.admin_token
        )
        if success:
            self.created_entities['users'].append(response['id'])
            print(f"Created store manager with ID: {response['id']}")
            
            # Login as manager to get token
            login_success, login_response = self.run_test(
                "Manager Login",
                "POST",
                "auth/login",
                200,
                data={"email": manager_data['email'], "password": manager_data['password']}
            )
            if login_success:
                self.manager_token = login_response['token']
                print(f"Manager logged in successfully")
            
            # Login as head to get token
            head_login_success, head_login_response = self.run_test(
                "Head Login",
                "POST",
                "auth/login",
                200,
                data={"email": retail_head_data['email'], "password": retail_head_data['password']}
            )
            if head_login_success:
                self.head_token = head_login_response['token']
                print(f"Head logged in successfully")
        
        return success

    def test_task_management(self):
        """Test task template management"""
        print("\n=== TASK TEMPLATE MANAGEMENT ===")
        
        # Create task template
        task_data = {
            "title": f"Test Task {datetime.now().strftime('%H%M%S')}",
            "description": "This is a test task for image submission",
            "requiresImages": True,
            "maxImages": 3,
            "hasDeadline": True,
            "deadlineTime": "17:00"
        }
        success, response = self.run_test(
            "Create Task Template",
            "POST",
            "admin/tasks",
            200,
            data=task_data,
            token=self.admin_token
        )
        if success:
            self.created_entities['tasks'].append(response['id'])
            task_id = response['id']
            print(f"Created task template with ID: {task_id}")
        else:
            return False

        # Get all tasks
        success, response = self.run_test(
            "Get All Tasks",
            "GET",
            "admin/tasks",
            200,
            token=self.admin_token
        )
        if not success:
            return False

        # Update task
        updated_task_data = {
            "title": f"Updated Test Task {datetime.now().strftime('%H%M%S')}",
            "description": "This is an updated test task",
            "requiresImages": True,
            "maxImages": 2,
            "hasDeadline": False,
            "deadlineTime": ""
        }
        success, response = self.run_test(
            "Update Task Template",
            "PUT",
            f"admin/tasks/{task_id}",
            200,
            data=updated_task_data,
            token=self.admin_token
        )
        
        return success

    def test_manager_operations(self):
        """Test store manager operations"""
        print("\n=== STORE MANAGER OPERATIONS ===")
        
        if not self.manager_token:
            print("❌ No manager token available")
            return False

        # Get manager tasks
        success, response = self.run_test(
            "Get Manager Tasks",
            "GET",
            "manager/tasks",
            200,
            token=self.manager_token
        )
        if not success or not response:
            return False

        tasks = response
        if not tasks:
            print("❌ No tasks available for testing")
            return False

        task_id = tasks[0]['id']
        
        # Get today's status
        success, response = self.run_test(
            "Get Today Status",
            "GET",
            "manager/today-status",
            200,
            token=self.manager_token
        )
        if not success:
            return False
            
        print(f"Today's status: {response}")

        # Test image upload (simulated)
        # Create a small test image in base64
        test_image_data = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        files = {'file': ('test.png', base64.b64decode(test_image_data), 'image/png')}
        
        success, response = self.run_test(
            "Upload Image",
            "POST",
            "manager/upload-image",
            200,
            token=self.manager_token,
            files=files
        )
        if not success:
            return False

        image_url = response.get('imageUrl', '')
        print(f"Image uploaded: {image_url[:50]}...")

        # Submit task
        submission_data = {
            "taskTemplateId": task_id,
            "images": [image_url] if image_url else []
        }
        success, response = self.run_test(
            "Submit Task",
            "POST",
            "manager/submit",
            200,
            data=submission_data,
            token=self.manager_token
        )
        if success:
            self.created_entities['submissions'].append(response['id'])
            print(f"Task submitted with ID: {response['id']}")
        else:
            return False

        # Get manager submissions
        success, response = self.run_test(
            "Get Manager Submissions",
            "GET",
            "manager/submissions",
            200,
            token=self.manager_token
        )
        
        return success

    def test_head_operations(self):
        """Test retail head operations"""
        print("\n=== RETAIL HEAD OPERATIONS ===")
        
        if not self.head_token:
            print("❌ No head token available")
            return False

        # Get submissions for review
        success, response = self.run_test(
            "Get Head Submissions",
            "GET",
            "head/submissions",
            200,
            token=self.head_token
        )
        if not success:
            return False

        submissions = response
        if submissions:
            submission_id = submissions[0]['id']
            
            # Review submission
            review_data = {
                "submissionId": submission_id,
                "status": "approved",
                "rating": 4,
                "comments": "Good work! Task completed satisfactorily."
            }
            success, response = self.run_test(
                "Review Submission",
                "POST",
                "head/review",
                200,
                data=review_data,
                token=self.head_token
            )
            if not success:
                return False

        # Get daily analytics
        success, response = self.run_test(
            "Get Daily Analytics",
            "GET",
            "head/analytics?period=daily",
            200,
            token=self.head_token
        )
        if not success:
            return False
        
        print(f"Daily analytics: {response}")

        # Get monthly analytics
        success, response = self.run_test(
            "Get Monthly Analytics",
            "GET",
            "head/analytics?period=monthly",
            200,
            token=self.head_token
        )
        
        print(f"Monthly analytics: {response}")
        
        return success

    def test_admin_analytics(self):
        """Test admin analytics"""
        print("\n=== ADMIN ANALYTICS ===")
        
        success, response = self.run_test(
            "Get Admin Analytics",
            "GET",
            "admin/analytics",
            200,
            token=self.admin_token
        )
        
        if success:
            print(f"Admin analytics: {response}")
        
        return success

    def test_authorization(self):
        """Test role-based access control"""
        print("\n=== AUTHORIZATION TESTS ===")
        
        # Test manager accessing admin endpoint (should fail)
        success, response = self.run_test(
            "Manager accessing Admin Users (should fail)",
            "GET",
            "admin/users",
            403,
            token=self.manager_token
        )
        
        # Test head accessing manager endpoint (should fail)
        success2, response = self.run_test(
            "Head accessing Manager Tasks (should fail)",
            "GET",
            "manager/tasks",
            403,
            token=self.head_token
        )
        
        # Test accessing endpoints without token (should fail)
        success3, response = self.run_test(
            "Accessing Protected Endpoint without Token (should fail)",
            "GET",
            "admin/users",
            401
        )
        
        return success and success2 and success3

    def cleanup(self):
        """Clean up created test data"""
        print("\n=== CLEANUP ===")
        
        # Delete created tasks
        for task_id in self.created_entities['tasks']:
            self.run_test(
                f"Delete Task {task_id}",
                "DELETE",
                f"admin/tasks/{task_id}",
                200,
                token=self.admin_token
            )
        
        # Delete created stores
        for store_id in self.created_entities['stores']:
            self.run_test(
                f"Delete Store {store_id}",
                "DELETE",
                f"admin/stores/{store_id}",
                200,
                token=self.admin_token
            )
        
        # Delete created users
        for user_id in self.created_entities['users']:
            self.run_test(
                f"Delete User {user_id}",
                "DELETE",
                f"admin/users/{user_id}",
                200,
                token=self.admin_token
            )

def main():
    print("🏪 RetailFlow API Testing Started")
    print("=" * 50)
    
    tester = RetailFlowAPITester()
    
    try:
        # Run all tests
        tests = [
            tester.test_admin_login,
            tester.test_admin_user_management,
            tester.test_task_management,
            tester.test_manager_operations,
            tester.test_head_operations,
            tester.test_admin_analytics,
            tester.test_authorization
        ]
        
        all_passed = True
        for test in tests:
            if not test():
                all_passed = False
                print(f"\n❌ Test {test.__name__} failed")
            else:
                print(f"\n✅ Test {test.__name__} passed")
        
        # Cleanup
        tester.cleanup()
        
        # Print final results
        print(f"\n📊 Final Results:")
        print(f"Tests passed: {tester.tests_passed}/{tester.tests_run}")
        success_rate = (tester.tests_passed / tester.tests_run * 100) if tester.tests_run > 0 else 0
        print(f"Success rate: {success_rate:.1f}%")
        
        if all_passed and tester.tests_passed == tester.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print("❌ Some tests failed")
            return 1
            
    except Exception as e:
        print(f"💥 Test suite failed with error: {str(e)}")
        return 1

if __name__ == "__main__":
    sys.exit(main())