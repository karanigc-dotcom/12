"""Supplementary Phase A/B/C tests:
- Recalculate trigger HTTP endpoint
- Publish-to-payouts idempotency (calling twice = no-op second time)
- Head lock-incentives auto-publish counters
- Optional live GPT smoke test (gated)
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
import asyncio

load_dotenv('/app/backend/.env')

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f'{BASE_URL}/api'
ADMIN = ('admin@retailflow.com', 'admin123')
HEAD = ('head@retailflow.com', 'head123')
INCHARGE = ('incharge1@vp.com', 'incharge123')

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)


def _login(creds):
    r = requests.post(f'{API}/auth/login', json={'email': creds[0], 'password': creds[1]}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()['token']


def _h(t):
    return {'Authorization': f'Bearer {t}'}


@pytest.fixture(scope='module')
def admin_token():
    return _login(ADMIN)


@pytest.fixture(scope='module')
def head_token():
    return _login(HEAD)


@pytest.fixture(scope='module')
def db():
    client = AsyncIOMotorClient(os.environ['MONGO_URL'])
    return client[os.environ['DB_NAME']]


def _async(coro):
    return LOOP.run_until_complete(coro)


TEST_MONTH = '2026-10'  # isolated month
TEST_STORE = 'STR001'


# ─── Recalculate trigger via HTTP ─────────────────────────────────
class TestRecalculateHttp:
    def test_recalculate_admin_only(self, admin_token):
        r = requests.post(
            f'{API}/admin/recalculate-incentives?month={TEST_MONTH}',
            headers=_h(admin_token), timeout=120,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        # Could return any of these keys depending on engine — just ensure 200 + dict
        assert isinstance(body, dict)

    def test_recalculate_blocked_for_incharge(self):
        t = _login(INCHARGE)
        r = requests.post(
            f'{API}/admin/recalculate-incentives?month={TEST_MONTH}',
            headers=_h(t), timeout=60,
        )
        assert r.status_code == 403


# ─── Publish-to-payouts idempotency ───────────────────────────────
class TestPublishIdempotency:
    """Seed a Locked incentive row, publish twice, second call should
    either return updated=N (same data → maybe no-op) and definitely
    NOT create duplicate payout docs."""

    @pytest.fixture(scope='class', autouse=True)
    def seed_locked_incentive(self, db, admin_token):
        async def _seed():
            await db.promoter_monthly_incentives.delete_many({'month': TEST_MONTH})
            await db.promoter_payouts.delete_many({'incentiveMonth': TEST_MONTH})
            promo = await db.promoters.find_one({'storeId': TEST_STORE})
            if not promo:
                pytest.skip('No promoter at STR001 to seed')
            await db.promoter_monthly_incentives.insert_one({
                'id': str(uuid.uuid4()),
                'promoterId': promo['id'],
                'promoterName': promo.get('name', 'TestPromo'),
                'storeId': TEST_STORE, 'storeName': promo.get('storeName', 'Downtown'),
                'month': TEST_MONTH,
                'roleType': 'promoter',
                'totalIncentive': 1234.5,
                'finalAmount': 1234.5,
                'status': 'Locked',
                'state': 'Locked',
                'categoryBreakdown': [],
                'createdAt': datetime.now(timezone.utc).isoformat(),
                'lockedAt': datetime.now(timezone.utc).isoformat(),
            })
        _async(_seed())
        yield
        async def _td():
            await db.promoter_monthly_incentives.delete_many({'month': TEST_MONTH})
            await db.promoter_payouts.delete_many({'incentiveMonth': TEST_MONTH})
        _async(_td())

    def test_publish_then_publish_again_no_duplicates(self, admin_token, db):
        # First publish
        r1 = requests.post(
            f'{API}/admin/incentives/publish-to-payouts?month={TEST_MONTH}',
            headers=_h(admin_token), timeout=60,
        )
        assert r1.status_code == 200, r1.text
        b1 = r1.json()
        # Should publish 1
        total_first = b1.get('published', 0) + b1.get('updated', 0) + b1.get('skipped', 0)
        assert total_first >= 1, f'Expected ≥1 row touched, got {b1}'

        # Verify exactly 1 payout doc exists
        count_after_first = _async(
            db.promoter_payouts.count_documents({'incentiveMonth': TEST_MONTH})
        )
        assert count_after_first == 1

        # Second publish — must be idempotent (no new doc)
        r2 = requests.post(
            f'{API}/admin/incentives/publish-to-payouts?month={TEST_MONTH}',
            headers=_h(admin_token), timeout=60,
        )
        assert r2.status_code == 200, r2.text
        b2 = r2.json()
        # published should be 0 second time
        assert b2.get('published', 0) == 0, f'Re-publish created new rows: {b2}'

        count_after_second = _async(
            db.promoter_payouts.count_documents({'incentiveMonth': TEST_MONTH})
        )
        assert count_after_second == 1, 'Idempotency broken — duplicate payout doc'


# ─── Head lock-incentives auto-publish ────────────────────────────
class TestHeadLockAutoPublish:
    TEST_MONTH_LOCK = '2026-11'

    @pytest.fixture(scope='class', autouse=True)
    def seed_review_pending(self, db):
        async def _seed():
            await db.promoter_monthly_incentives.delete_many({'month': self.TEST_MONTH_LOCK})
            await db.promoter_payouts.delete_many({'incentiveMonth': self.TEST_MONTH_LOCK})
            promo = await db.promoters.find_one({'storeId': TEST_STORE})
            if not promo:
                pytest.skip('no promoter')
            await db.promoter_monthly_incentives.insert_one({
                'id': str(uuid.uuid4()),
                'promoterId': promo['id'],
                'promoterName': promo.get('name', 'TestPromo'),
                'storeId': TEST_STORE,
                'storeName': promo.get('storeName', 'Downtown'),
                'month': self.TEST_MONTH_LOCK,
                'roleType': 'promoter',
                'totalIncentive': 999.0,
                'finalAmount': 999.0,
                'status': 'ReviewPending',
                'state': 'ReviewPending',
                'categoryBreakdown': [],
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
        _async(_seed())
        yield
        async def _td():
            await db.promoter_monthly_incentives.delete_many({'month': self.TEST_MONTH_LOCK})
            await db.promoter_payouts.delete_many({'incentiveMonth': self.TEST_MONTH_LOCK})
        _async(_td())

    def test_lock_response_contains_auto_publish_counters(self, head_token):
        r = requests.post(
            f'{API}/head/lock-incentives?month={self.TEST_MONTH_LOCK}',
            headers=_h(head_token), timeout=60,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        # Response MUST surface auto-publish counters per Phase C spec
        assert 'autoPublishedToPayouts' in body, f'Missing autoPublishedToPayouts in: {body}'


# ─── Live GPT smoke (short text) — gated on env flag ──────────────
@pytest.mark.skipif(
    os.environ.get('RUN_LIVE_GPT_TESTS') != '1',
    reason='Live GPT call — set RUN_LIVE_GPT_TESTS=1 to enable',
)
class TestLiveGPTSmoke:
    def test_rules_from_text_short(self, admin_token):
        r = requests.post(
            f'{API}/admin/incentive/rules-from-text',
            json={'text': 'Pay promoters Rs 100 per AC sold.'},
            headers=_h(admin_token), timeout=120,
        )
        assert r.status_code in (200, 502, 503), r.text
        if r.status_code == 200:
            body = r.json()
            assert 'sessionId' in body
            assert 'rules' in body
