"""Background tasks - cleanup, scheduled jobs."""
import logging
import asyncio
from datetime import datetime, timezone, timedelta

from core.database import db
from .notifications import check_deadline_notifications, check_location_ping_reminders

logger = logging.getLogger(__name__)

# Photo retention period in days
PHOTO_RETENTION_DAYS = 14


async def cleanup_old_photos() -> None:
    """Remove images from all submissions older than 40 days."""
    while True:
        try:
            cutoff_date = (datetime.now(timezone.utc) - timedelta(days=PHOTO_RETENTION_DAYS)).strftime('%Y-%m-%d')
            logger.info(f"Running photo cleanup for submissions older than {cutoff_date} ({PHOTO_RETENTION_DAYS} days)")
            
            # 1. Clean up regular task submissions
            old_submissions = await db.submissions.find(
                {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}}
            ).to_list(1000)
            
            if old_submissions:
                result = await db.submissions.update_many(
                    {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}},
                    {'$set': {'images': [], 'imagesCleanedAt': datetime.now(timezone.utc).isoformat()}}
                )
                logger.info(f"Cleaned up images from {result.modified_count} regular submissions older than {PHOTO_RETENTION_DAYS} days")
            
            # 2. Clean up mobile audit submissions (submittedImages array)
            old_audits = await db.mobile_audit_tasks.find(
                {'date': {'$lt': cutoff_date}, 'submittedImages': {'$exists': True, '$ne': []}}
            ).to_list(1000)
            
            audit_cleanup_count = 0
            for audit in old_audits:
                # Set all imageUrl fields to null in submittedImages array
                updated_images = []
                for img in audit.get('submittedImages', []):
                    if img.get('imageUrl'):
                        img['imageUrl'] = None
                        img['imageCleanedAt'] = datetime.now(timezone.utc).isoformat()
                        audit_cleanup_count += 1
                    updated_images.append(img)
                
                await db.mobile_audit_tasks.update_one(
                    {'id': audit.get('id')},
                    {'$set': {'submittedImages': updated_images}}
                )
            
            if audit_cleanup_count > 0:
                logger.info(f"Cleaned up {audit_cleanup_count} mobile audit images older than {PHOTO_RETENTION_DAYS} days")
            
            # 3. Clean up failed audit resolution images
            old_resolutions = await db.failed_audit_resolutions.find(
                {
                    'createdAt': {'$lt': (datetime.now(timezone.utc) - timedelta(days=PHOTO_RETENTION_DAYS)).isoformat()},
                    '$or': [
                        {'originalImageUrl': {'$exists': True, '$ne': None}},
                        {'resolutionImageUrl': {'$exists': True, '$ne': None}}
                    ]
                }
            ).to_list(1000)
            
            if old_resolutions:
                result = await db.failed_audit_resolutions.update_many(
                    {
                        'createdAt': {'$lt': (datetime.now(timezone.utc) - timedelta(days=PHOTO_RETENTION_DAYS)).isoformat()},
                        '$or': [
                            {'originalImageUrl': {'$exists': True, '$ne': None}},
                            {'resolutionImageUrl': {'$exists': True, '$ne': None}}
                        ]
                    },
                    {
                        '$set': {
                            'originalImageUrl': None,
                            'resolutionImageUrl': None,
                            'imagesCleanedAt': datetime.now(timezone.utc).isoformat()
                        }
                    }
                )
                logger.info(f"Cleaned up images from {result.modified_count} failed audit resolutions older than {PHOTO_RETENTION_DAYS} days")
            
        except Exception as e:
            logger.error(f"Error during photo cleanup: {e}")
        
        # Run cleanup once per day (86400 seconds)
        await asyncio.sleep(86400)


