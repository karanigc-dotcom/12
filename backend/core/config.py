"""Application configuration and environment variables."""
import os
import logging
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent.parent
load_dotenv(ROOT_DIR / '.env', override=False)

# Database
MONGO_URL = os.environ['MONGO_URL']
DB_NAME = os.environ['DB_NAME']

# JWT Configuration
JWT_SECRET = os.environ.get('JWT_SECRET')
if not JWT_SECRET:
    JWT_SECRET = 'retail-flow-secret-key-change-in-production'
    logging.warning("JWT_SECRET not set in environment. Using default value. Set JWT_SECRET for production!")
JWT_ALGORITHM = 'HS256'

# VAPID keys for push notifications
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_CLAIMS_EMAIL = os.environ.get('VAPID_CLAIMS_EMAIL', 'admin@valueplus.com')

# CORS
CORS_ORIGINS = os.environ.get('CORS_ORIGINS', '*')

# Geo-fencing
GEOFENCE_RADIUS_METERS = 700

# Pagination defaults
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 5000

# Emergent LLM Key for AI verification
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY', '')

# SAP Business One Service Layer
SAP_SERVICE_LAYER_URL = os.environ.get('SAP_SERVICE_LAYER_URL', '')
SAP_COMPANY_DB = os.environ.get('SAP_COMPANY_DB', '')
SAP_USER = os.environ.get('SAP_USER', '')
SAP_PASSWORD = os.environ.get('SAP_PASSWORD', '')
SAP_PUSH_API_KEY = os.environ.get('SAP_PUSH_API_KEY', '')
