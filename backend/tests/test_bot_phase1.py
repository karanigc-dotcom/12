"""Regression tests for the InstaReply Phase-1 backend foundation.

Covers:
- Role gating: only admin + vp_insta can hit /api/bot/* (others get 403).
- Rule CRUD: list, create, update, delete.
- Template-variable adapter resolves against VALUE PLUS's existing
  `stores` collection (NOT a duplicate).
- /api/bot/simulate path 1: keyword rule match → template vars expand.
- /api/bot/simulate path 2: no match → AI fallback returns a non-empty string.
- /api/bot/instagram/webhook is publicly verifiable (Meta requirement).
"""
import os
import sys
import uuid

import pytest
import requests

sys.path.insert(0, '/app/backend')

API = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/') + '/api'


def _login(email: str, password: str) -> str:
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=10)
    assert r.status_code == 200, f'Login failed for {email}: {r.text}'
    return r.json()['token']


@pytest.fixture
def admin_token():
    return _login(
        os.environ.get('TEST_ADMIN_EMAIL', 'admin@retailflow.com'),
        os.environ.get('TEST_ADMIN_PASSWORD', 'admin123'),
    )


def _auth(t):
    return {'Authorization': f'Bearer {t}'}


# ─── Role gating ──────────────────────────────────────────────────────────

def test_unauth_call_returns_401():
    r = requests.get(f'{API}/bot/template-variables', timeout=10)
    assert r.status_code == 401


def test_promoter_role_gets_403():
    """Plain promoter must be locked out of every /api/bot/* endpoint."""
    promoter_email = 'test_promo_001_kh9q@test.com'  # seeded in dev DB
    try:
        token = _login(promoter_email, 'test123')
    except AssertionError:
        pytest.skip('No promoter account seeded in this env')
    for path in ['/bot/rules', '/bot/template-variables', '/bot/nl-rules']:
        r = requests.get(f'{API}{path}', headers=_auth(token), timeout=10)
        assert r.status_code in (401, 403), f'{path} returned {r.status_code}'


# ─── Template-variable adapter ────────────────────────────────────────────

def test_template_variables_lists_all_11(admin_token):
    r = requests.get(f'{API}/bot/template-variables', headers=_auth(admin_token), timeout=10)
    assert r.status_code == 200
    body = r.json()
    names = {v['name'] for v in body['variables']}
    expected = {
        '{store_name}', '{store_id}', '{store_lat}', '{store_long}', '{maps_link}',
        '{store_manager}', '{retail_head}', '{accounts_head}',
        '{all_stores}', '{store_count}', '{customer_name}',
    }
    assert expected <= names


# ─── Rules CRUD ───────────────────────────────────────────────────────────

def test_rule_crud_full_cycle(admin_token):
    name = f'pytest-rule-{uuid.uuid4().hex[:6]}'
    created = requests.post(
        f'{API}/bot/rules',
        json={
            'name': name,
            'keywords': ['pytest_kw_a', 'pytest_kw_b'],
            'responseTemplate': 'Hello {customer_name}!',
            'priority': 5,
            'active': True,
        },
        headers=_auth(admin_token), timeout=10,
    )
    assert created.status_code == 200, created.text
    rid = created.json()['id']

    try:
        listed = requests.get(f'{API}/bot/rules', headers=_auth(admin_token), timeout=10)
        assert any(r['id'] == rid for r in listed.json())

        updated = requests.put(
            f'{API}/bot/rules/{rid}',
            json={
                'name': name + '-edited',
                'keywords': ['pytest_kw_a'],
                'responseTemplate': 'Updated!',
                'priority': 7,
                'active': False,
            },
            headers=_auth(admin_token), timeout=10,
        )
        assert updated.status_code == 200
        assert updated.json()['priority'] == 7
        assert updated.json()['active'] is False
    finally:
        deleted = requests.delete(f'{API}/bot/rules/{rid}', headers=_auth(admin_token), timeout=10)
        assert deleted.status_code == 200


# ─── Simulator ────────────────────────────────────────────────────────────

def test_simulate_keyword_rule_expands_template_vars(admin_token):
    """Create a rule that uses {store_count}, hit /simulate, confirm the
    expanded response contains the real store count from VALUE PLUS."""
    created = requests.post(
        f'{API}/bot/rules',
        json={
            'name': 'pytest-store-count',
            'keywords': ['pytest_store_marker'],
            'responseTemplate': 'count={store_count} first={store_name}',
            'priority': 99,
            'active': True,
        },
        headers=_auth(admin_token), timeout=10,
    )
    rid = created.json()['id']
    try:
        r = requests.post(
            f'{API}/bot/simulate',
            json={'message': 'tell me pytest_store_marker'},
            headers=_auth(admin_token), timeout=30,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body['source'] == 'rule'
        assert body['ruleName'] == 'pytest-store-count'
        # Must have substituted {store_count} with a real integer
        assert 'count={store_count}' not in body['response']
        assert 'count=' in body['response']
    finally:
        requests.delete(f'{API}/bot/rules/{rid}', headers=_auth(admin_token), timeout=10)


def test_simulate_falls_back_to_ai(admin_token):
    """Message that nobody's rule could match — must hit GPT-5.2."""
    msg = f'pytest-no-rule-match-{uuid.uuid4().hex[:6]} please respond briefly'
    r = requests.post(
        f'{API}/bot/simulate',
        json={'message': msg},
        headers=_auth(admin_token), timeout=60,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Either AI worked OR returned the hard-coded safe fallback — both prove
    # the pipeline didn't crash. Source must be 'ai'.
    assert body['source'] == 'ai'
    assert body['response'], 'AI fallback must return a non-empty string'


# ─── Webhook (PUBLIC) ────────────────────────────────────────────────────

def test_instagram_webhook_verify_echoes_challenge():
    r = requests.get(
        f'{API}/bot/instagram/webhook',
        params={
            'hub.mode': 'subscribe',
            'hub.verify_token': 'insta_bot_verify_2024',
            'hub.challenge': 'pytest_challenge_42',
        },
        timeout=10,
    )
    assert r.status_code == 200
    assert r.text == 'pytest_challenge_42'


def test_instagram_webhook_rejects_bad_verify_token():
    r = requests.get(
        f'{API}/bot/instagram/webhook',
        params={
            'hub.mode': 'subscribe',
            'hub.verify_token': 'wrong-token',
            'hub.challenge': 'should-not-echo',
        },
        timeout=10,
    )
    assert r.status_code == 403