async def daily_sap_sync() -> None:
    """Auto-sync SAP inventory daily at 6:00 AM IST (00:30 UTC)."""
    from datetime import timedelta as td
    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            ist_now = now_utc + td(hours=5, minutes=30)
            # Target: 6:00 AM IST
            if ist_now.hour == 6 and ist_now.minute < 2:
                logger.info("Running scheduled SAP inventory sync (6:00 AM IST)")
                try:
                    from services.sap_integration import sync_sap_inventory
                    result = await sync_sap_inventory()
                    logger.info(f"SAP sync result: {result.get('message', 'done')}")
                except Exception as e:
                    logger.error(f"SAP sync failed: {e}")
                # Sleep 5 min to avoid re-trigger
                await asyncio.sleep(300)
        except Exception as e:
            logger.error(f"SAP sync scheduler error: {e}")
        await asyncio.sleep(60)


async def close_incomplete_audits() -> None:
    """At 9 PM IST daily, move any in-progress/pending audit mobiles to failed resolutions."""
    import uuid
    while True:
        try:
            ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
            if ist_now.hour == 21 and ist_now.minute < 2:
                today = ist_now.strftime('%Y-%m-%d')
                logger.info(f"Running 9 PM audit closure for {today}")

                tasks = await db.mobile_audit_tasks.find(
                    {'date': today, 'status': {'$in': ['pending', 'partial']}},
                    {'_id': 0}
                ).to_list(500)

                created = 0
                for task in tasks:
                    submitted_ids = {img.get('mobileId') for img in task.get('submittedImages', [])}

                    for mobile in task.get('assignedMobiles', []):
                        if mobile['id'] in submitted_ids:
                            continue

                        existing = await db.failed_audit_resolutions.find_one({
                            'auditTaskId': task.get('id'), 'mobileId': mobile['id'],
                        })
                        if existing:
                            continue

                        store = await db.stores.find_one({'storeId': task['storeId']}, {'_id': 0})
                        store_name = store.get('name', '') if store else ''
                        head_id = store.get('retailHeadId', '') if store else ''
                        head_email = ''
                        if head_id:
                            hu = await db.users.find_one({'id': head_id}, {'_id': 0, 'email': 1})
                            head_email = hu.get('email', '') if hu else ''
                        manager = await db.users.find_one({'role': 'manager', 'storeId': task['storeId']}, {'_id': 0})

                        await db.failed_audit_resolutions.insert_one({
                            'id': str(uuid.uuid4()),
                            'auditTaskId': task.get('id', ''),
                            'auditDate': today,
                            'storeId': task['storeId'],
                            'storeName': store_name,
                            'mobileId': mobile['id'],
                            'modelName': mobile.get('modelName', 'Unknown'),
                            'expectedSerial': mobile.get('serialNumber', ''),
                            'originalImageUrl': None,
                            'originalSubmittedAt': None,
                            'foundSerials': [],
                            'aiConfidence': 0,
                            'aiMessage': 'Not submitted by 9 PM deadline',
                            'managerId': manager.get('id', '') if manager else '',
                            'managerEmail': manager.get('email', '') if manager else '',
                            'retailHeadId': head_id,
                            'retailHeadEmail': head_email,
                            'status': 'pending',
                            'reason': 'not_submitted_by_deadline',
                            'createdAt': datetime.now(timezone.utc).isoformat(),
                            'updatedAt': datetime.now(timezone.utc).isoformat(),
                        })
                        created += 1

                logger.info(f"9 PM audit closure: {created} failed resolutions created")
                await asyncio.sleep(300)
        except Exception as e:
            logger.error(f"Audit closure error: {e}")
        await asyncio.sleep(60)


async def start_background_tasks() -> None:
    """Start all background tasks."""
    asyncio.create_task(cleanup_old_photos())
    asyncio.create_task(check_deadline_notifications())
    asyncio.create_task(check_location_ping_reminders())
    asyncio.create_task(daily_sap_sync())
    asyncio.create_task(close_incomplete_audits())
    logger.info(f"Background tasks started: photo cleanup ({PHOTO_RETENTION_DAYS}-day retention), deadline notifications, location ping reminders, SAP daily sync, 9PM audit closure")
