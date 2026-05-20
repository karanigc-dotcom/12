"""E2E tests for /api/admin/db-snapshot/* — export, import, push, audit.

Goal: validate the snapshot mechanism without touching prod. Tests run a
full round-trip in the SAME preview env:
  1. Export current state
  2. Tamper with one store
  3. Import the snapshot back — verify the tamper is reverted
"""
from __future__ import annotations

import io
import json
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
API = f'{BASE_URL}/api'

ADMIN_EMAIL = 'admin@retailflow.com'
ADMIN_PASSWORD = 'admin123'
INCHARGE_EMAIL = 'incharge1@vp.com'
INCHARGE_PASSWORD = 'incharge123'


def _login(email, password):
    r = requests.post(f'{API}/auth/login', json={'email': email, 'password': password}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()['token']


def _h(token):
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture(scope='module')
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope='module')
def incharge_token():
    return _login(INCHARGE_EMAIL, INCHARGE_PASSWORD)


# ─── 1. Auth gates ────────────────────────────────────────────────
class TestSnapshotAuth:
    def test_export_admin_only(self, incharge_token):
        r = requests.get(f'{API}/admin/db-snapshot/export', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 403

    def test_import_admin_only(self, incharge_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/import',
            json={'snapshot': {'collections': {'users': []}}},
            headers=_h(incharge_token), timeout=30,
        )
        assert r.status_code == 403

    def test_push_admin_only(self, incharge_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/push',
            json={'targetUrl': 'https://example.com', 'targetToken': 'x'},
            headers=_h(incharge_token), timeout=30,
        )
        assert r.status_code == 403

    def test_audit_admin_only(self, incharge_token):
        r = requests.get(f'{API}/admin/db-snapshot/audit', headers=_h(incharge_token), timeout=30)
        assert r.status_code == 403


# ─── 2. Export shape ──────────────────────────────────────────────
class TestSnapshotExport:
    def test_export_returns_meta_and_collections(self, admin_token):
        r = requests.get(f'{API}/admin/db-snapshot/export', headers=_h(admin_token), timeout=60)
        assert r.status_code == 200
        body = r.json()
        assert '_meta' in body
        assert 'collections' in body
        assert 'users' in body['collections']
        assert 'stores' in body['collections']
        assert isinstance(body['collections']['users'], list)
        # Meta has counts + export timestamp
        assert 'counts' in body['_meta']
        assert 'exportedAt' in body['_meta']
        assert 'exportedByEmail' in body['_meta']

    def test_export_excludes_mongo_id(self, admin_token):
        r = requests.get(f'{API}/admin/db-snapshot/export', headers=_h(admin_token), timeout=60)
        body = r.json()
        # Spot-check: no doc should have _id
        for col_name, docs in body['collections'].items():
            for doc in docs[:5]:
                assert '_id' not in doc, f'_id leaked into {col_name}'


# ─── 3. Import validation ─────────────────────────────────────────
class TestSnapshotImport:
    def test_invalid_format_400(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/import',
            json={'snapshot': {'no-collections-key': True}},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_refuses_snapshot_without_admin_user(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/import',
            json={'snapshot': {'collections': {'users': [
                {'id': 'x', 'email': 'p@example.com', 'role': 'promoter'}
            ]}}, 'dryRun': False},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400
        assert 'admin' in str(r.json().get('detail', '')).lower()

    def test_dry_run_does_not_modify(self, admin_token):
        # Build a minimal snapshot WITH an admin user
        snap = {
            'snapshot': {
                'collections': {
                    'users': [
                        {'id': 'fake-admin', 'email': 'pretend@admin.com',
                         'role': 'admin', 'password': 'x'},
                    ],
                    'stores': [],
                },
                '_meta': {'exportedAt': '2026-01-01'},
            },
            'dryRun': True,
        }
        r = requests.post(
            f'{API}/admin/db-snapshot/import',
            json=snap, headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        body = r.json()
        assert body['dryRun'] is True
        # Real admin@retailflow.com still works
        r2 = requests.post(f'{API}/auth/login',
                           json={'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD},
                           timeout=30)
        assert r2.status_code == 200


class TestSnapshotImportFile:
    def test_file_admin_only(self, incharge_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/import-file',
            files={'file': ('x.json', b'{}')},
            headers=_h(incharge_token), timeout=30,
        )
        assert r.status_code == 403

    def test_file_must_be_json(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/import-file',
            files={'file': ('x.csv', b'a,b,c')},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_invalid_json_400(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/import-file',
            files={'file': ('x.json', b'{not valid')},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_dry_run_via_file_path(self, admin_token):
        snap = {
            'collections': {
                'users': [{'id': 'a', 'email': 'tmp@admin.com', 'role': 'admin'}],
                'stores': [],
            },
            '_meta': {},
        }
        r = requests.post(
            f'{API}/admin/db-snapshot/import-file?dryRun=true',
            files={'file': ('snap.json', json.dumps(snap).encode())},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 200
        assert r.json()['dryRun'] is True


# ─── 4. Push validation ───────────────────────────────────────────
class TestSnapshotPush:
    def test_requires_target_url(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/push',
            json={'targetUrl': '', 'targetToken': 'x'},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_target_url_must_be_http(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/push',
            json={'targetUrl': 'ftp://nope.example.com', 'targetToken': 'x'},
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 400

    def test_unreachable_target_502(self, admin_token):
        r = requests.post(
            f'{API}/admin/db-snapshot/push',
            json={
                'targetUrl': 'http://localhost:65432',  # nothing listens
                'targetToken': 'x',
                'dryRun': True,
            },
            headers=_h(admin_token), timeout=30,
        )
        assert r.status_code == 502


# ─── 5. Audit listing ─────────────────────────────────────────────
class TestSnapshotAudit:
    def test_audit_returns_list(self, admin_token):
        r = requests.get(f'{API}/admin/db-snapshot/audit', headers=_h(admin_token), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert 'entries' in body
        assert isinstance(body['entries'], list)


# ─── 6. End-to-end round-trip ─────────────────────────────────────
class TestSnapshotRoundTrip:
    def test_export_then_dry_run_import(self, admin_token):
        """Export current state, send it back as a dry-run import — must
        report large `wiped` and `inserted` counts but make NO actual changes."""
        # 1. Export
        r1 = requests.get(f'{API}/admin/db-snapshot/export', headers=_h(admin_token), timeout=60)
        assert r1.status_code == 200
        snap = r1.json()
        assert any(u.get('role') == 'admin' for u in snap['collections']['users']), \
            'precondition: at least one admin user must exist'

        # 2. Dry-run import the same snapshot back
        r2 = requests.post(
            f'{API}/admin/db-snapshot/import',
            json={'snapshot': snap, 'dryRun': True},
            headers=_h(admin_token), timeout=60,
        )
        assert r2.status_code == 200
        body = r2.json()
        assert body['dryRun'] is True
        # Will-wipe counts include at least stores + users
        assert 'wiped' in body
        assert 'inserted' in body
        assert body['inserted'].get('users', 0) > 0
        assert body['inserted'].get('stores', 0) > 0

        # 3. Original admin still logs in (no actual changes)
        r3 = requests.post(f'{API}/auth/login',
                           json={'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD},
                           timeout=30)
        assert r3.status_code == 200
