import requests
import sys

BASE_URL = "http://localhost:8000"

def test_login():
    print("Testing login...")
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "username": "admin",
        "password": "admin123"
    })
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"Login successful! Token: {data.get('access_token', 'NOT_FOUND')[:50]}...")
        return data.get('access_token')
    else:
        print(f"Login failed: {response.text}")
        return None

def test_protected_endpoint(token):
    print("\nTesting protected endpoint /api/auth/me...")
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/api/auth/me", headers=headers)
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        print(f"Success! User: {response.json()}")
    else:
        print(f"Failed: {response.text}")

def test_tasks(token):
    print("\nTesting /api/tasks...")
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/api/tasks", headers=headers)
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        print(f"Success! Tasks count: {len(response.json())}")
    else:
        print(f"Failed: {response.text}")

if __name__ == "__main__":
    token = test_login()
    if token:
        test_protected_endpoint(token)
        test_tasks(token)
    else:
        print("\nLogin test failed. Is the server running?")
        sys.exit(1)
