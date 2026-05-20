"""Tests for the Mark-as-Paid bulk endpoint.

Covers:
  • Eligible payouts (status=manager_confirmed) flip → paid with paidAt + paidBy stamped
  • Ineligible payouts (any other status) are skipped, not modified
  • Idempotent re-marking (already-paid IDs in the input return marked=0)
  • Empty `ids` list → 400
  • Telegram fan-out is attempted for each eligible payout (counts reported)
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timezone

import pytest
import requests


API_URL = os.environ.get('REACT_APP_BACKEND_URL') or 'https://ig-automation-v2.preview.emergentagent.com'


def _run(coro_factory):
    """Run an async coroutine factory using a shared process-wide event
    loop (motor's db client is bound to it). Creates one if pytest hasn't."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError('loop closed')
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro_factory())


def _login(email: str, password: str) -> str:
    r = requests.post(
        f'{API_URL}/api/auth/login',
        json={'email': email, 'password': password},
        timeout=10,
    )
    r.raise_for_status()
    return r.json().get('token') or r.json().get('access_token')


def _bearer(token: str) -> dict:
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture(scope='module')
def incharge_token():
    return _login('incharge1@vp.com', 'incharge123')


def _seed_confirmed_payout(promoter_id: str, amount: float = 100, sent_to_accounts: bool = True) -> str:
    """Insert a manager_confirmed payout directly into Mongo for testing.

    By default the payout is marked as ALREADY sent to Accounts (sets
    `emailedToAccountsAt`) so the standard mark-paid flow proceeds. Pass
    `sent_to_accounts=False` to seed a "newly confirmed but not yet sent"
    payout — used to verify the workflow guard rejects it.
    """
    from core.database import db
    payout_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    async def insert():
        doc = {
            'id': payout_id,
            'promoterId': promoter_id,
            'promoterUserId': 'TEST_USER',
            'promoterName': 'Test Promoter',
            'promoterLoginId': 'TEST_LOGIN',
            'storeId': 'TEST_STORE',
            'storeName': 'Test Store',
            'narration': 'Test bulk-paid',
            'amount': amount,
            'status': 'manager_confirmed',
            'uploadedAt': now,
            'managerConfirmedAt': now,
        }
        if sent_to_accounts:
            doc['emailedToAccountsAt'] = now
        await db.promoter_payouts.insert_one(doc)

    _run(insert)
    return payout_id


def _get_payout_status(payout_id: str) -> dict:
    from core.database import db

    async def fetch():
        return await db.promoter_payouts.find_one({'id': payout_id}, {'_id': 0})

    return _run(fetch) or {}


def _cleanup(payout_ids):
    if not payout_ids:
        return
    from core.database import db

    async def remove():
        await db.promoter_payouts.delete_many({'id': {'$in': payout_ids}})

    _run(remove)


# ─── Happy path ──────────────────────────────────────────────────────────

def test_mark_paid_flips_confirmed_to_paid(incharge_token):
    """A manager_confirmed payout passed to /mark-paid must flip to
    status='paid' with paidAt + paidBy stamped."""
    promoter_id = f'TEST_PID_{uuid.uuid4().hex[:6]}'
    pid = _seed_confirmed_payout(promoter_id, amount=250)
    try:
        r = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': [pid]},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body['marked'] == 1
        assert body['skipped'] == 0

        doc = _get_payout_status(pid)
        assert doc['status'] == 'paid'
        assert doc.get('paidAt')
        assert doc.get('paidBy')
        assert doc.get('paidByName') == 'incharge1@vp.com'
    finally:
        _cleanup([pid])


def test_mark_paid_skips_non_confirmed_status(incharge_token):
    """A payout that's NOT in manager_confirmed (e.g. still awaiting_promoter)
    must be silently skipped — marked=0, skipped=1."""
    from core.database import db
    pid = str(uuid.uuid4())
    promoter_id = f'TEST_PID_{uuid.uuid4().hex[:6]}'
    now = datetime.now(timezone.utc).isoformat()

    async def insert():
        await db.promoter_payouts.insert_one({
            'id': pid,
            'promoterId': promoter_id,
            'promoterUserId': 'TEST_USER',
            'promoterName': 'Test',
            'promoterLoginId': 'TEST',
            'storeId': 'X', 'storeName': 'X',
            'narration': 'Test not-confirmed',
            'amount': 100,
            'status': 'awaiting_promoter',  # not eligible
            'uploadedAt': now,
        })

    _run(insert)
    try:
        r = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': [pid]},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body['marked'] == 0
        assert body['skipped'] == 1
        doc = _get_payout_status(pid)
        assert doc['status'] == 'awaiting_promoter'  # unchanged
    finally:
        _cleanup([pid])


