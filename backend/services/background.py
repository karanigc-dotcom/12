"""Background tasks using APScheduler — replaces polling loops with proper scheduling."""
import logging
import uuid
from datetime import datetime, timezone, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from core.database import db
from core.config import IST_OFFSET
from .notifications import check_deadline_notifications, check_location_ping_reminders, send_push_notification

logger = logging.getLogger(__name__)

PHOTO_RETENTION_DAYS = 14

scheduler = AsyncIOScheduler()


async def cleanup_old_photos() -> None:
    """Remove images from all submissions older than retention period."""
    try:
        cutoff_date = (datetime.now(timezone.utc) - timedelta(days=PHOTO_RETENTION_DAYS)).strftime('%Y-%m-%d')
        logger.info(f"Running photo cleanup for submissions older than {cutoff_date} ({PHOTO_RETENTION_DAYS} days)")

        result = await db.submissions.update_many(
            {'date': {'$lt': cutoff_date}, 'images': {'$exists': True, '$ne': []}},
            {'$set': {'images': [], 'imagesCleanedAt': datetime.now(timezone.utc).isoformat()}}
        )
        if result.modified_count:
            logger.info(f"Cleaned up images from {result.modified_count} regular submissions")

        # Mobile-audit images: keep originals for any audit that still has
        # at least one submission whose verification.status != 'verified' AND
        # whose corresponding failed_audit_resolutions entry is still pending
        # review by admin/head. Otherwise prune images per retention policy.
        unresolved_keys = set()
        async for r in db.failed_audit_resolutions.find(
            {'status': {'$in': ['pending', 'resolution_submitted', 'rejected']}},
            {'_id': 0, 'storeId': 1, 'auditDate': 1, 'mobileId': 1},
        ):
            unresolved_keys.add((r.get('storeId'), r.get('auditDate'), r.get('mobileId')))

        old_audits = await db.mobile_audit_tasks.find(
            {'date': {'$lt': cutoff_date}, 'submittedImages': {'$exists': True, '$ne': []}},
            {'_id': 0, 'id': 1, 'storeId': 1, 'date': 1, 'submittedImages': 1}
        ).to_list(1000)

        audit_cleanup_count = 0
        for audit in old_audits:
            store_id, audit_date = audit.get('storeId'), audit.get('date')
            changed = False
            updated_images = []
            for img in audit.get('submittedImages', []):
                key = (store_id, audit_date, img.get('mobileId'))
                if img.get('imageUrl') and key not in unresolved_keys:
                    img['imageUrl'] = None
                    img['imageCleanedAt'] = datetime.now(timezone.utc).isoformat()
                    audit_cleanup_count += 1
                    changed = True
                updated_images.append(img)
            if changed:
                await db.mobile_audit_tasks.update_one(
                    {'id': audit.get('id')}, {'$set': {'submittedImages': updated_images}}
                )
        if audit_cleanup_count:
            logger.info(f"Cleaned up {audit_cleanup_count} mobile audit images (kept {len(unresolved_keys)} pending-review images)")

        # Failed-audit resolutions: only purge ones whose review lifecycle is
        # complete (approved). Keep `pending`, `resolution_submitted`, `rejected`
        # so admins/heads can still see the original photo while reviewing.
        res_result = await db.failed_audit_resolutions.update_many(
            {
                'createdAt': {'$lt': (datetime.now(timezone.utc) - timedelta(days=PHOTO_RETENTION_DAYS)).isoformat()},
                'status': 'approved',
                '$or': [
                    {'originalImageUrl': {'$exists': True, '$ne': None}},
                    {'resolutionImageUrl': {'$exists': True, '$ne': None}}
                ]
            },
            {'$set': {'originalImageUrl': None, 'resolutionImageUrl': None,
                      'imagesCleanedAt': datetime.now(timezone.utc).isoformat()}}
        )
        if res_result.modified_count:
            logger.info(f"Cleaned up images from {res_result.modified_count} approved failed-audit resolutions")

    except Exception as e:
        logger.error(f"Error during photo cleanup: {e}")


