"""Push notification services."""
import logging
from datetime import datetime, timezone, timedelta
from pywebpush import webpush, WebPushException
import json
import asyncio

from core.config import VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_CLAIMS_EMAIL, IST_OFFSET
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
        status = e.response.status_code if e.response else 0
        if status in (404, 410):
            await db.push_subscriptions.delete_one({'userId': user_id})
            logger.info(f"Removed expired/invalid push subscription for user {user_id} (HTTP {status})")
        else:
            logger.error(f"Push notification failed for user {user_id}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error sending push notification: {e}")
        return False


async def check_deadline_notifications():
    """Check for upcoming task deadlines and send reminders (called by scheduler).

    Sends both web-push (existing) and Telegram (new) reminders. Also triggers
    overdue escalations via Telegram once a task is past its deadline by the
    admin-configured `escalationDelayMinutes`.

    NOTE: Task deadlines (`deadlineTime` "HH:MM") are admin-entered in IST.
    We convert "now" to IST before computing the deadline so the comparison
    is timezone-correct, then convert back to UTC for the diff math.
    """
    try:
        from services.telegram import get_settings as tg_settings
        from services import telegram_alerts
        settings = await tg_settings()

        now = datetime.now(timezone.utc)
        ist_now = now + IST_OFFSET  # naive IST clock
        today = ist_now.strftime('%Y-%m-%d')

        tasks_with_deadlines = await db.task_templates.find(
            {'hasDeadline': True, 'deadlineTime': {'$exists': True}},
            {'_id': 0}
        ).to_list(100)

        # Build map: manager_role -> list of managers
        all_managers = await db.users.find(
            {'role': {'$in': ['manager', 'manager_mobile', 'manager_accounts']}},
            {'_id': 0}
        ).to_list(2000)

        for task in tasks_with_deadlines:
            deadline_time_str = task.get('deadlineTime', '23:59')
            task_role = task.get('assignedManagerType', 'manager')
            try:
                deadline_hour, deadline_minute = map(int, deadline_time_str.split(':'))
                # Build the deadline in IST, then strip back to UTC for diff math
                ist_deadline = ist_now.replace(hour=deadline_hour, minute=deadline_minute, second=0, microsecond=0)
                deadline_utc = ist_deadline - IST_OFFSET
                time_until_deadline = (deadline_utc - now).total_seconds() / 60

                # Managers eligible for THIS task (filtered by role)
                eligible = [m for m in all_managers if m.get('role') == task_role]

                # 1) Reminder window — fire when within ±5 min of admin-configured lead
                lead = settings['reminderLeadMinutes']
                if (lead - 5) <= time_until_deadline <= (lead + 5):
                    for manager in eligible:
                        if not manager.get('storeId'):
                            continue
                        # Match by storeId — a task is "done" for a store the
                        # moment ANY manager (regardless of role) submits it.
                        # The previous check on `storeManagerId` failed when
                        # the submitter and the alert-target user had
                        # different roles at the same store (common when a
                        # store has both `manager` and `manager_mobile`
                        # users), causing duplicate alerts to fire even
                        # after the task was submitted/approved.
                        existing = await db.submissions.find_one({
                            'storeId': manager['storeId'],
                            'taskTemplateId': task['id'],
                            'date': today,
                        })
                        if existing:
                            continue
                        # Web push (existing)
                        await send_push_notification(
                            user_id=manager['id'],
                            title='Task Deadline Reminder',
                            body=f"'{task['title']}' is due in {lead} minutes!",
                            url='/manager',
                        )
                        # Telegram (new — same scope, parallel channel)
                        await telegram_alerts.notify_reminder(
                            task['id'], manager['storeId'], task_role, lead,
                        )

                # 2) Overdue + escalation — after deadline + escalationDelayMinutes
                escalation_delay = settings['escalationDelayMinutes']
                if -escalation_delay - 5 <= time_until_deadline <= -escalation_delay + 5:
                    for manager in eligible:
                        if not manager.get('storeId'):
                            continue
                        # Same store-level check as above — see note.
                        existing = await db.submissions.find_one({
                            'storeId': manager['storeId'],
                            'taskTemplateId': task['id'],
                            'date': today,
                        })
                        if existing:
                            continue
                        await telegram_alerts.notify_overdue_and_escalate(
                            task['id'], manager['storeId'], task_role,
                        )

            except ValueError as e:
                logger.error(f"Invalid deadline time format for task {task['id']}: {e}")

    except Exception as e:
        logger.exception(f"Error in deadline notification check: {e}")


# IST offset and tracking slots (must match routes/location.py)

_TRACKING_SLOTS = [
    '10:30', '11:30', '12:30', '13:30', '14:30', '15:30',
    '16:30', '17:30', '18:30', '19:30', '20:30', '21:30',
]


async def check_location_ping_reminders():
    """Send push notifications to managers who missed a location ping slot (called by scheduler)."""
    try:
        ist_now = datetime.now(timezone.utc) + IST_OFFSET
        ist_h, ist_m = ist_now.hour, ist_now.minute
        today_ist = ist_now.strftime('%Y-%m-%d')

        for slot in _TRACKING_SLOTS:
            sh, sm = map(int, slot.split(':'))
            minutes_past = (ist_h * 60 + ist_m) - (sh * 60 + sm)
            if minutes_past < 5 or minutes_past > 6:
                continue

            logger.info(f"Checking missed pings for slot {slot} IST ({minutes_past} min past)")

            managers = await db.users.find(
                {'role': 'manager', 'storeId': {'$exists': True, '$ne': None}},
                {'_id': 0}
            ).to_list(500)

            for mgr in managers:
                ping = await db.location_pings.find_one(
                    {'managerId': mgr['id'], 'date': today_ist, f'slots.{slot}': {'$exists': True}},
                    {'_id': 0}
                )
                if ping:
                    continue

                await send_push_notification(
                    user_id=mgr['id'],
                    title='Location Check Required',
                    body=f'Your {slot} IST location check was missed. Please open the app now.',
                    url='/manager'
                )
                logger.info(f"Sent missed-ping reminder to {mgr['email']} for slot {slot}")

    except Exception as e:
        logger.error(f"Error in location ping reminder check: {e}")
