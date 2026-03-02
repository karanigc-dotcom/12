"""Database connection and client management with optimizations for high traffic."""
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from datetime import datetime, timezone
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

        # Incentive indexes
        await db.sales_transactions.create_index("billNo", unique=True)
        await db.sales_transactions.create_index([("promoterId", ASCENDING), ("billDate", DESCENDING)])
        await db.sales_transactions.create_index("billDate")
        await db.promoter_monthly_incentives.create_index([("promoterId", ASCENDING), ("month", DESCENDING)], unique=True)
        await db.promoters.create_index("id", unique=True)
        await db.promoters.create_index("userId")
        await db.promoter_attendance.create_index([("promoterId", ASCENDING), ("date", DESCENDING)])
        
        # Seed default incentive rules if none exist
        if await db.incentive_rules.count_documents({}) == 0:
            import uuid
            default_rules = [
                {'id': str(uuid.uuid4()), 'name': 'Battery Per Unit', 'incentiveType': 'per_unit', 'category': 'Battery', 'rate': 250, 'slabs': [], 'validFrom': '2026-01-01', 'validTo': '2027-12-31', 'active': True},
                {'id': str(uuid.uuid4()), 'name': 'UPS Per Unit', 'incentiveType': 'per_unit', 'category': 'UPS', 'rate': 100, 'slabs': [], 'validFrom': '2026-01-01', 'validTo': '2027-12-31', 'active': True},
                {'id': str(uuid.uuid4()), 'name': 'AC/Cooler Per Unit', 'incentiveType': 'per_unit', 'category': 'AC per Cooler', 'rate': 400, 'slabs': [], 'validFrom': '2026-01-01', 'validTo': '2027-12-31', 'active': True},
                {'id': str(uuid.uuid4()), 'name': 'Cooler Slab', 'incentiveType': 'slab', 'category': 'Cooler', 'rate': None, 'slabs': [
                    {'minQty': 100, 'amount': 15000}, {'minQty': 150, 'amount': 20000}, {'minQty': 200, 'amount': 25000},
                    {'minQty': 250, 'amount': 30000}, {'minQty': 300, 'amount': 35000}, {'minQty': 400, 'amount': 40000},
                    {'minQty': 500, 'amount': 50000}, {'minQty': 600, 'amount': 60000}, {'minQty': 750, 'amount': 75000},
                ], 'validFrom': '2026-01-01', 'validTo': '2027-12-31', 'active': True},
                {'id': str(uuid.uuid4()), 'name': 'Commercial Refrigeration Slab', 'incentiveType': 'slab', 'category': 'Commercial Refrigeration', 'rate': None, 'slabs': [
                    {'minQty': 50, 'amount': 2500}, {'minQty': 75, 'amount': 5000}, {'minQty': 100, 'amount': 7500},
                    {'minQty': 150, 'amount': 15000}, {'minQty': 200, 'amount': 20000}, {'minQty': 300, 'amount': 40000},
                ], 'validFrom': '2026-01-01', 'validTo': '2027-12-31', 'active': True},
            ]
            for r in default_rules:
                r['createdAt'] = datetime.now(timezone.utc).isoformat()
                await db.incentive_rules.insert_one(r)
            logger.info(f"Seeded {len(default_rules)} default incentive rules")
        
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
