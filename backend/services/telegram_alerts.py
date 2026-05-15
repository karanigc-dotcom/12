"""Alert builders — bridges existing task / audit / escalation triggers to the
Telegram notification service.

This module contains NO business logic that conflicts with the existing system.
It only:
  1. Builds nicely-formatted HTML messages from existing DB docs (tasks, submissions, etc.)
  2. Determines escalation recipients by reading the store hierarchy fields that
     already exist on `db.stores` (retailHeadId, retailHeadMobileId, accountsHeadId, ...)
  3. Delegates the actual delivery to `services.telegram`.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.config import IST_OFFSET
from core.database import db
from services import telegram as tg

logger = logging.getLogger(__name__)


# Manager role -> head field on the store doc that owns escalation
MANAGER_HEAD_FIELD = {
    'manager':         'retailHeadId',
    'manager_mobile':  'retailHeadMobileId',
    'manager_accounts': 'accountsHeadId',
}


# ─── Recipients ───────────────────────────────────────────────────────────

async def get_escalation_recipients(store_id: str, manager_role: str) -> dict:
    """Return {'manager_id': str|None, 'head_id': str|None, 'admin_ids': list[str]}
    for a given store + manager role. Used to decide who gets each alert tier.
    """
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not store:
        return {'manager_id': None, 'head_id': None, 'admin_ids': []}

    head_field = MANAGER_HEAD_FIELD.get(manager_role, 'retailHeadId')
    head_id = store.get(head_field)

    # Find the manager user of this role at this store
    mgr = await db.users.find_one(
        {'storeId': store_id, 'role': manager_role}, {'_id': 0, 'id': 1}
    )

    # Admins to escalate to (level 3)
    admins = await db.users.find({'role': 'admin'}, {'_id': 0, 'id': 1}).to_list(20)

    return {
        'manager_id': (mgr or {}).get('id'),
        'head_id': head_id,
        'admin_ids': [a['id'] for a in admins],
    }


# ─── Message builders (HTML, parse_mode='HTML') ───────────────────────────

def _fmt_ist(iso_or_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_or_str.replace('Z', '+00:00'))
        return (dt.astimezone(timezone.utc) + IST_OFFSET).strftime('%d %b %Y %H:%M IST')
    except (ValueError, AttributeError):
        return iso_or_str or '—'


def _task_block(task: dict, store: dict, status: str = '') -> str:
    deadline = task.get('deadlineTime') or '—'
    return (
        f"<b>Task:</b> {task.get('title', '?')}\n"
        f"<b>Store:</b> {store.get('name', store.get('storeId', '?'))}\n"
        f"<b>Deadline:</b> {deadline}\n"
        f"<b>Status:</b> {status or 'Pending'}"
    )


async def build_task_assigned(task_id: str, store_id: str) -> str | None:
    task = await db.task_templates.find_one({'id': task_id}, {'_id': 0})
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not task or not store:
        return None
    return (
        "📝 <b>New task assigned</b>\n\n"
        + _task_block(task, store, status='Assigned')
    )


async def build_reminder(task_id: str, store_id: str, minutes_remaining: int) -> str | None:
    task = await db.task_templates.find_one({'id': task_id}, {'_id': 0})
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not task or not store:
        return None
    return (
        "⏰ <b>Reminder</b>\n"
        f"Task is due in <b>{minutes_remaining} minutes</b>.\n\n"
        + _task_block(task, store, status='Pending')
    )


async def build_overdue(task_id: str, store_id: str, escalated_to: str = '') -> str | None:
    task = await db.task_templates.find_one({'id': task_id}, {'_id': 0})
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not task or not store:
        return None
    suffix = f"\n\n<b>Escalated To:</b> {escalated_to}" if escalated_to else ''
    return (
        "⚠️ <b>Overdue Task Alert</b>\n\n"
        + _task_block(task, store, status='Pending')
        + suffix
    )


async def build_completed(task_id: str, store_id: str, submitted_by: str) -> str | None:
    task = await db.task_templates.find_one({'id': task_id}, {'_id': 0})
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not task or not store:
        return None
    return (
        "✅ <b>Task Completed</b>\n\n"
        + _task_block(task, store, status='Submitted')
        + f"\n<b>By:</b> {submitted_by}"
    )


# ─── High-level send helpers (used from existing scheduler + routes) ──────

async def notify_task_assigned(task_id: str, store_id: str, manager_role: str) -> int:
    """Notify the assigned manager when a new task is created or assigned."""
    rec = await get_escalation_recipients(store_id, manager_role)
    if not rec['manager_id']:
        return 0
    msg = await build_task_assigned(task_id, store_id)
    if not msg:
        return 0
    delivered = await tg.send_to_user(
        rec['manager_id'], msg,
        severity=tg.SEV_INFO,
        dedupe_key=f'task_assigned:{task_id}:{store_id}',
    )
    return int(delivered)


async def notify_reminder(task_id: str, store_id: str, manager_role: str,
                          minutes_remaining: int) -> int:
    rec = await get_escalation_recipients(store_id, manager_role)
    if not rec['manager_id']:
        return 0
    msg = await build_reminder(task_id, store_id, minutes_remaining)
    if not msg:
        return 0
    delivered = await tg.send_to_user(
        rec['manager_id'], msg,
        severity=tg.SEV_WARN,
        dedupe_key=f'task_reminder:{task_id}:{store_id}',
    )
    return int(delivered)


async def notify_overdue_and_escalate(task_id: str, store_id: str, manager_role: str) -> dict:
    """Send overdue alert to manager + escalate to reporting head with an
    inline 'Acknowledge' button. Persist escalation state so the scheduler can
    auto-bump to Tier 2 (admins + power retailers) if not acked in time.
    """
    rec = await get_escalation_recipients(store_id, manager_role)

    # Look up head's email for the "Escalated To" line
    head_label = ''
    head_email = ''
    if rec['head_id']:
        head_user = await db.users.find_one({'id': rec['head_id']}, {'_id': 0, 'email': 1, 'role': 1})
        if head_user:
            head_email = head_user['email']
            head_label = f"{head_email} ({head_user.get('role','')})"

    msg = await build_overdue(task_id, store_id, escalated_to=head_label)
    if not msg:
        return {'manager': 0, 'head': 0, 'escalationId': None}

    today = (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m-%d')
    sent_to_mgr = 0
    sent_to_head = 0

    # Manager — no inline button (just notification, they should submit instead)
    if rec['manager_id']:
        sent_to_mgr = int(await tg.send_to_user(
            rec['manager_id'], msg,
            severity=tg.SEV_CRITICAL,
            dedupe_key=f'overdue_mgr:{task_id}:{store_id}:{today}',
        ))

    # Head — with inline Acknowledge button + persisted escalation record
    escalation_id = None
    if rec['head_id']:
        # Idempotent — reuse existing escalation if one exists for this task+store+today
        existing = await db.telegram_escalations.find_one(
            {'taskId': task_id, 'storeId': store_id, 'date': today},
            {'_id': 0, 'id': 1},
        )
        if existing:
            escalation_id = existing['id']
        else:
            escalation_id = str(uuid.uuid4())
            await db.telegram_escalations.insert_one({
                'id': escalation_id,
                'taskId': task_id,
                'storeId': store_id,
                'managerRole': manager_role,
                'managerId': rec['manager_id'],
                'headId': rec['head_id'],
                'headEmail': head_email,
                'date': today,
                'tier1SentAt': datetime.now(timezone.utc).isoformat(),
                'tier1AckAt': None,
                'tier2SentAt': None,
                'tier2AckAt': None,
                'resolved': False,
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })

        reply_markup = {
            'inline_keyboard': [[
                {'text': '✓ Acknowledge', 'callback_data': f'ack:{escalation_id}'},
            ]]
        }
        sent_to_head = int(await tg.send_to_user(
            rec['head_id'], msg,
            severity=tg.SEV_CRITICAL,
            dedupe_key=f'overdue_head:{task_id}:{store_id}:{today}',
            reply_markup=reply_markup,
        ))

    return {'manager': sent_to_mgr, 'head': sent_to_head, 'escalationId': escalation_id}


async def run_tier2_escalations() -> dict:
    """Find every Tier-1 escalation that wasn't acknowledged within the admin-
    configured `tier2EscalationDelayMinutes` and bump it to admins + power
    retailers (power_user role whose `assignedRetailHeads` covers the head).

    Idempotent: each escalation only triggers Tier 2 once.
    Called every 5 minutes by the scheduler.
    """
    settings = await tg.get_settings()
    if not settings['enabled']:
        return {'checked': 0, 'tier2_fired': 0}

    delay_min = settings['tier2EscalationDelayMinutes']
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=delay_min)).isoformat()

    candidates = await db.telegram_escalations.find({
        'tier1AckAt': None, 'tier2SentAt': None, 'resolved': False,
        'tier1SentAt': {'$lte': cutoff},
    }, {'_id': 0}).to_list(200)

    fired = 0
    for esc in candidates:
        # If the underlying task got submitted in the meantime, mark resolved
        submitted = await db.submissions.find_one({
            'taskTemplateId': esc['taskId'], 'storeId': esc['storeId'], 'date': esc['date'],
        }, {'_id': 1})
        if submitted:
            await db.telegram_escalations.update_one(
                {'id': esc['id']},
                {'$set': {'resolved': True, 'resolvedAt': datetime.now(timezone.utc).isoformat(),
                          'resolutionReason': 'submitted'}},
            )
            continue

        # Determine power retailers responsible for this head
        power_users = await db.users.find(
            {'role': 'power_user', 'assignedRetailHeads': esc['headId']},
            {'_id': 0, 'id': 1},
        ).to_list(50)

        # All admins
        admins = await db.users.find({'role': 'admin'}, {'_id': 0, 'id': 1}).to_list(50)

        recipient_ids = list({u['id'] for u in admins + power_users})
        if not recipient_ids:
            continue

        # Compose Tier-2 message
        task = await db.task_templates.find_one({'id': esc['taskId']}, {'_id': 0})
        store = await db.stores.find_one({'storeId': esc['storeId']}, {'_id': 0})
        if not task or not store:
            continue
        msg = (
            "🚨 <b>TIER-2 ESCALATION</b>\n"
            f"<i>Reporting head did not acknowledge within {delay_min} min.</i>\n\n"
            + _task_block(task, store, status='Still Pending')
            + f"\n<b>Head Notified:</b> {esc.get('headEmail') or '—'}"
        )

        delivered = 0
        for uid in recipient_ids:
            ok = await tg.send_to_user(
                uid, msg,
                severity=tg.SEV_CRITICAL,
                dedupe_key=f'tier2:{esc["id"]}:{uid}',
            )
            if ok:
                delivered += 1

        await db.telegram_escalations.update_one(
            {'id': esc['id']},
            {'$set': {
                'tier2SentAt': datetime.now(timezone.utc).isoformat(),
                'tier2DeliveredCount': delivered,
                'tier2RecipientIds': recipient_ids,
            }},
        )
        fired += 1

    return {'checked': len(candidates), 'tier2_fired': fired}


async def ack_escalation(escalation_id: str, by_chat_id: str) -> Optional[dict]:
    """Mark a Tier-1 escalation as acknowledged. Returns the escalation doc
    or None if not found. Idempotent.
    """
    now = datetime.now(timezone.utc).isoformat()
    result = await db.telegram_escalations.find_one_and_update(
        {'id': escalation_id, 'tier1AckAt': None},
        {'$set': {'tier1AckAt': now, 'tier1AckChatId': by_chat_id}},
        return_document=True,
    )
    if result:
        result.pop('_id', None)
    return result


async def notify_task_completed(task_id: str, store_id: str, manager_role: str,
                                submitted_by_email: str) -> int:
    """Notify the head/reviewer that a task was submitted."""
    rec = await get_escalation_recipients(store_id, manager_role)
    if not rec['head_id']:
        return 0
    msg = await build_completed(task_id, store_id, submitted_by_email)
    if not msg:
        return 0
    delivered = await tg.send_to_user(
        rec['head_id'], msg,
        severity=tg.SEV_INFO,
        dedupe_key=f'task_completed:{task_id}:{store_id}',
    )
    return int(delivered)



# ─── Mobile Audit alerts — dual-tier, fires Tier-1 + Tier-2 together ──────

def _audit_block(store: dict, status_text: str, extra: str = '') -> str:
    name = store.get('name') or store.get('storeId') or '?'
    suffix = f"\n{extra}" if extra else ''
    return (
        f"<b>Store:</b> {name}\n"
        f"<b>Audit Status:</b> {status_text}{suffix}"
    )


async def notify_mobile_audit_alert(
    store_id: str, status_text: str, severity_label: str,
    dedupe_suffix: str, extra: str = '',
) -> dict:
    """Fire BOTH Tier-1 (manager + retail head) AND Tier-2 (all admins + power
    retailers for this head) immediately — no waiting, no acknowledge step.

    Used for mobile-audit failures and 6 PM IST incomplete-audit alerts where
    the business need is "everyone responsible knows within seconds".

    Idempotent per `dedupe_suffix` (24h window inside services.telegram).
    """
    store = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not store:
        return {'tier1': 0, 'tier2': 0}

    # Mobile audits are owned by the retail manager (role='manager').
    rec = await get_escalation_recipients(store_id, 'manager')

    msg = (
        f"📱 <b>Mobile Audit — {severity_label}</b>\n\n"
        + _audit_block(store, status_text, extra=extra)
    )

    # ── Tier 1: store manager + retail head (no ack button — informational) ──
    tier1 = 0
    if rec['manager_id']:
        if await tg.send_to_user(
            rec['manager_id'], msg, severity=tg.SEV_CRITICAL,
            dedupe_key=f'audit_t1_mgr:{store_id}:{dedupe_suffix}',
        ):
            tier1 += 1
    if rec['head_id']:
        if await tg.send_to_user(
            rec['head_id'], msg, severity=tg.SEV_CRITICAL,
            dedupe_key=f'audit_t1_head:{store_id}:{dedupe_suffix}',
        ):
            tier1 += 1

    # ── Tier 2: admins + power retailers responsible for this head ──
    power_users = []
    if rec['head_id']:
        power_users = await db.users.find(
            {'role': 'power_user', 'assignedRetailHeads': rec['head_id']},
            {'_id': 0, 'id': 1},
        ).to_list(50)
    admins = await db.users.find({'role': 'admin'}, {'_id': 0, 'id': 1}).to_list(50)
    tier2_ids = list({u['id'] for u in admins + power_users})

    tier2 = 0
    for uid in tier2_ids:
        if await tg.send_to_user(
            uid, msg, severity=tg.SEV_CRITICAL,
            dedupe_key=f'audit_t2:{uid}:{store_id}:{dedupe_suffix}',
        ):
            tier2 += 1

    logger.info(
        "Mobile audit alert sent — store=%s tier1=%d tier2=%d (suffix=%s)",
        store_id, tier1, tier2, dedupe_suffix,
    )
    return {'tier1': tier1, 'tier2': tier2}


async def notify_mobile_audit_failed(
    store_id: str, model_name: str, expected_serial: str,
    ai_message: str = '', audit_date: str = '',
) -> dict:
    """Immediate dual-tier alert when a mobile audit fails AI verification."""
    extra = (
        f"<b>Model:</b> {model_name}\n"
        f"<b>Expected Serial:</b> <code>{expected_serial}</code>"
    )
    if ai_message:
        # Trim long messages
        ai_short = ai_message[:200] + ('…' if len(ai_message) > 200 else '')
        extra += f"\n<b>AI:</b> {ai_short}"
    suffix = f"{audit_date or 'today'}:{expected_serial or model_name}"
    return await notify_mobile_audit_alert(
        store_id,
        status_text='❌ FAILED AI verification — needs review',
        severity_label='Failed Verification',
        dedupe_suffix=f'failed:{suffix}',
        extra=extra,
    )


async def run_mobile_audit_6pm_check() -> dict:
    """Scheduled at 18:00 IST (12:30 UTC) — for every store with a mobile audit
    assigned today that hasn't been completed yet, fire BOTH tiers immediately.

    Idempotent: each (store, date) only alerts once via `dedupe_suffix=6pm:<date>`.
    """
    settings = await tg.get_settings()
    if not settings['enabled']:
        return {'checked': 0, 'alerted': 0}

    today_ist = (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m-%d')

    # All audits assigned today that are NOT yet fully completed
    pending = await db.mobile_audit_tasks.find(
        {'date': today_ist, 'status': {'$ne': 'completed'}},
        {'_id': 0, 'storeId': 1, 'status': 1, 'assignedMobiles': 1, 'submittedImages': 1},
    ).to_list(2000)

    alerted = 0
    for audit in pending:
        total = len(audit.get('assignedMobiles') or [])
        done = len({(s or {}).get('mobileId') for s in (audit.get('submittedImages') or [])})
        status_text = (
            f"⏰ NOT completed by 6 PM IST — {done}/{total} phones audited"
        )
        result = await notify_mobile_audit_alert(
            audit['storeId'],
            status_text=status_text,
            severity_label='Incomplete by 6 PM IST',
            dedupe_suffix=f'6pm:{today_ist}',
        )
        if result['tier1'] or result['tier2']:
            alerted += 1

    logger.info("6PM mobile audit check: %d pending, %d alerted", len(pending), alerted)
    return {'checked': len(pending), 'alerted': alerted}
