"""Application configuration and environment variables."""
import os
import secrets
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
    JWT_SECRET = secrets.token_urlsafe(32)
    logging.warning("JWT_SECRET not set. Generated ephemeral key — set JWT_SECRET env var for production!")
JWT_ALGORITHM: str = 'HS256'

# VAPID keys for push notifications
VAPID_PUBLIC_KEY: str = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY: str = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_CLAIMS_EMAIL: str = os.environ.get('VAPID_CLAIMS_EMAIL', '')

# CORS
CORS_ORIGINS: str = os.environ.get('CORS_ORIGINS', '*')

# Geo-fencing
GEOFENCE_RADIUS_METERS: int = 700

# Pagination defaults
DEFAULT_PAGE_SIZE: int = 100
MAX_PAGE_SIZE: int = 5000

# Emergent LLM Key for AI verification
EMERGENT_LLM_KEY: str = os.environ.get('EMERGENT_LLM_KEY', '')

# SAP Business One Service Layer
SAP_SERVICE_LAYER_URL: str = os.environ.get('SAP_SERVICE_LAYER_URL', '')
SAP_COMPANY_DB: str = os.environ.get('SAP_COMPANY_DB', '')
SAP_USER: str = os.environ.get('SAP_USER', '')
SAP_PASSWORD: str = os.environ.get('SAP_PASSWORD', '')
SAP_PUSH_API_KEY: str = os.environ.get('SAP_PUSH_API_KEY', '')
