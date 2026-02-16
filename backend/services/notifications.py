"""Push notification services."""
import logging
from datetime import datetime, timezone, timedelta
from pywebpush import webpush, WebPushException
import json
import asyncio

from core.config import VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_CLAIMS_EMAIL
from core.database import db

logger = logging.getLogger(__name__)


async def send_push_notification(user_id: str, title: str, body: str, url: str = '/'):
    """Send push notification to a specific user."""
    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        logger.warning("VAPID keys not configured, skipping push notification")
        return False
    
    subscription = await db.push_subscriptions.find_one({'userId': user_id})
    if not subscription:
        logger.info(f"No push subscription found for user {user_id}")
        return False
    
    try:
        payload = json.dumps({
            'title': title,
            'body': body,
            'url': url,
            'timestamp': datetime.now(timezone.utc).isoformat()
        })
        
        webpush(
            subscription_info=subscription['subscription'],
            data=payload,
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims={'sub': f'mailto:{VAPID_CLAIMS_EMAIL}'}
        )
        logger.info(f"Push notification sent to user {user_id}")
        return True
    except WebPushException as e:
        logger.error(f"Push notification failed for user {user_id}: {e}")
        if e.response and e.response.status_code == 410:
            await db.push_subscriptions.delete_one({'userId': user_id})
            logger.info(f"Removed invalid subscription for user {user_id}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error sending push notification: {e}")
        return False


async def check_deadline_notifications():
    """Check for upcoming task deadlines and send reminders."""
    while True:
        try:
            now = datetime.now(timezone.utc)
            today = now.strftime('%Y-%m-%d')
            
            tasks_with_deadlines = await db.task_templates.find(
                {'hasDeadline': True, 'deadlineTime': {'$exists': True}},
                {'_id': 0}
            ).to_list(100)
            
            managers = await db.users.find(
                {'role': 'manager'},
                {'_id': 0}
            ).to_list(500)
            
            for task in tasks_with_deadlines:
                deadline_time_str = task.get('deadlineTime', '23:59')
                try:
                    deadline_hour, deadline_minute = map(int, deadline_time_str.split(':'))
                    deadline = now.replace(hour=deadline_hour, minute=deadline_minute, second=0, microsecond=0)
                    
                    time_until_deadline = (deadline - now).total_seconds() / 60
                    
                    if 25 <= time_until_deadline <= 35:
                        for manager in managers:
                            existing_submission = await db.submissions.find_one({
                                'storeManagerId': manager['id'],
                                'taskTemplateId': task['id'],
                                'date': today
                            })
                            
                            if not existing_submission:
                                await send_push_notification(
                                    user_id=manager['id'],
                                    title='Task Deadline Reminder',
                                    body=f"'{task['title']}' is due in 30 minutes!",
                                    url='/manager'
                                )
                                logger.info(f"Sent deadline reminder to {manager['email']} for task {task['title']}")
                
                except ValueError as e:
                    logger.error(f"Invalid deadline time format for task {task['id']}: {e}")
            
        except Exception as e:
            logger.error(f"Error in deadline notification check: {e}")
        
        await asyncio.sleep(60)


# IST offset and tracking slots (must match routes/location.py)
_IST_OFFSET = timedelta(hours=5, minutes=30)
_TRACKING_SLOTS = [
    '10:30', '11:30', '12:30', '13:30', '14:30', '15:30',
    '16:30', '17:30', '18:30', '19:30', '20:30', '21:30',
]


async def check_location_ping_reminders():
    """Send push notifications to managers who missed a location ping slot.
    Runs every minute. Fires a reminder 5-15 min after each slot for managers
    who have no ping recorded for that slot today."""
    while True:
        try:
            ist_now = datetime.now(timezone.utc) + _IST_OFFSET
            ist_h, ist_m = ist_now.hour, ist_now.minute
            today_ist = ist_now.strftime('%Y-%m-%d')

            for slot in _TRACKING_SLOTS:
                sh, sm = map(int, slot.split(':'))
                minutes_past = (ist_h * 60 + ist_m) - (sh * 60 + sm)
                # Fire once in the 5-6 min window after the slot
                if minutes_past < 5 or minutes_past > 6:
                    continue

                logger.info(f"Checking missed pings for slot {slot} IST ({minutes_past} min past)")

                managers = await db.users.find(
                    {'role': 'manager', 'storeId': {'$exists': True, '$ne': None}},
                    {'_id': 0}
                ).to_list(500)

                for mgr in managers:
                    # Check if this manager already has a ping for this slot today
                    ping = await db.location_pings.find_one(
                        {'managerId': mgr['id'], 'date': today_ist, f'slots.{slot}': {'$exists': True}},
                        {'_id': 0}
                    )
                    if ping:
                        continue  # Already pinged

                    await send_push_notification(
                        user_id=mgr['id'],
                        title='Location Check Required',
                        body=f'Your {slot} IST location check was missed. Please open the app now.',
                        url='/manager'
                    )
                    logger.info(f"Sent missed-ping reminder to {mgr['email']} for slot {slot}")

        except Exception as e:
            logger.error(f"Error in location ping reminder check: {e}")

        await asyncio.sleep(60)
