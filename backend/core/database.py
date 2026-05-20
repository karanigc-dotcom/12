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


async def _cleanup_corrupted_mobile_fields() -> None:
    """One-time data cleanup: fix mobile fields with category text."""
    bad_mobile = await db.promoters.update_many(
        {'mobile': {'$in': ['Retail', 'Mobile', 'Finance', 'retail', 'mobile', 'finance']}},
        {'$set': {'mobile': ''}}
    )
    if bad_mobile.modified_count > 0:
        logger.info(f"Cleaned {bad_mobile.modified_count} corrupted mobile fields")


async def _migrate_date_fields(collection_name: str) -> None:
    """Normalize date fields from Date objects to strings for a given collection."""
    coll = db[collection_name]
    try:
        cursor = coll.find({'date': {'$type': 'date'}}, {'_id': 1, 'date': 1}).limit(50000)
        batch_ops = []
        async for doc in cursor:
            date_val = doc['date']
            date_str = date_val.strftime('%Y-%m-%d') if hasattr(date_val, 'strftime') else str(date_val)[:10]
            from pymongo import UpdateOne
            batch_ops.append(UpdateOne({'_id': doc['_id']}, {'$set': {'date': date_str}}))
        if batch_ops:
            result = await coll.bulk_write(batch_ops, ordered=False)
            logger.info(f"Migrated {result.modified_count} {collection_name} dates from Date to string")
    except Exception as e:
        logger.warning(f"Date migration for {collection_name} skipped: {e}")


async def _link_managers_to_stores() -> None:
    """Link manager_mobile and manager_accounts users to their stores."""
    try:
        for role, store_field, name_field in [
            ('manager_mobile', 'storeManagerMobileId', 'storeManagerMobileName'),
            ('manager_accounts', 'storeAccountsId', 'storeAccountsName'),
        ]:
            users = await db.users.find(
                {'role': role, 'storeId': {'$exists': True, '$ne': None}},
                {'_id': 0, 'id': 1, 'email': 1, 'storeId': 1}
            ).to_list(5000)
            for u in users:
                store = await db.stores.find_one({'storeId': u['storeId']}, {'_id': 0, store_field: 1})
                if store and not store.get(store_field):
                    await db.stores.update_one(
                        {'storeId': u['storeId']},
                        {'$set': {store_field: u['id'], name_field: u['email']}}
                    )
                    logger.info(f"Linked {role} {u['email']} to store {u['storeId']}")
    except Exception as e:
        logger.warning(f"Manager-store linking skipped: {e}")


async def _normalize_promoter_status() -> None:
    """Normalize promoter status to lowercase ('Active' -> 'active')."""
    try:
        result = await db.promoters.update_many(
            {'status': {'$regex': '^Active$', '$options': ''}},
            [{'$set': {'status': {'$toLower': '$status'}}}]
        )
        if result.modified_count > 0:
            logger.info(f"Normalized {result.modified_count} promoter statuses to lowercase")
    except Exception as e:
        logger.warning(f"Promoter status normalization skipped: {e}")