async def daily_sap_sync() -> None:
    """Auto-sync SAP inventory daily at 6:00 AM IST."""
    try:
        logger.info("Running scheduled SAP inventory sync (6:00 AM IST)")
        from services.sap_integration import sync_sap_inventory
        result = await sync_sap_inventory()
        logger.info(f"SAP sync result: {result.get('message', 'done')}")
    except Exception as e:
        logger.error(f"SAP sync failed: {e}")


async def close_incomplete_audits() -> None:
    """At 9 PM IST, move any in-progress/pending audit mobiles to failed resolutions."""
    try:
        ist_now = datetime.now(timezone.utc) + IST_OFFSET
        today = ist_now.strftime('%Y-%m-%d')
        logger.info(f"Running 9 PM audit closure for {today}")

        tasks = await db.mobile_audit_tasks.find(
            {'date': today, 'status': {'$in': ['pending', 'partial']}}, {'_id': 0}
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
    except Exception as e:
        logger.error(f"Audit closure error: {e}")


async def daily_attendance_summary_notification() -> None:
    """Send daily attendance summary push notifications at 9:00 AM IST."""
    TARGET_ROLES = ['admin', 'power_user', 'head', 'head_mobile', 'head_marketing', 'head_accounts']

    try:
        ist_now = datetime.now(timezone.utc) + IST_OFFSET
        yesterday = (ist_now - timedelta(days=1)).strftime('%Y-%m-%d')
        seven_days_ago = (ist_now - timedelta(days=7)).strftime('%Y-%m-%d')

        logger.info(f"Generating daily attendance summary for {yesterday}")

        total_promoters = await db.promoters.count_documents({'status': 'active'})
        if total_promoters == 0:
            logger.info("No active promoters — skipping attendance summary")
            return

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

        seven_day_att = await db.promoter_attendance.aggregate([
            {'$match': {'date': {'$gte': seven_days_ago, '$lte': yesterday}}},
            {'$group': {'_id': '$date',
                        'present': {'$sum': {'$cond': [{'$and': [{'$eq': ['$present', True]}, {'$ne': ['$weekOff', True]}]}, 1, 0]}}}}
        ]).to_list(7)
        avg_7d_pct = 0
        if seven_day_att:
            total_present_7d = sum(d['present'] for d in seven_day_att)
            avg_7d_pct = round(total_present_7d / (len(seven_day_att) * total_promoters) * 100) if total_promoters else 0

        trend = ''
        if y_pct > avg_7d_pct:
            trend = f' (+{y_pct - avg_7d_pct}% vs 7d avg)'
        elif y_pct < avg_7d_pct:
            trend = f' ({y_pct - avg_7d_pct}% vs 7d avg)'

        top_absent = await db.promoter_attendance.aggregate([
            {'$match': {'date': yesterday, 'present': False, 'weekOff': {'$ne': True}}},
            {'$group': {'_id': '$storeName', 'count': {'$sum': 1}}},
            {'$sort': {'count': -1}}, {'$limit': 3}
        ]).to_list(3)
        absent_stores = ', '.join(f"{s['_id']}({s['count']})" for s in top_absent) if top_absent else 'None'

        title = f'Attendance Summary \u2014 {yesterday}'
        body = (
            f'Present: {y_present}/{total_promoters} ({y_pct}%){trend}\n'
            f'Absent: {y_absent} | Week Off: {y_weekoff}\n'
            f'7-day avg: {avg_7d_pct}% | Top absent: {absent_stores}'
        )

        target_users = await db.users.find(
            {'role': {'$in': TARGET_ROLES}}, {'_id': 0, 'id': 1, 'email': 1, 'role': 1}
        ).to_list(500)

        sent_count = 0
        for user in target_users:
            success = await send_push_notification(user_id=user['id'], title=title, body=body, url='/admin/promoter-dashboard')
            if success:
                sent_count += 1

        logger.info(f"Daily attendance summary sent: {sent_count}/{len(target_users)} users. Yesterday: {y_present}/{total_promoters} ({y_pct}%), 7d avg: {avg_7d_pct}%")

        await db.attendance_summaries.update_one(
            {'date': yesterday},
            {'$set': {
                'date': yesterday, 'totalPromoters': total_promoters,
                'present': y_present, 'absent': y_absent, 'weekOff': y_weekoff,
                'pct': y_pct, 'avg7dPct': avg_7d_pct,
                'topAbsentStores': [{'store': s['_id'], 'count': s['count']} for s in top_absent],
                'notificationsSent': sent_count,
                'generatedAt': datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True
        )
    except Exception as e:
        logger.error(f"Daily attendance summary error: {e}")


async def start_background_tasks() -> None:
    """Start all background tasks using APScheduler with cron triggers."""
    # Photo cleanup — daily at 2:00 AM UTC (7:30 AM IST)
    scheduler.add_job(cleanup_old_photos, CronTrigger(hour=2, minute=0), id='photo_cleanup', replace_existing=True)

    # Deadline notification checks — every 5 minutes
    scheduler.add_job(check_deadline_notifications, IntervalTrigger(minutes=5), id='deadline_notifications', replace_existing=True)

    async def _tier2_escalation_job():
        try:
            from .telegram_alerts import run_tier2_escalations
            await run_tier2_escalations()
        except Exception as e:
            logger.exception('tier2 escalation job error: %s', e)

    scheduler.add_job(_tier2_escalation_job, IntervalTrigger(minutes=5), id='telegram_tier2_escalations', replace_existing=True)

    # Mobile audit incomplete-by-6PM IST check — daily at 12:30 UTC (18:00 IST)
    async def _audit_6pm_job():
        try:
            from .telegram_alerts import run_mobile_audit_6pm_check
            await run_mobile_audit_6pm_check()
        except Exception as e:
            logger.exception('mobile audit 6PM job error: %s', e)

    scheduler.add_job(_audit_6pm_job, CronTrigger(hour=12, minute=30), id='mobile_audit_6pm', replace_existing=True)

    # Location ping reminders — every 5 minutes
    scheduler.add_job(check_location_ping_reminders, IntervalTrigger(minutes=5), id='location_pings', replace_existing=True)

    # SAP sync — daily at 00:30 UTC (6:00 AM IST)
    scheduler.add_job(daily_sap_sync, CronTrigger(hour=0, minute=30), id='sap_sync', replace_existing=True)

    # 9 PM IST audit closure — daily at 15:30 UTC (9:00 PM IST)
    scheduler.add_job(close_incomplete_audits, CronTrigger(hour=15, minute=30), id='audit_closure', replace_existing=True)

    # 9 AM IST attendance summary — daily at 03:30 UTC (9:00 AM IST)
    scheduler.add_job(daily_attendance_summary_notification, CronTrigger(hour=3, minute=30), id='attendance_summary', replace_existing=True)

    # Weekly Promoter Payout Digest — every Monday at 04:00 UTC (09:30 AM IST)
    async def _weekly_payout_digest_job():
        try:
            from .promoter_payout_digest import send_weekly_digest_to_all
            result = await send_weekly_digest_to_all()
            logger.info('[PAYOUT-DIGEST] weekly run: %s', result)
        except Exception as e:
            logger.exception('weekly payout digest job error: %s', e)

    scheduler.add_job(
        _weekly_payout_digest_job,
        CronTrigger(day_of_week='mon', hour=4, minute=0),
        id='weekly_payout_digest', replace_existing=True,
    )

    scheduler.start()

    logger.info(
        f"APScheduler started with {len(scheduler.get_jobs())} jobs: "
        f"photo cleanup ({PHOTO_RETENTION_DAYS}-day retention), deadline notifications, "
        f"location ping reminders, SAP daily sync, 9PM audit closure, 9AM attendance summary, "
        f"Telegram tier-2 escalations"
    )
