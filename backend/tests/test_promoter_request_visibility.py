"""Regression tests for the head/promoter-requests visibility filter.

Bug scenario: managers submit Mobile-category "Add Promoter" requests
that get `reviewHeadType='head_mobile'`. If no `head_mobile` user is
configured for the store, the request becomes invisible to every head.

Fix: a generic `head` user now ALSO sees Mobile-category requests for
their assigned stores that have no `head_mobile` assignee, so requests
never get orphaned.

These tests directly exercise the route by spinning up an async client.
"""
from __future__ import annotations

import asyncio
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database import db  # noqa: E402


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


@pytest.fixture
def store_id() -> str:
    return f'TS_{uuid.uuid4().hex[:8]}'


def _seed_pending_request(store_id: str, review_head_type: str, action: str = 'add') -> str:
    """Insert a pending promoter request directly into the DB."""
    rid = str(uuid.uuid4())
    _run(db.promoter_requests.insert_one({
        'id': rid,
        'action': action,
        'storeId': store_id,
        'storeName': 'TestStore',
        'reviewHeadType': review_head_type,
        'status': 'pending',
        'name': 'Test Promoter',
        'requestedBy': 'manager@test.com',
        'requestedAt': '2026-02-21T00:00:00Z',
    }))
    return rid


def _seed_user(email: str, role: str, assigned_stores: list[str]) -> str:
    """Insert a head user."""
    uid = str(uuid.uuid4())
    _run(db.users.insert_one({
        'id': uid,
        'email': email,
        'role': role,
        'assignedStores': assigned_stores,
        'password': 'x',
    }))
    return uid


def _cleanup_seed(store_id: str, email_prefix: str = 'test_head_route_'):
    _run(db.promoter_requests.delete_many({'storeId': store_id}))
    _run(db.users.delete_many({'email': {'$regex': f'^{email_prefix}'}}))


def _call_endpoint(user_id: str) -> list:
    """Fake `current_user` and call get_head_promoter_requests directly."""
    from core.security import User
    from routes.promoter import get_head_promoter_requests

    async def run():
        u_doc = await db.users.find_one({'id': user_id}, {'_id': 0})
        user = User(**u_doc)
        return await get_head_promoter_requests(current_user=user)
    return _run(run())


def test_mobile_request_invisible_when_no_head_mobile_assigned_FIXED(store_id):
    """The Pooja-style bug: manager submits a Mobile-category request →
    request goes to `head_mobile` reviewer. But no `head_mobile` user is
    configured for this store. Previously: request was invisible to
    every head. NOW: generic `head` user sees it as orphaned-Mobile."""
    try:
        # Seed: 1 Mobile request, 1 generic head, NO head_mobile user
        _seed_pending_request(store_id, 'head_mobile')
        head_uid = _seed_user('test_head_route_a@vp.com', 'head', [store_id])
        results = _call_endpoint(head_uid)
        assert len(results) == 1, f'Generic head must now see the orphaned Mobile request, got {len(results)}'
        assert results[0]['reviewHeadType'] == 'head_mobile'
    finally:
        _cleanup_seed(store_id)


def test_mobile_request_visible_only_to_head_mobile_when_assigned(store_id):
    """When a `head_mobile` IS configured, the generic `head` shouldn't
    also see the Mobile request — head_mobile owns it exclusively."""
    try:
        _seed_pending_request(store_id, 'head_mobile')
        head_uid = _seed_user('test_head_route_b@vp.com', 'head', [store_id])
        mobile_uid = _seed_user('test_head_route_c@vp.com', 'head_mobile', [store_id])
        head_results = _call_endpoint(head_uid)
        mobile_results = _call_endpoint(mobile_uid)
        assert len(mobile_results) == 1, 'head_mobile must see their own request'
        assert len(head_results) == 0, 'generic head must NOT see the request when a head_mobile is configured'
    finally:
        _cleanup_seed(store_id)


def test_generic_head_request_visible_only_to_head(store_id):
    """Retail (non-Mobile) request should NEVER show up on head_mobile's
    dashboard — that's a separate brand pipeline."""
    try:
        _seed_pending_request(store_id, 'head')
        head_uid = _seed_user('test_head_route_d@vp.com', 'head', [store_id])
        mobile_uid = _seed_user('test_head_route_e@vp.com', 'head_mobile', [store_id])
        assert len(_call_endpoint(head_uid)) == 1
        assert len(_call_endpoint(mobile_uid)) == 0
    finally:
        _cleanup_seed(store_id)


def test_head_with_no_assigned_stores_sees_nothing(store_id):
    """Edge case: a head user with `assignedStores=[]` should get an empty
    list, not an error and not the global pending queue."""
    try:
        _seed_pending_request(store_id, 'head')
        head_uid = _seed_user('test_head_route_f@vp.com', 'head', [])
        assert _call_endpoint(head_uid) == []
    finally:
        _cleanup_seed(store_id)


def test_legacy_request_without_review_head_type_visible_to_head(store_id):
    """Old requests stored without `reviewHeadType` field (None) must
    still surface on the generic head's dashboard."""
    try:
        rid = str(uuid.uuid4())
        _run(db.promoter_requests.insert_one({
            'id': rid,
            'action': 'add',
            'storeId': store_id,
            'storeName': 'TestStore',
            # NB: deliberately no reviewHeadType
            'status': 'pending',
            'name': 'Legacy Promoter',
            'requestedBy': 'manager@test.com',
            'requestedAt': '2026-02-21T00:00:00Z',
        }))
        head_uid = _seed_user('test_head_route_g@vp.com', 'head', [store_id])
        results = _call_endpoint(head_uid)
        assert len(results) == 1, 'Legacy request with reviewHeadType=None must be visible to generic head'
    finally:
        _cleanup_seed(store_id)
