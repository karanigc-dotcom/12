"""Background tasks - cleanup, scheduled jobs."""
import logging
import asyncio
from datetime import datetime, timezone, timedelta

from core.database import db
from .notifications import check_deadline_notifications, check_location_ping_reminders

logger = logging.getLogger(__name__)

# Photo retention period in days
PHOTO_RETENTION_DAYS = 40


async def cleanup_old_photos():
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


async def start_background_tasks():
    """Start all background tasks."""
    asyncio.create_task(cleanup_old_photos())
    asyncio.create_task(check_deadline_notifications())
    asyncio.create_task(check_location_ping_reminders())
    logger.info(f"Background tasks started: photo cleanup ({PHOTO_RETENTION_DAYS}-day retention), deadline notifications, location ping reminders")
