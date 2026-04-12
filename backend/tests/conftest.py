"""Pytest conftest — ensures test credentials are available via environment."""
import os


def pytest_configure():
    """Set default test credentials in environment if not already set."""
    defaults = {
        'REACT_APP_BACKEND_URL': 'http://localhost:8001',
        'TEST_ADMIN_EMAIL': 'admin@retailflow.com',
        'TEST_ADMIN_PASSWORD': 'admin123',
        'TEST_HEAD_EMAIL': 'head@retailflow.com',
        'TEST_HEAD_PASSWORD': 'head123',
        'TEST_MANAGER_EMAIL': 'manager@retailflow.com',
        'TEST_MANAGER_PASSWORD': 'manager123',
        'TEST_POWER_EMAIL': 'power@retailflow.com',
        'TEST_POWER_PASSWORD': 'power123',
    }
    for key, val in defaults.items():
        os.environ.setdefault(key, val)
