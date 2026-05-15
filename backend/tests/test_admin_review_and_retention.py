"""Regression for two prod bugs reported Feb 19, 2026:
1. POST /api/admin/failed-audits/review returned 422 because the route
   decorator was attached to a private helper, not the actual handler.
2. Photo cleanup pruned original images even while the failed-audit
   resolution was still `pending` / `resolution_submitted` / `rejected`.
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest
import requests

sys.path.insert(0, '/app/backend')


API = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001') + '/api'


def _login(email, password):
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()['token']


@pytest.fixture
def admin_token():
    return _login(os.environ['TEST_ADMIN_EMAIL'], os.environ['TEST_ADMIN_PASSWORD'])


def test_admin_review_route_is_registered_and_approves(admin_token):
    """The /failed-audits/review endpoint must respond 200 (not 422) and update
    the resolution status to 'approved'."""
    from motor.motor_asyncio import AsyncIOMotorClient
    mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
    db_name = os.environ.get('DB_NAME', 'test_database')

    async def _seed_and_check():
        client = AsyncIOMotorClient(mongo_url)
        db = client[db_name]
        rid = f'pytest-review-{datetime.now(timezone.utc).timestamp()}'
        await db.failed_audit_resolutions.insert_one({
            'id': rid, 'status': 'pending', 'storeId': 'STR_X',
            'auditDate': '2026-02-19', 'mobileId': 'PYT_M',
            'modelName': 'PYT', 'expectedSerial': 'PYT001',
            'foundSerials': [], 'aiConfidence': 0.1, 'aiMessage': 'test',
            'originalImageUrl': 'https://x/img.jpg',
            'createdAt': datetime.now(timezone.utc).isoformat(),
        })
        return rid, db, client

    rid, db, client = asyncio.get_event_loop().run_until_complete(_seed_and_check())
    try:
        r = requests.post(
            f'{API}/admin/failed-audits/review',
            params={'resolution_id': rid, 'action': 'approve', 'note': 'pytest'},
            headers={'Authorization': f'Bearer {admin_token}'}, timeout=15,
        )
        assert r.status_code == 200, f'Expected 200, got {r.status_code}: {r.text}'
        body = r.json()
        assert body.get('newStatus') == 'approved'
    finally:
        async def _cleanup():
            await db.failed_audit_resolutions.delete_one({'id': rid})
            client.close()
        asyncio.get_event_loop().run_until_complete(_cleanup())


def test_cleanup_retains_pending_images_prunes_approved():
    """Old `pending` resolutions keep their image; old `approved` ones are pruned."""
    from motor.motor_asyncio import AsyncIOMotorClient
    from services.background import cleanup_old_photos
    mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
    db_name = os.environ.get('DB_NAME', 'test_database')

    async def _run():
        client = AsyncIOMotorClient(mongo_url)
        db = client[db_name]
        old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        ids = ['pytest-retain-pending', 'pytest-retain-approved']
        await db.failed_audit_resolutions.delete_many({'id': {'$in': ids}})
        await db.failed_audit_resolutions.insert_many([
            {'id': ids[0], 'status': 'pending', 'storeId': 'S', 'auditDate': '2026-01-01',
             'mobileId': 'A', 'originalImageUrl': 'https://a/1.jpg', 'createdAt': old},
            {'id': ids[1], 'status': 'approved', 'storeId': 'S', 'auditDate': '2026-01-01',
             'mobileId': 'B', 'originalImageUrl': 'https://a/2.jpg', 'createdAt': old},
        ])
        try:
            await cleanup_old_photos()
            p = await db.failed_audit_resolutions.find_one({'id': ids[0]}, {'_id': 0})
            a = await db.failed_audit_resolutions.find_one({'id': ids[1]}, {'_id': 0})
            assert p['originalImageUrl'] == 'https://a/1.jpg', 'Pending image was wrongly deleted'
            assert a['originalImageUrl'] is None, 'Approved image should be cleaned'
        finally:
            await db.failed_audit_resolutions.delete_many({'id': {'$in': ids}})
            client.close()

    asyncio.get_event_loop().run_until_complete(_run())
