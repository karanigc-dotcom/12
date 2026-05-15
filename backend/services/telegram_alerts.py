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
from datetime import datetime, timezone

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
    """Send overdue alert to manager + escalate to reporting head."""
    rec = await get_escalation_recipients(store_id, manager_role)

    # Look up head's email for the "Escalated To" line
    head_label = ''
    if rec['head_id']:
        head_user = await db.users.find_one({'id': rec['head_id']}, {'_id': 0, 'email': 1, 'role': 1})
        if head_user:
            head_label = f"{head_user['email']} ({head_user.get('role','')})"

    msg = await build_overdue(task_id, store_id, escalated_to=head_label)
    if not msg:
        return {'manager': 0, 'head': 0}

    today = (datetime.now(timezone.utc) + IST_OFFSET).strftime('%Y-%m-%d')
    sent_to_mgr = 0
    sent_to_head = 0
    if rec['manager_id']:
        sent_to_mgr = int(await tg.send_to_user(
            rec['manager_id'], msg,
            severity=tg.SEV_CRITICAL,
            dedupe_key=f'overdue_mgr:{task_id}:{store_id}:{today}',
        ))
    if rec['head_id']:
        sent_to_head = int(await tg.send_to_user(
            rec['head_id'], msg,
            severity=tg.SEV_CRITICAL,
            dedupe_key=f'overdue_head:{task_id}:{store_id}:{today}',
        ))
    return {'manager': sent_to_mgr, 'head': sent_to_head}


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
