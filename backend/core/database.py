"""Database connection and client management with optimizations for high traffic."""
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
import logging
from .config import MONGO_URL, DB_NAME

logger = logging.getLogger(__name__)

# MongoDB connection with optimized settings for 50+ users
# Connection pool settings help reuse connections and handle concurrent requests
client = AsyncIOMotorClient(
    MONGO_URL,
    # Connection pool settings
    maxPoolSize=50,
    minPoolSize=10,
    maxIdleTimeMS=30000,
    
    # Timeout settings - generous for Atlas under load
    connectTimeoutMS=20000,
    serverSelectionTimeoutMS=20000,
    socketTimeoutMS=60000,
    
    # Retry settings
    retryWrites=True,
    retryReads=True,
    
    # Performance settings
    w='majority',
    journal=True,
    
    # Read from secondaries to reduce primary load
    readPreference='secondaryPreferred',
)

db = client[DB_NAME]


async def create_indexes():
    """Create database indexes for optimized query performance."""
    try:
        logger.info("Creating database indexes...")
        
        # ID indexes — critical for lookups by UUID
        await db.submissions.create_index("id", unique=True)
        await db.users.create_index("id", unique=True)
        await db.mobile_audit_tasks.create_index("id", unique=True)
        await db.failed_audit_resolutions.create_index("id", unique=True)
        await db.store_visits.create_index("id", unique=True)
        
        # Submissions indexes
        await db.submissions.create_index([("storeManagerId", ASCENDING), ("date", DESCENDING)])
        await db.submissions.create_index([("storeId", ASCENDING), ("date", DESCENDING)])
        await db.submissions.create_index([("taskTemplateId", ASCENDING), ("date", DESCENDING)])
        await db.submissions.create_index("submittedAt")
        await db.submissions.create_index("status")
        
        # Mobile audit tasks indexes
        await db.mobile_audit_tasks.create_index([("storeId", ASCENDING), ("date", DESCENDING)])
        await db.mobile_audit_tasks.create_index([("userId", ASCENDING), ("date", DESCENDING)])
        await db.mobile_audit_tasks.create_index("date")
        await db.mobile_audit_tasks.create_index("status")
        
        # Mobile inventory indexes
        await db.mobile_inventory.create_index("store_code")
        await db.mobile_inventory.create_index("serial_number")
        await db.mobile_inventory.create_index("date_added")
        
        # Users indexes
        await db.users.create_index("email", unique=True)
        await db.users.create_index("role")
        await db.users.create_index("storeId")
        
        # Stores indexes
        await db.stores.create_index("storeId", unique=True)
        await db.stores.create_index("retailHeadId")
        await db.stores.create_index("retailHeadMobileId")
        await db.stores.create_index("marketingHeadId")
        await db.stores.create_index("accountsHeadId")
        
        # Task templates indexes
        await db.task_templates.create_index("id", unique=True)
        await db.task_templates.create_index("reviewerHeadType")
        
        # Failed audit resolutions indexes
        await db.failed_audit_resolutions.create_index([("storeId", ASCENDING), ("status", ASCENDING)])
        await db.failed_audit_resolutions.create_index("auditTaskId")
        
        # Location pings indexes
        await db.location_pings.create_index([("managerId", ASCENDING), ("date", DESCENDING)])
        
        # Store visits indexes
        await db.store_visits.create_index([("retailHeadId", ASCENDING), ("date", DESCENDING)])
        await db.store_visits.create_index("storeId")
        await db.store_visits.create_index("status")
        
        # Push subscriptions indexes
        await db.push_subscriptions.create_index("userId")
        
        logger.info("Database indexes created successfully")
    except Exception as e:
        logger.warning(f"Error creating indexes (may already exist): {e}")


async def close_db_connection():
    """Close the database connection."""
    logger.info("Closing database connection...")
    client.close()


async def check_db_health():
    """Check database connection health."""
    try:
        await client.admin.command('ping')
        return True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return False
