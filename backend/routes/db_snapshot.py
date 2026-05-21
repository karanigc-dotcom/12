"""DB Snapshot — Export / Import / Push for production ↔ preview sync.

Purpose: before going live with big changes, mirror production master data
(stores · users · promoters · targets · brand master · etc.) onto preview so
every tagging / mapping / role-assignment can be eyeballed against the real
data before flipping a switch in production.

Flow:
  1.  PROD admin clicks "Push to Preview" — provides preview URL + a fresh
      admin JWT issued by preview. Prod's `/push` endpoint exports its own
      master data and POSTs the archive to preview's `/import`.
  2.  PREVIEW admin authenticates the inbound import with the JWT they
      generated, then `/import` wipes preview-side operational data + master
      data and replaces it with prod's snapshot.

The same `/export` and `/import` endpoints can also be used **manually** —
admin downloads the JSON file from prod and uploads it to preview.

Security:
  - All endpoints are `require_admin`.
  - The push endpoint does an outbound HTTPS POST to the target preview,
    using the admin's preview JWT — there is NO cross-env shared secret to
    leak. The token MUST be obtained by the same admin from the target env.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import aiohttp
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.database import db
from core.security import User, get_current_user, require_admin

logger = logging.getLogger(__name__)
router = APIRouter(tags=['DB Snapshot — Export / Import / Push'])

# ────────────────────────────────────────────────────────────────────────
# Collections handled by the snapshot
# ────────────────────────────────────────────────────────────────────────

# Master collections — INCLUDED in export, REPLACED on import
MASTER_COLLECTIONS = [
    'stores',
    'users',
    'promoters',
    'brands',             # Brand master
    'store_category_targets',
    'incentive_rules',
    'task_templates',
    'visit_checklist_items',
    'telegram_config',
    'ig_rules',
    'sap_items',          # Brand / SKU master from SAP
    'newsflash_messages',
]

# Operational collections WIPED on import (per choice 4c — full clean state).
# Note: master collections above are wiped first, then the snapshot data is
# inserted in their place — they appear here for documentation only.
OPERATIONAL_TO_WIPE = [
    'sales_transactions',
    'sales_upload_audit',
    'promoter_payouts',
    'promoter_monthly_incentives',
    'promoter_attendance',
    'promoter_audit_log',
    'mobile_audit_tasks',
    'mobile_inventory',
    'ig_activity',
    'ig_conversations',
    'ig_messages',
    'ig_screenshots',
    'ig_thread_replies',
    'ig_install_log',
    'submissions',
    'attendance_confirmations',
    'attendance_summaries',
    'store_visits',
    'leads',
    'location_pings',
    'failed_audit_resolutions',
    'po_scans',
    'po_learning',
    'ai_rule_sessions',
    'ai_chat_logs',
    'telegram_deliveries',
    'telegram_escalations',
    'telegram_link_codes',
    'push_subscriptions',
    'promoter_bank_details',
    'promoter_requests',
]


# ────────────────────────────────────────────────────────────────────────
# Models
# ────────────────────────────────────────────────────────────────────────

class PushRequest(BaseModel):
    targetUrl: str        # e.g. https://ig-automation-v2.preview.emergentagent.com
    targetToken: str      # preview-side admin JWT
    dryRun: bool = False


class ImportRequest(BaseModel):
    snapshot: Dict[str, Any]
    dryRun: bool = False


# ────────────────────────────────────────────────────────────────────────
# Export
# ────────────────────────────────────────────────────────────────────────

async def _build_snapshot() -> Dict[str, Any]:
    """Read every master collection into a JSON-safe dict."""
    snapshot: Dict[str, Any] = {
        '_meta': {
            'version': 1,
            'exportedAt': datetime.now(timezone.utc).isoformat(),
            'collections': MASTER_COLLECTIONS,
        },
        'collections': {},
    }
    for col in MASTER_COLLECTIONS:
        try:
            docs = await db[col].find({}, {'_id': 0}).to_list(length=100000)
            snapshot['collections'][col] = docs
        except Exception as exc:
            logger.warning('skip collection %s: %s', col, exc)
            snapshot['collections'][col] = []
    return snapshot


@router.get('/admin/db-snapshot/export')
async def export_snapshot(current_user: User = Depends(get_current_user)):
    """Return the master-data snapshot as JSON (admin only)."""
    require_admin(current_user)
    snap = await _build_snapshot()

    counts = {col: len(docs) for col, docs in snap['collections'].items()}
    snap['_meta']['counts'] = counts
    snap['_meta']['exportedByUserId'] = current_user.id
    snap['_meta']['exportedByEmail'] = current_user.email

    # Return as downloadable file
    payload = json.dumps(snap, default=str, ensure_ascii=False).encode('utf-8')
    fname = f'db-snapshot-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")}.json'
    return JSONResponse(
        content=snap,
        headers={'Content-Disposition': f'attachment; filename={fname}',
                 'X-Snapshot-Size-Bytes': str(len(payload))},
    )


# ────────────────────────────────────────────────────────────────────────
# Import
# ────────────────────────────────────────────────────────────────────────

async def _apply_snapshot(
    snapshot: Dict[str, Any],
    *,
    dry_run: bool,
    actor_email: str,
) -> Dict[str, Any]:
    """Wipe preview operational data + master collections, then bulk-insert
    the snapshot's master records.

    Returns counts: { wiped: {col: n}, inserted: {col: n}, kept: {col: n} }.
    """
    if not isinstance(snapshot, dict) or 'collections' not in snapshot:
        raise HTTPException(status_code=400, detail='Invalid snapshot format')

    incoming: Dict[str, List[Dict[str, Any]]] = snapshot.get('collections', {})

    # Safety: refuse if the incoming snapshot has ZERO admin users — that
    # would lock the importing admin out the moment they log out.
    incoming_users = incoming.get('users', [])
    if not any(u.get('role') == 'admin' for u in incoming_users):
        raise HTTPException(
            status_code=400,
            detail='Refusing to apply snapshot — it has no admin user. '
                   'Importing would lock you out of this environment.',
        )

    wiped: Dict[str, int] = {}
    inserted: Dict[str, int] = {}

    if dry_run:
        # Don't touch the DB; just compute what would happen.
        for col in OPERATIONAL_TO_WIPE + MASTER_COLLECTIONS:
            try:
                wiped[col] = await db[col].count_documents({})
            except Exception:
                wiped[col] = 0
        for col, docs in incoming.items():
            inserted[col] = len(docs)
        return {
            'dryRun': True, 'wiped': wiped, 'inserted': inserted,
            'message': 'No DB changes made. Set dryRun=false to apply.',
        }

    # 1. Wipe operational collections
    for col in OPERATIONAL_TO_WIPE:
        try:
            r = await db[col].delete_many({})
            wiped[col] = r.deleted_count
        except Exception as exc:
            logger.warning('wipe failed for %s: %s', col, exc)
            wiped[col] = 0

    # 2. Wipe + replace master collections
    for col in MASTER_COLLECTIONS:
        try:
            r = await db[col].delete_many({})
            wiped[col] = r.deleted_count
        except Exception as exc:
            logger.warning('wipe master %s: %s', col, exc)

        docs = incoming.get(col, [])
        if docs:
            try:
                # Strip any rogue _id from inbound docs
                for d in docs:
                    d.pop('_id', None)
                await db[col].insert_many(docs, ordered=False)
                inserted[col] = len(docs)
            except Exception as exc:
                logger.exception('insert %s: %s', col, exc)
                inserted[col] = 0
        else:
            inserted[col] = 0

    # 3. Record the import as an audit row
    await db.db_snapshot_audit.insert_one({
        'id': str(uuid.uuid4()),
        'direction': 'inbound',
        'snapshotMeta': snapshot.get('_meta', {}),
        'wiped': wiped,
        'inserted': inserted,
        'importedBy': actor_email,
        'importedAt': datetime.now(timezone.utc).isoformat(),
    })

    return {
        'dryRun': False,
        'wiped': wiped,
        'inserted': inserted,
        'totalWiped': sum(wiped.values()),
        'totalInserted': sum(inserted.values()),
        'snapshotExportedAt': snapshot.get('_meta', {}).get('exportedAt'),
        'snapshotExportedBy': snapshot.get('_meta', {}).get('exportedByEmail'),
    }


@router.post('/admin/db-snapshot/import')
async def import_snapshot(
    data: ImportRequest,
    current_user: User = Depends(get_current_user),
):
    """Apply a snapshot to THIS environment. Admin only."""
    require_admin(current_user)
    return await _apply_snapshot(
        data.snapshot,
        dry_run=data.dryRun,
        actor_email=current_user.email,
    )


@router.post('/admin/db-snapshot/import-file')
async def import_snapshot_file(
    file: UploadFile = File(...),
    dryRun: bool = False,
    current_user: User = Depends(get_current_user),
):
    """Upload a previously-downloaded snapshot file (.json). Admin only."""
    require_admin(current_user)
    if not file.filename or not file.filename.lower().endswith('.json'):
        raise HTTPException(status_code=400, detail='Upload must be a .json file')
    raw = await file.read()
    try:
        snap = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f'Invalid JSON: {exc}')

    return await _apply_snapshot(
        snap,
        dry_run=dryRun,
        actor_email=current_user.email,
    )


# ────────────────────────────────────────────────────────────────────────
# Push (cross-env automated)
# ────────────────────────────────────────────────────────────────────────

@router.post('/admin/db-snapshot/push')
async def push_to_target(
    data: PushRequest,
    current_user: User = Depends(get_current_user),
):
    """Production → Preview push: export THIS env's snapshot, POST it to
    the target environment's `/import` endpoint.

    The `targetToken` must be an admin JWT issued by the TARGET environment
    (the same human authenticated on both ends — no cross-env shared
    secrets needed).
    """
    require_admin(current_user)

    target_url = (data.targetUrl or '').rstrip('/')
    if not target_url.startswith(('http://', 'https://')):
        raise HTTPException(
            status_code=400,
            detail='targetUrl must start with http:// or https://',
        )
    if not data.targetToken:
        raise HTTPException(status_code=400, detail='targetToken is required')

    snap = await _build_snapshot()
    snap['_meta']['pushedFromUserId'] = current_user.id
    snap['_meta']['pushedFromEmail'] = current_user.email
    counts = {col: len(docs) for col, docs in snap['collections'].items()}
    snap['_meta']['counts'] = counts

    endpoint = f'{target_url}/api/admin/db-snapshot/import'

    try:
        async with aiohttp.ClientSession() as session:
            timeout = aiohttp.ClientTimeout(total=120)
            async with session.post(
                endpoint,
                json={'snapshot': snap, 'dryRun': data.dryRun},
                headers={'Authorization': f'Bearer {data.targetToken}'},
                timeout=timeout,
            ) as resp:
                body_text = await resp.text()
                try:
                    body = json.loads(body_text)
                except json.JSONDecodeError:
                    body = {'raw': body_text[:2000]}
                if resp.status >= 400:
                    raise HTTPException(
                        status_code=502,
                        detail={
                            'message': f'Target rejected push ({resp.status})',
                            'targetResponse': body,
                        },
                    )
    except aiohttp.ClientError as exc:
        raise HTTPException(
            status_code=502,
            detail=f'Could not reach target {target_url}: {exc}',
        )

    # Audit the outbound push on the SOURCE side too
    await db.db_snapshot_audit.insert_one({
        'id': str(uuid.uuid4()),
        'direction': 'outbound',
        'targetUrl': target_url,
        'counts': counts,
        'pushedBy': current_user.email,
        'pushedAt': datetime.now(timezone.utc).isoformat(),
        'dryRun': data.dryRun,
        'targetResult': body,
    })

    return {
        'targetUrl': target_url,
        'counts': counts,
        'targetResult': body,
    }


@router.get('/admin/db-snapshot/audit')
async def snapshot_audit(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
):
    """Recent snapshot import / push audit log. Admin only."""
    require_admin(current_user)
    limit = max(1, min(limit, 100))
    docs = await db.db_snapshot_audit.find(
        {}, {'_id': 0},
    ).sort('importedAt', -1).limit(limit).to_list(length=limit)
    # Some entries use pushedAt instead — return both sorted manually
    pushes = await db.db_snapshot_audit.find(
        {'direction': 'outbound'}, {'_id': 0},
    ).sort('pushedAt', -1).limit(limit).to_list(length=limit)
    all_entries = sorted(
        docs + pushes,
        key=lambda d: d.get('importedAt') or d.get('pushedAt') or '',
        reverse=True,
    )[:limit]
    return {'entries': all_entries}
