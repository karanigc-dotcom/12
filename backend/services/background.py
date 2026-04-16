"""Background tasks - cleanup, scheduled jobs."""
import logging
import asyncio
from datetime import datetime, timezone, timedelta

from core.database import db
from .notifications import check_deadline_notifications, check_location_ping_reminders, send_push_notification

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


async def daily_attendance_summary_notification() -> None:
    """Send daily attendance summary push notifications at 9:00 AM IST.
    Recipients: admin, power_user, head (all head types).
    Content: Yesterday's attendance numbers + comparison with 7-day avg."""
    IST_OFFSET = timedelta(hours=5, minutes=30)
    TARGET_ROLES = ['admin', 'power_user', 'head', 'head_mobile', 'head_marketing', 'head_accounts']

    while True:
        try:
            ist_now = datetime.now(timezone.utc) + IST_OFFSET
            # Fire at 9:00 AM IST (within 2-minute window)
            if ist_now.hour == 9 and ist_now.minute < 2:
                yesterday = (ist_now - timedelta(days=1)).strftime('%Y-%m-%d')
                seven_days_ago = (ist_now - timedelta(days=7)).strftime('%Y-%m-%d')

                logger.info(f"Generating daily attendance summary for {yesterday}")

                # Total active promoters
                total_promoters = await db.promoters.count_documents(
                    {'status': {'$regex': '^active$', '$options': 'i'}}
                )

                if total_promoters == 0:
                    logger.info("No active promoters — skipping attendance summary")
                    await asyncio.sleep(300)
                    continue

                # Yesterday's attendance
                yesterday_att = await db.promoter_attendance.aggregate([
                    {'$match': {'date': yesterday}},
                    {'$group': {
                        '_id': None,
                        'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                        'weekOff': {'$sum': {'$cond': [{'$eq': ['$weekOff', True]}, 1, 0]}},
                    }}
                ]).to_list(1)
                y_data = yesterday_att[0] if yesterday_att else {'present': 0, 'weekOff': 0}
                y_present = y_data['present']
                y_weekoff = y_data['weekOff']
                y_absent = max(total_promoters - y_present - y_weekoff, 0)
                y_pct = round(y_present / total_promoters * 100) if total_promoters else 0

                # 7-day average attendance
                seven_day_att = await db.promoter_attendance.aggregate([
                    {'$match': {'date': {'$gte': seven_days_ago, '$lte': yesterday}}},
                    {'$group': {
                        '_id': '$date',
                        'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}},
                    }}
                ]).to_list(7)
                avg_7d_pct = 0
                if seven_day_att:
                    total_present_7d = sum(d['present'] for d in seven_day_att)
                    avg_7d_pct = round(total_present_7d / (len(seven_day_att) * total_promoters) * 100) if total_promoters else 0

                # Trend indicator
                trend = ''
                if y_pct > avg_7d_pct:
                    trend = f' (+{y_pct - avg_7d_pct}% vs 7d avg)'
                elif y_pct < avg_7d_pct:
                    trend = f' ({y_pct - avg_7d_pct}% vs 7d avg)'

                # Top 3 absent stores
                top_absent = await db.promoter_attendance.aggregate([
                    {'$match': {'date': yesterday, 'present': False, 'weekOff': {'$ne': True}}},
                    {'$group': {'_id': '$storeName', 'count': {'$sum': 1}}},
                    {'$sort': {'count': -1}},
                    {'$limit': 3}
                ]).to_list(3)
                absent_stores = ', '.join(f"{s['_id']}({s['count']})" for s in top_absent) if top_absent else 'None'

                # Build notification
                title = f'Attendance Summary — {yesterday}'
                body = (
                    f'Present: {y_present}/{total_promoters} ({y_pct}%){trend}\n'
                    f'Absent: {y_absent} | Week Off: {y_weekoff}\n'
                    f'7-day avg: {avg_7d_pct}% | Top absent: {absent_stores}'
                )

                # Get all target users
                target_users = await db.users.find(
                    {'role': {'$in': TARGET_ROLES}},
                    {'_id': 0, 'id': 1, 'email': 1, 'role': 1}
                ).to_list(500)

                sent_count = 0
                for user in target_users:
                    success = await send_push_notification(
                        user_id=user['id'],
                        title=title,
                        body=body,
                        url='/admin/promoter-dashboard'
                    )
                    if success:
                        sent_count += 1

                logger.info(
                    f"Daily attendance summary sent: {sent_count}/{len(target_users)} users. "
                    f"Yesterday: {y_present}/{total_promoters} ({y_pct}%), 7d avg: {avg_7d_pct}%"
                )

                # Also store the summary in DB for history
                await db.attendance_summaries.update_one(
                    {'date': yesterday},
                    {'$set': {
                        'date': yesterday,
                        'totalPromoters': total_promoters,
                        'present': y_present,
                        'absent': y_absent,
                        'weekOff': y_weekoff,
                        'pct': y_pct,
                        'avg7dPct': avg_7d_pct,
                        'topAbsentStores': [{'store': s['_id'], 'count': s['count']} for s in top_absent],
                        'notificationsSent': sent_count,
                        'generatedAt': datetime.now(timezone.utc).isoformat(),
                    }},
                    upsert=True
                )

                # Sleep 5 min to prevent re-trigger
                await asyncio.sleep(300)

        except Exception as e:
            logger.error(f"Daily attendance summary error: {e}")

        await asyncio.sleep(60)


async def start_background_tasks() -> None:
    """Start all background tasks."""
    asyncio.create_task(cleanup_old_photos())
    asyncio.create_task(check_deadline_notifications())
    asyncio.create_task(check_location_ping_reminders())
    asyncio.create_task(daily_sap_sync())
    asyncio.create_task(close_incomplete_audits())
    asyncio.create_task(daily_attendance_summary_notification())
    logger.info(f"Background tasks started: photo cleanup ({PHOTO_RETENTION_DAYS}-day retention), deadline notifications, location ping reminders, SAP daily sync, 9PM audit closure, 9AM attendance summary")
