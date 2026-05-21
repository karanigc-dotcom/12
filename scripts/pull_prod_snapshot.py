"""Pull a master-data snapshot from PRODUCTION via existing admin REST endpoints
(no production redeploy required), then optionally apply it to PREVIEW.

Why this exists
---------------
The DB Snapshot tool (`/api/admin/db-snapshot/export`) only lives on PREVIEW —
production hasn't been redeployed yet. But production already has the regular
admin GET endpoints (stores, users, promoters, etc.) deployed since day 1.
This script logs in as admin, scrapes those endpoints, assembles them into the
same snapshot JSON format that the preview UI expects, optionally adds a
universal preview-only password to every user so the admin can log in AS any
production user inside preview to verify tagging end-to-end.

Usage
-----
  python pull_prod_snapshot.py \
      --prod-url https://k1.valueplusretail.com \
      --email karan.igc@gmail.com \
      --password 'KKMpass123' \
      --preview-url http://localhost:8001 \
      --preview-email admin@retailflow.com \
      --preview-password admin123 \
      --apply               # set this to push into preview, omit for dry-export
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

import bcrypt
import requests


def _login(base_url: str, email: str, password: str) -> str:
    r = requests.post(
        f'{base_url.rstrip("/")}/api/auth/login',
        json={'email': email, 'password': password},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()['token']


def _get(base_url: str, token: str, path: str, **params) -> Any:
    r = requests.get(
        f'{base_url.rstrip("/")}{path}',
        headers={'Authorization': f'Bearer {token}'},
        params=params,
        timeout=120,
    )
    r.raise_for_status()
    return r.json()


def _paginate_promoters(base_url: str, token: str) -> List[Dict[str, Any]]:
    """Production paginates /api/admin/promoters in pages of 50."""
    all_rows: List[Dict[str, Any]] = []
    page = 1
    while True:
        d = _get(base_url, token, '/api/admin/promoters', page=page, pageSize=50)
        rows = d.get('promoters', [])
        all_rows.extend(rows)
        total = d.get('total', 0)
        if not rows or len(all_rows) >= total:
            break
        page += 1
        if page > 100:           # safety net
            break
    return all_rows


def _bcrypt(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode()


def scrape_production(prod_url: str, email: str, password: str,
                      universal_password: str | None) -> Dict[str, Any]:
    """Returns the snapshot dict matching the format expected by
    `/api/admin/db-snapshot/import`."""
    print(f'[1/3] Authenticating against {prod_url} as {email} …', flush=True)
    token = _login(prod_url, email, password)
    print('       ✓ login ok', flush=True)

    collections: Dict[str, List[Dict[str, Any]]] = {}

    # ── stores ─────────────────────────────────────────────────────
    print('[2/3] Pulling stores …', end=' ', flush=True)
    stores = _get(prod_url, token, '/api/admin/stores')
    if isinstance(stores, dict):
        stores = stores.get('stores', [])
    collections['stores'] = stores
    print(f'{len(stores)} stores')

    # ── users (no passwords in API response) ───────────────────────
    print('       Pulling users …', end=' ', flush=True)
    users = _get(prod_url, token, '/api/admin/users')
    if isinstance(users, dict):
        users = users.get('users', [])
    if universal_password:
        ph = _bcrypt(universal_password)
        for u in users:
            u['password'] = ph
        print(f'{len(users)} users (with universal preview password)')
    else:
        print(f'{len(users)} users (NO password — they will not be able to log in)')
    collections['users'] = users

    # ── promoters (paginated) ──────────────────────────────────────
    print('       Pulling promoters (paginated) …', end=' ', flush=True)
    promoters = _paginate_promoters(prod_url, token)
    collections['promoters'] = promoters
    print(f'{len(promoters)} promoters')

    # ── other master collections (best-effort) ─────────────────────
    SIMPLE_LISTS = {
        'task_templates':       '/api/admin/tasks',
        'visit_checklist_items':'/api/admin/visit-checklist',
        'incentive_rules':      '/api/admin/incentive-rules',
        'newsflash_messages':   '/api/admin/newsflash',
        'brands':               '/api/admin/brands',
        'ig_rules':             '/api/bot/rules',
    }
    for col, path in SIMPLE_LISTS.items():
        try:
            d = _get(prod_url, token, path)
            if isinstance(d, dict):
                d = d.get(col) or d.get('rules') or d.get('items') or d.get('tasks') or []
            collections[col] = d if isinstance(d, list) else []
            print(f'       Pulling {col:25s} → {len(collections[col])} rows')
        except Exception as exc:
            print(f'       ! skipping {col}: {exc}')
            collections[col] = []

    # ── telegram_config (single doc) ───────────────────────────────
    try:
        cfg = _get(prod_url, token, '/api/telegram/config')
        # The collection stores a single document keyed by `key='config'`
        collections['telegram_config'] = [cfg] if isinstance(cfg, dict) and cfg else []
        print(f'       Pulling telegram_config         → {len(collections["telegram_config"])} doc')
    except Exception as exc:
        print(f'       ! skipping telegram_config: {exc}')
        collections['telegram_config'] = []

    # ── targets / sap_items (not deployed on prod yet) ─────────────
    collections.setdefault('store_category_targets', [])
    collections.setdefault('sap_items', [])

    snapshot = {
        '_meta': {
            'version': 1,
            'exportedAt': datetime.now(timezone.utc).isoformat(),
            'exportedFromUrl': prod_url,
            'exportedByEmail': email,
            'method': 'admin-api-scraper',
            'universalPasswordApplied': bool(universal_password),
        },
        'collections': collections,
    }
    snapshot['_meta']['counts'] = {c: len(v) for c, v in collections.items()}
    return snapshot


def apply_to_preview(preview_url: str, email: str, password: str,
                     snapshot: Dict[str, Any], dry_run: bool) -> Dict[str, Any]:
    print(f'[3/3] Authenticating against PREVIEW {preview_url} as {email} …', flush=True)
    token = _login(preview_url, email, password)
    print('       ✓ login ok', flush=True)
    print(f'       POST /api/admin/db-snapshot/import (dryRun={dry_run}) …', flush=True)
    r = requests.post(
        f'{preview_url.rstrip("/")}/api/admin/db-snapshot/import',
        headers={'Authorization': f'Bearer {token}'},
        json={'snapshot': snapshot, 'dryRun': dry_run},
        timeout=300,
    )
    if r.status_code >= 400:
        print(f'       ✗ HTTP {r.status_code}: {r.text[:600]}', flush=True)
        r.raise_for_status()
    return r.json()


# Test seed users that pytest fixtures rely on — must always have a known
# password regardless of what came in via the snapshot.
# Format: email -> (password, role)  — role only used if user has to be created
_PYTEST_SEED_PASSWORDS = {
    'admin@retailflow.com':    ('admin123',     'admin'),
    'head@retailflow.com':     ('head123',      'head'),
    'manager@retailflow.com':  ('manager123',   'manager'),
    'power@retailflow.com':    ('power123',     'power_user'),
    'pomanager@retailflow.com': ('po123',       'po_manager'),
    'vpinsta@valueplus.com':   ('insta123',     'vp_insta'),
    'incharge1@vp.com':        ('incharge123',  'promoter_incharge'),
    'rkvps25@vp.com':          ('promo123',     'promoter'),
}


def restore_pytest_seed_passwords(preview_url: str, email: str, password: str) -> int:
    """After a snapshot import the seed test passwords are wiped (the
    snapshot's bcrypt hash for the same email wins). Reset (or create)
    canonical test seed users so pytest fixtures + test_credentials.md
    entries keep working."""
    print(f'       Re-seeding {len(_PYTEST_SEED_PASSWORDS)} canonical test users …', flush=True)
    import os, sys as _sys, asyncio as _asyncio, uuid as _uuid
    from datetime import datetime as _dt, timezone as _tz
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'backend'))
    from motor.motor_asyncio import AsyncIOMotorClient
    mongo_url = os.environ.get('MONGO_URL')
    db_name = os.environ.get('DB_NAME')
    if not mongo_url or not db_name:
        env_path = _Path(__file__).resolve().parent.parent / 'backend' / '.env'
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                if line.startswith('MONGO_URL=') and not mongo_url:
                    mongo_url = line.split('=', 1)[1].strip()
                elif line.startswith('DB_NAME=') and not db_name:
                    db_name = line.split('=', 1)[1].strip()
    if not mongo_url or not db_name:
        print('       ! MONGO_URL/DB_NAME not found, skipping seed reset')
        return 0

    async def _reset():
        client = AsyncIOMotorClient(mongo_url)
        try:
            mdb = client[db_name]
            updated = created = 0
            for em, (pw, role) in _PYTEST_SEED_PASSWORDS.items():
                h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()
                existing = await mdb.users.find_one({'email': em})
                if existing:
                    await mdb.users.update_one(
                        {'email': em}, {'$set': {'password': h}},
                    )
                    updated += 1
                else:
                    await mdb.users.insert_one({
                        'id': str(_uuid.uuid4()),
                        'email': em, 'password': h, 'role': role,
                        'mobile': '', 'storeId': '', 'storeName': '',
                        'assignedStores': [], 'assignedRetailHeads': [],
                        'createdAt': _dt.now(_tz.utc).isoformat(),
                    })
                    created += 1
            return updated, created
        finally:
            client.close()
    updated, created = _asyncio.run(_reset())
    print(f'       ✓ {updated} reset · {created} created (of {len(_PYTEST_SEED_PASSWORDS)})')
    return updated + created


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--prod-url', required=True)
    ap.add_argument('--email', required=True)
    ap.add_argument('--password', required=True)
    ap.add_argument('--preview-url', default='http://localhost:8001')
    ap.add_argument('--preview-email', default='admin@retailflow.com')
    ap.add_argument('--preview-password', default='admin123')
    ap.add_argument('--universal-password', default='preview123',
                    help='Sets this password (bcrypt-hashed) on every imported '
                         'user so admin can log into preview as any prod user.')
    ap.add_argument('--out', default='/tmp/prod_snapshot.json',
                    help='Write the scraped snapshot here even if --apply is set.')
    ap.add_argument('--apply', action='store_true',
                    help='Also POST the snapshot to preview /import (full wipe).')
    ap.add_argument('--dry-run', action='store_true',
                    help='With --apply, only compute changes; don\'t write.')
    args = ap.parse_args()

    t0 = time.time()
    snap = scrape_production(args.prod_url, args.email, args.password,
                             args.universal_password or None)
    elapsed = time.time() - t0
    print(f'\n[OK] Scraped {sum(snap["_meta"]["counts"].values())} rows in {elapsed:.1f}s')
    print('Counts:')
    for c, n in sorted(snap['_meta']['counts'].items(), key=lambda x: -x[1]):
        print(f'   {c:30s} {n:>6d}')

    # Always write the file as a safety net
    with open(args.out, 'w', encoding='utf-8') as fh:
        json.dump(snap, fh, default=str)
    print(f'\nSnapshot written to {args.out} ({len(json.dumps(snap, default=str)):,} bytes)')

    if not args.apply:
        print('\nSkipping apply (no --apply flag).')
        return 0

    res = apply_to_preview(args.preview_url, args.preview_email,
                           args.preview_password, snap, args.dry_run)
    print('\n[APPLIED]')
    print(json.dumps({
        'dryRun':         res.get('dryRun'),
        'totalWiped':     res.get('totalWiped'),
        'totalInserted':  res.get('totalInserted'),
        'inserted':       res.get('inserted'),
    }, indent=2))

    # Restore canonical test seed passwords so pytest keeps working
    if not args.dry_run:
        restore_pytest_seed_passwords(args.preview_url, args.preview_email,
                                      args.preview_password)
    return 0


if __name__ == '__main__':
    sys.exit(main())
