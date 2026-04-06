"""Test configuration — credentials loaded from environment."""
import os

TEST_ADMIN_EMAIL = os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com')
TEST_ADMIN_PASSWORD = os.environ.get('TEST_ADMIN_PASSWORD', 'admin123')
TEST_HEAD_EMAIL = os.environ.get('TEST_HEAD_EMAIL', 'head@retailflow.com')
TEST_HEAD_PASSWORD = os.environ.get('TEST_HEAD_PASSWORD', 'head123')
TEST_MANAGER_EMAIL = os.environ.get('TEST_MANAGER_EMAIL', 'manager@retailflow.com')
TEST_MANAGER_PASSWORD = os.environ.get('TEST_MANAGER_PASSWORD', 'manager123')