async def _create_collection_indexes() -> None:
    """Create all collection indexes for optimized query performance."""
    # Drop potentially conflicting old unique index
    try:
        await db.promoter_monthly_incentives.drop_index("promoterId_1_month_-1")
    except Exception:
        pass

    # Drop legacy unique index on sales_transactions.billNo — superseded by
    # the new compound key `lineId` (billNo + sku + branchCode), since one
    # invoice can now hold multiple line items (different SKUs).
    try:
        await db.sales_transactions.drop_index("billNo_1")
    except Exception:
        pass

    # ID indexes — critical for lookups by UUID
    for coll_name in ['submissions', 'users', 'mobile_audit_tasks', 'failed_audit_resolutions', 'store_visits']:
        try:
            await db[coll_name].create_index("id", unique=True)
        except Exception:
            pass

    indexes = [
        (db.submissions, [("storeManagerId", ASCENDING), ("date", DESCENDING)], False),
        (db.submissions, [("storeId", ASCENDING), ("date", DESCENDING)], False),
        (db.submissions, [("taskTemplateId", ASCENDING), ("date", DESCENDING)], False),
        (db.submissions, "date", False),
        (db.submissions, "submittedAt", False),
        (db.submissions, "status", False),
        (db.mobile_audit_tasks, [("storeId", ASCENDING), ("date", DESCENDING)], False),
        (db.mobile_audit_tasks, "date", False),
        (db.mobile_audit_tasks, "status", False),
        (db.users, "email", True),
        (db.users, "role", False),
        (db.users, "storeId", False),
        (db.stores, "storeId", True),
        (db.stores, "retailHeadId", False),
        (db.task_templates, "id", True),
        (db.task_templates, "reviewerHeadType", False),
        (db.failed_audit_resolutions, [("storeId", ASCENDING), ("status", ASCENDING)], False),
        (db.failed_audit_resolutions, "auditTaskId", False),
        (db.location_pings, [("managerId", ASCENDING), ("date", DESCENDING)], False),
        (db.store_visits, [("retailHeadId", ASCENDING), ("date", DESCENDING)], False),
        (db.store_visits, "storeId", False),
        (db.store_visits, "status", False),
        (db.push_subscriptions, "userId", False),
        # `lineId` (billNo + sku + branchCode) is the new unique key — one
        # invoice can have many SKUs, so billNo alone is NOT unique anymore.
        (db.sales_transactions, "lineId", True),
        (db.sales_transactions, "billNo", False),
        (db.sales_transactions, [("promoterId", ASCENDING), ("billDate", DESCENDING)], False),
        (db.sales_transactions, [("storeId", ASCENDING), ("billDate", DESCENDING)], False),
        (db.sales_transactions, [("month", ASCENDING), ("billStatus", ASCENDING)], False),
        (db.sales_transactions, "billDate", False),
        (db.sales_transactions, "uploadBatchId", False),
        (db.sales_upload_audit, "uploadBatchId", True),
        (db.sales_upload_audit, "uploadedAt", False),
        (db.store_category_targets, [("storeId", ASCENDING), ("category", ASCENDING), ("month", ASCENDING)], True),
        (db.store_category_targets, "month", False),
        (db.ai_rule_sessions, "sessionId", True),
        (db.ai_rule_sessions, "createdAt", False),
        (db.promoter_payouts, [("incentiveMonth", ASCENDING), ("incentivePromoterId", ASCENDING), ("roleType", ASCENDING), ("source", ASCENDING)], False),
        (db.promoters, "id", True),
        (db.promoters, "userId", False),
        (db.promoter_attendance, [("promoterId", ASCENDING), ("date", DESCENDING)], False),
        (db.promoter_attendance, [("storeId", ASCENDING), ("date", DESCENDING)], False),
        (db.promoter_attendance, [("date", ASCENDING), ("brand", ASCENDING)], False),
        (db.promoter_attendance, "date", False),
        # Lead Management indexes
        (db.leads, "id", True),
        (db.leads, "assignedManagerId", False),
        (db.leads, "assignedStoreId", False),
        (db.leads, "retailHeadId", False),
        (db.leads, "status", False),
        (db.leads, "priority", False),
        (db.leads, [("nextFollowUpDate", ASCENDING), ("status", ASCENDING)], False),
        (db.leads, "lastUpdateAt", False),
    ]

    for coll, key, unique in indexes:
        try:
            await coll.create_index(key, unique=unique)
        except Exception:
            pass

    # Compound unique index (with roleType for incentives)
    try:
        await db.promoter_monthly_incentives.create_index(
            [("promoterId", ASCENDING), ("month", DESCENDING), ("roleType", ASCENDING)], unique=True)
    except Exception:
        try:
            await db.promoter_monthly_incentives.create_index(
                [("promoterId", ASCENDING), ("month", DESCENDING)])
        except Exception:
            pass


async def _seed_default_incentive_rules() -> None:
    """Seed default incentive rules if none exist."""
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


async def create_indexes() -> None:
    """Create database indexes for optimized query performance."""
    try:
        logger.info("Creating database indexes...")
        await _cleanup_corrupted_mobile_fields()
        await _migrate_date_fields('submissions')
        await _migrate_date_fields('mobile_audit_tasks')
        await _link_managers_to_stores()
        await _normalize_promoter_status()
        await _create_collection_indexes()
        await _seed_default_incentive_rules()
        logger.info("Database indexes created successfully")
    except Exception as e:
        logger.warning(f"Error creating indexes (may already exist): {e}")


async def close_db_connection() -> None:
    """Close the database connection."""
    logger.info("Closing database connection...")
    client.close()


async def check_db_health() -> bool:
    """Check database connection health."""
    try:
        await client.admin.command('ping')
        return True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return False
