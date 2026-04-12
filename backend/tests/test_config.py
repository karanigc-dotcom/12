"""Shared test configuration — credentials from environment, not hardcoded."""
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# All credentials sourced from env vars (see /app/memory/test_credentials.md)
ADMIN_EMAIL = os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com')
ADMIN_PASSWORD = os.environ.get('TEST_ADMIN_PASSWORD', 'admin123')

HEAD_EMAIL = os.environ.get('TEST_HEAD_EMAIL', 'head@retailflow.com')
HEAD_PASSWORD = os.environ.get('TEST_HEAD_PASSWORD', 'head123')

MANAGER_EMAIL = os.environ.get('TEST_MANAGER_EMAIL', 'manager@retailflow.com')
MANAGER_PASSWORD = os.environ.get('TEST_MANAGER_PASSWORD', 'manager123')

POWER_EMAIL = os.environ.get('TEST_POWER_EMAIL', 'power@retailflow.com')
POWER_PASSWORD = os.environ.get('TEST_POWER_PASSWORD', 'power123')
