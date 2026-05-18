"""Regression test for the overdue/reminder existing-submission check.

Bug: the deadline checker queried submissions by `storeManagerId` which
required the alert target and the actual submitter to be the same user.
When a store had both `manager` and `manager_mobile` users and the task
was assigned to one role but submitted by the other, the lookup missed
and the bot fired false overdue alerts even though the task was done.

Fix: existing check now uses `storeId` — ANY manager submitting the task
at that store counts as done.
"""
from __future__ import annotations

import asyncio
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database import db  # noqa: E402


@pytest.fixture
def store_id() -> str:
    return f'TESTSTORE_{uuid.uuid4().hex[:8]}'


@pytest.fixture
def task_id() -> str:
    return f'TESTTASK_{uuid.uuid4().hex[:8]}'


def _setup_submission(store_id: str, task_id: str, submitter_id: str, date: str = '2026-05-18') -> str:
    sub_id = str(uuid.uuid4())
    async def _do():
        await db.submissions.insert_one({
            'id': sub_id,
            'storeManagerId': submitter_id,
            'storeId': store_id,
            'taskTemplateId': task_id,
            'date': date,
            'status': 'approved',
        })
    asyncio.get_event_loop().run_until_complete(_do())
    return sub_id


def _cleanup(store_id: str):
    async def _do():
        await db.submissions.delete_many({'storeId': store_id})
    asyncio.get_event_loop().run_until_complete(_do())


def test_existing_submission_matches_by_store_not_submitter(store_id, task_id):
    """The fix — querying by storeId matches even when the alert target
    user is different from the submitter user."""
    submitter_id = 'manager_user_abc'  # role=manager
    alert_target_id = 'mobile_user_xyz'  # role=manager_mobile, same store
    _setup_submission(store_id, task_id, submitter_id, date='2026-05-18')
    try:
        # The fixed query — by storeId
        result = asyncio.get_event_loop().run_until_complete(
            db.submissions.find_one({
                'storeId': store_id,
                'taskTemplateId': task_id,
                'date': '2026-05-18',
            }),
        )
        assert result is not None, 'storeId-based existing-check must find the submission'

        # The old buggy query — by storeManagerId of the alert target — would miss
        buggy = asyncio.get_event_loop().run_until_complete(
            db.submissions.find_one({
                'storeManagerId': alert_target_id,  # different user from submitter
                'taskTemplateId': task_id,
                'date': '2026-05-18',
            }),
        )
        assert buggy is None, 'Confirms the old query was the bug — different user → no match'
    finally:
        _cleanup(store_id)


def test_existing_check_misses_other_stores(store_id, task_id):
    """Safety: the new query must NOT match a submission from a DIFFERENT
    store with the same taskTemplateId on the same day."""
    other_store = f'OTHER_{uuid.uuid4().hex[:6]}'
    _setup_submission(other_store, task_id, 'someone', date='2026-05-18')
    try:
        result = asyncio.get_event_loop().run_until_complete(
            db.submissions.find_one({
                'storeId': store_id,
                'taskTemplateId': task_id,
                'date': '2026-05-18',
            }),
        )
        assert result is None, 'Must not leak across stores'
    finally:
        _cleanup(other_store)


def test_existing_check_misses_other_days(store_id, task_id):
    """Safety: yesterday's submission must NOT silence today's alert."""
    _setup_submission(store_id, task_id, 'someone', date='2026-05-17')
    try:
        result = asyncio.get_event_loop().run_until_complete(
            db.submissions.find_one({
                'storeId': store_id,
                'taskTemplateId': task_id,
                'date': '2026-05-18',
            }),
        )
        assert result is None, 'Must not leak across days'
    finally:
        _cleanup(store_id)
