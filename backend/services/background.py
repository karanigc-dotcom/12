"""Background tasks - cleanup, scheduled jobs."""
import logging
import asyncio
from datetime import datetime, timezone, timedelta

from core.database import db
from .notifications import check_deadline_notifications

logger = logging.getLogger(__name__)


async def cleanup_old_photos():
    """Remove images from submissions older than 30 days."""
    while True:
        try:
            cutoff_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
            
            old_submissions = await db.submissions.find(
                {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}}
            ).to_list(1000)
            
            if old_submissions:
                result = await db.submissions.update_many(
                    {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}},
                    {'$set': {'images': [], 'imagesCleanedAt': datetime.now(timezone.utc).isoformat()}}
                )
                logger.info(f"Cleaned up images from {result.modified_count} submissions older than 30 days")
            
        except Exception as e:
            logger.error(f"Error during photo cleanup: {e}")
        
        # Run cleanup once per day (86400 seconds)
        await asyncio.sleep(86400)


async def start_background_tasks():
    """Start all background tasks."""
    asyncio.create_task(cleanup_old_photos())
    asyncio.create_task(check_deadline_notifications())
    logger.info("Background tasks started: photo cleanup, deadline notifications")