def test_mark_paid_rejects_confirmed_but_not_yet_sent_to_accounts(incharge_token):
    """Workflow guard added 26 Feb 2026 — a `manager_confirmed` payout
    that hasn't yet been included in an Accounts Excel export MUST be
    rejected by Mark-as-Paid. Otherwise: after the user exports the
    first batch and waits for the bank to process, additional managers
    keep approving new payouts → those new payouts are NOT on the
    bank's worklist → if Mark-as-Paid accepts them, they'd be falsely
    marked Paid (which was the production issue reported)."""
    promoter_id = f'TEST_PID_{uuid.uuid4().hex[:6]}'
    pid = _seed_confirmed_payout(promoter_id, amount=750, sent_to_accounts=False)
    try:
        r = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': [pid]},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        # Workflow guard rejected this — marked=0, skipped=1
        assert body['marked'] == 0, (
            f'manager_confirmed-but-not-sent payout must be rejected, got: {body}'
        )
        assert body['skipped'] == 1
        # The response should explain WHY (so the UI can surface a clear note).
        assert 'sent to Accounts' in (body.get('note') or '').lower() or \
               'sent_to_accounts' in (body.get('note') or '').lower() or \
               'emailedtoaccountsat' in (body.get('note') or '').lower() or \
               'accounts excel' in (body.get('note') or '').lower(), \
               f'response note should mention Accounts requirement; got: {body}'
        # Payout must still be in manager_confirmed status.
        doc = _get_payout_status(pid)
        assert doc['status'] == 'manager_confirmed'
        assert 'paidAt' not in doc or not doc.get('paidAt')
    finally:
        _cleanup([pid])


def test_mark_paid_mixed_eligibility_only_flips_sent_to_accounts(incharge_token):
    """When the user accidentally selects BOTH sent-to-accounts payouts AND
    not-yet-sent payouts (the exact original bug — extra confirmations
    accumulated in the meantime), only the sent-to-accounts ones should
    flip to Paid. The rest are silently skipped."""
    pid_eligible = _seed_confirmed_payout(
        f'TEST_PID_{uuid.uuid4().hex[:6]}', amount=200, sent_to_accounts=True,
    )
    pid_not_sent = _seed_confirmed_payout(
        f'TEST_PID_{uuid.uuid4().hex[:6]}', amount=200, sent_to_accounts=False,
    )
    try:
        r = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': [pid_eligible, pid_not_sent]},
            timeout=15,
        )
        body = r.json()
        assert body['marked'] == 1, f'only the eligible one should flip, got: {body}'
        assert body['skipped'] == 1
        # Verify the right one flipped
        d_elig = _get_payout_status(pid_eligible)
        d_skip = _get_payout_status(pid_not_sent)
        assert d_elig['status'] == 'paid'
        assert d_skip['status'] == 'manager_confirmed'  # unchanged
    finally:
        _cleanup([pid_eligible, pid_not_sent])


def test_mark_paid_is_idempotent_for_already_paid(incharge_token):
    """Re-marking the same IDs that have ALREADY been flipped to 'paid'
    must be a no-op (marked=0). Critical so re-running the same UI action
    by mistake doesn't double-send Telegram congrats."""
    promoter_id = f'TEST_PID_{uuid.uuid4().hex[:6]}'
    pid = _seed_confirmed_payout(promoter_id, amount=999)
    try:
        # First call — flips
        r1 = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': [pid]},
            timeout=15,
        )
        assert r1.json()['marked'] == 1
        # Second call — no-op
        r2 = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': [pid]},
            timeout=15,
        )
        assert r2.status_code == 200
        assert r2.json()['marked'] == 0
        assert r2.json()['skipped'] == 1
        assert r2.json()['telegramSent'] == 0  # critical — no double-send
    finally:
        _cleanup([pid])


def test_mark_paid_bulk(incharge_token):
    """Multiple IDs in one POST must all be processed and counted."""
    pids = [
        _seed_confirmed_payout(f'TEST_PID_{uuid.uuid4().hex[:6]}', amount=a)
        for a in (300, 500, 700)
    ]
    try:
        r = requests.post(
            f'{API_URL}/api/incharge/payouts/mark-paid',
            headers=_bearer(incharge_token),
            json={'ids': pids},
            timeout=15,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['marked'] == 3
        for pid in pids:
            doc = _get_payout_status(pid)
            assert doc['status'] == 'paid'
    finally:
        _cleanup(pids)


# ─── Validation + RBAC ───────────────────────────────────────────────────

def test_mark_paid_empty_list_returns_400(incharge_token):
    r = requests.post(
        f'{API_URL}/api/incharge/payouts/mark-paid',
        headers=_bearer(incharge_token),
        json={'ids': []},
        timeout=10,
    )
    assert r.status_code == 400


def test_mark_paid_requires_incharge_role():
    """Promoter cannot call mark-paid — must return 403."""
    promo_token = _login('rkvps25@vp.com', 'promo123')
    r = requests.post(
        f'{API_URL}/api/incharge/payouts/mark-paid',
        headers=_bearer(promo_token),
        json={'ids': ['anything']},
        timeout=10,
    )
    assert r.status_code == 403


def test_mark_paid_requires_auth():
    r = requests.post(
        f'{API_URL}/api/incharge/payouts/mark-paid',
        json={'ids': ['anything']},
        timeout=10,
    )
    assert r.status_code == 401
