#!/usr/bin/env python3

import requests
import sys
import json
import time
from datetime import datetime

class TaskBoardAPITester:
    def __init__(self, base_url="https://workboard-app-1.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []
        self.created_task_ids = []

    def log_test(self, name, success, details="", error=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            
        result = {
            "test_name": name,
            "success": success,
            "details": details,
            "error": error,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {name}")
        if details:
            print(f"    Details: {details}")
        if error:
            print(f"    Error: {error}")

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        if headers is None:
            headers = {'Content-Type': 'application/json'}

        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=10)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=10)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers, timeout=10)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=10)

            success = response.status_code == expected_status
            
            if success:
                try:
                    response_data = response.json()
                    self.log_test(name, True, f"Status: {response.status_code}, Response: {json.dumps(response_data, indent=2)[:200]}...")
                    return True, response_data
                except:
                    self.log_test(name, True, f"Status: {response.status_code}")
                    return True, {}
            else:
                try:
                    error_data = response.json()
                    self.log_test(name, False, f"Expected {expected_status}, got {response.status_code}", str(error_data))
                except:
                    self.log_test(name, False, f"Expected {expected_status}, got {response.status_code}", response.text[:200])
                return False, {}

        except Exception as e:
            self.log_test(name, False, "", str(e))
            return False, {}

    def test_root_endpoint(self):
        """Test root API endpoint"""
        return self.run_test("Root API Endpoint", "GET", "", 200)

    def test_create_task(self, board="Work", title="Test Task", description="Test Description"):
        """Test task creation"""
        task_data = {
            "title": title,
            "description": description,
            "status": "TODO",
            "priority": "MEDIUM",
            "category": "Testing",
            "color": "#FF6B6B",
            "board": board
        }
        success, response = self.run_test("Create Task", "POST", "tasks", 200, task_data)
        if success and 'id' in response:
            self.created_task_ids.append(response['id'])
            return response['id']
        return None

    def test_get_tasks(self):
        """Test getting all tasks"""
        return self.run_test("Get All Tasks", "GET", "tasks", 200)

    def test_get_tasks_by_board(self, board="Work"):
        """Test getting tasks by board"""
        return self.run_test(f"Get Tasks by Board ({board})", "GET", f"tasks?board={board}", 200)

    def test_get_task_by_id(self, task_id):
        """Test getting specific task"""
        return self.run_test("Get Task by ID", "GET", f"tasks/{task_id}", 200)

    def test_update_task(self, task_id):
        """Test updating task"""
        update_data = {
            "title": "Updated Test Task",
            "status": "IN_PROGRESS",
            "priority": "HIGH"
        }
        return self.run_test("Update Task", "PUT", f"tasks/{task_id}", 200, update_data)

    def test_move_task(self, task_id, target_board="Personal"):
        """Test moving task between boards"""
        move_data = {"target_board": target_board}
        return self.run_test("Move Task", "POST", f"tasks/{task_id}/move", 200, move_data)

    def test_delete_task(self, task_id):
        """Test deleting task"""
        return self.run_test("Delete Task", "DELETE", f"tasks/{task_id}", 200)

    def test_undo_delete(self):
        """Test undo delete functionality"""
        return self.run_test("Undo Delete Task", "POST", "tasks/undo-delete", 200)

    def test_clear_board(self, board="Ideas"):
        """Test clearing board"""
        return self.run_test(f"Clear Board ({board})", "POST", f"boards/{board}/clear", 200)

    def test_undo_clear_board(self, board="Ideas"):
        """Test undo clear board"""
        return self.run_test(f"Undo Clear Board ({board})", "POST", f"boards/{board}/undo-clear", 200)

    def test_ai_generate_description(self):
        """Test AI description generation"""
        ai_data = {"title": "Implement user authentication system"}
        return self.run_test("AI Generate Description", "POST", "tasks/generate-description", 200, ai_data)

    def test_get_task_activity(self, task_id):
        """Test getting task activity"""
        return self.run_test("Get Task Activity", "GET", f"tasks/{task_id}/activity", 200)

    def test_analytics(self):
        """Test analytics endpoint"""
        return self.run_test("Get Analytics", "GET", "analytics", 200)

    def test_logs(self):
        """Test logs endpoint"""
        return self.run_test("Get Logs", "GET", "logs", 200)

    def test_metrics(self):
        """Test metrics endpoint"""
        return self.run_test("Get Metrics", "GET", "metrics", 200)

    def test_export(self):
        """Test export functionality"""
        return self.run_test("Export Tasks", "GET", "export", 200)

    def test_search_functionality(self):
        """Test search functionality"""
        return self.run_test("Search Tasks", "GET", "tasks?search=Test", 200)

    def test_filter_functionality(self):
        """Test filter functionality"""
        success1, _ = self.run_test("Filter by Status", "GET", "tasks?status=TODO", 200)
        success2, _ = self.run_test("Filter by Priority", "GET", "tasks?priority=HIGH", 200)
        success3, _ = self.run_test("Filter by Category", "GET", "tasks?category=Testing", 200)
        return success1 and success2 and success3

    def run_comprehensive_test(self):
        """Run all tests in sequence"""
        print("🚀 Starting TaskBoard API Comprehensive Test")
        print("=" * 60)

        # Basic API tests
        self.test_root_endpoint()
        
        # Task CRUD operations
        task_id = self.test_create_task()
        if task_id:
            self.test_get_task_by_id(task_id)
            self.test_update_task(task_id)
            
            # Test activity tracking
            self.test_get_task_activity(task_id)
            
            # Test move functionality
            self.test_move_task(task_id, "Personal")
            
            # Test delete and undo
            self.test_delete_task(task_id)
            time.sleep(1)  # Wait a bit before undo
            self.test_undo_delete()

        # Create multiple tasks for testing
        task_id2 = self.test_create_task("Ideas", "Second Test Task", "Another test task")
        task_id3 = self.test_create_task("Work", "Third Test Task", "Yet another test task")

        # Test board operations
        self.test_get_tasks()
        self.test_get_tasks_by_board("Work")
        self.test_get_tasks_by_board("Personal")
        self.test_get_tasks_by_board("Ideas")

        # Test search and filter
        self.test_search_functionality()
        self.test_filter_functionality()

        # Test board clearing (use Ideas board as it should have fewer tasks)
        self.test_clear_board("Ideas")
        time.sleep(1)  # Wait a bit before undo
        self.test_undo_clear_board("Ideas")

        # Test AI functionality
        self.test_ai_generate_description()

        # Test analytics and monitoring
        self.test_analytics()
        self.test_logs()
        self.test_metrics()
        self.test_export()

        # Print summary
        print("\n" + "=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        print(f"📈 Success Rate: {success_rate:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print("⚠️  Some tests failed. Check the details above.")
            return 1

def main():
    tester = TaskBoardAPITester()
    return tester.run_comprehensive_test()

if __name__ == "__main__":
    sys.exit(main())