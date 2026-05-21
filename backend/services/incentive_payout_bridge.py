"""Bridge: promoter_monthly_incentives → promoter_payouts.

Used by:
  - The admin "Publish to Payouts" button (manual trigger, 3c-b path).
  - The head "Lock & Approve" action auto-publishes locked incentives (3c-a path).

For each `promoter_monthly_incentives` row with finalAmount > 0 and matching
the criteria (locked status, or whatever the caller specifies), we upsert
ONE `promoter_payouts` doc keyed by (incentiveMonth, promoterId, roleType,
source='incentive_calc'). Idempotent — re-publishing the same month won't
create duplicates (it updates the amount if it changed).

The downstream payout pipeline (PayMe → Manager Confirm → Accounts Excel →
Mark-as-Paid) is unchanged — the new payouts simply enter at the front in
state `awaiting_promoter`.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.database import db

logger = logging.getLogger(__name__)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _build_narration(inc: Dict[str, Any]) -> str:
    role = (inc.get('roleType') or 'promoter').replace('_', ' ').title()
    parts = [
        f"{role} Incentive — {inc.get('month', '')}",
    ]
    breakdown = inc.get('categoryBreakdown') or []
    cats = sorted({c.get('category') for c in breakdown if c.get('category')})
    if cats:
        parts.append('(' + ', '.join(cats[:4]) + ('+more' if len(cats) > 4 else '') + ')')
    return ' '.join(parts).strip()


async def publish_incentives_to_payouts(
    month: str,
    *,
    statuses: Optional[List[str]] = None,
    store_ids: Optional[List[str]] = None,
    actor_user_id: str = '',
    actor_email: str = '',
    only_role: Optional[str] = None,
) -> Dict[str, Any]:
    """Publish all matching `promoter_monthly_incentives` rows into payouts.

    Args:
      month: 'YYYY-MM'
      statuses: only consider incentive rows in these statuses (default
        ['Locked', 'Approved']). Pass ['Projected', 'Locked', 'Approved']
        to publish even projected.
      store_ids: restrict to these stores (head uses this).
      only_role: 'promoter' or 'store_manager'; default both.

    Returns counts: { published, updated, skipped, errors }.
    """
    if not month:
        return {'error': 'month required'}

    statuses = statuses or ['Locked', 'Approved']

    query: Dict[str, Any] = {
        'month': month,
        'status': {'$in': statuses},
        'finalAmount': {'$gt': 0},
    }
    if store_ids:
        query['storeId'] = {'$in': store_ids}
    if only_role:
        query['roleType'] = only_role

    incentives = await db.promoter_monthly_incentives.find(query, {'_id': 0}).to_list(length=5000)

    published = 0
    updated = 0
    skipped = 0
    errors: List[Dict[str, Any]] = []

    batch_id = f'incentive-{month}-{uuid.uuid4().hex[:8]}'

    for inc in incentives:
        try:
            role_type = inc.get('roleType') or 'promoter'

            # Resolve promoter info for the payout doc.
            # inc['promoterId'] is the canonical promoters.id (set by the
            # calc engine after resolving sales.promoterId=users.id → promoter).
            if role_type == 'promoter':
                promoter = await db.promoters.find_one(
                    {'id': inc['promoterId']}, {'_id': 0},
                )
                if not promoter:
                    skipped += 1
                    errors.append({
                        'promoterId': inc['promoterId'],
                        'error': 'Promoter master record not found',
                    })
                    continue
                promoter_user_id = promoter.get('userId', '')
                promoter_name = promoter.get('name', '')
                login_id = (promoter.get('email') or '').split('@')[0].upper()
            else:
                # Store manager — incentive row's promoterId IS the user.id
                mgr = await db.users.find_one(
                    {'id': inc['promoterId']}, {'_id': 0},
                )
                if not mgr:
                    skipped += 1
                    errors.append({
                        'promoterId': inc['promoterId'],
                        'error': 'Manager user record not found',
                    })
                    continue
                promoter_user_id = mgr['id']
                promoter_name = mgr.get('email', '').split('@')[0]
                login_id = mgr.get('email', '').split('@')[0].upper()

            narration = _build_narration(inc)
            amount = round(float(inc.get('finalAmount', 0)), 2)

            key = {
                'incentiveMonth': month,
                'incentivePromoterId': inc['promoterId'],
                'roleType': role_type,
                'source': 'incentive_calc',
            }
            existing = await db.promoter_payouts.find_one(key, {'_id': 0})

            now = _now()
            if existing:
                # Only update if amount changed AND not yet acted upon
                if existing.get('status') not in ('awaiting_promoter', 'awaiting_manager'):
                    skipped += 1
                    errors.append({
                        'promoterId': inc['promoterId'],
                        'error': f'Already in downstream state '
                                 f'"{existing.get("status")}" — not overwritten',
                    })
                    continue
                if abs(existing.get('amount', 0) - amount) < 0.01:
                    skipped += 1
                    continue
                await db.promoter_payouts.update_one(
                    key,
                    {'$set': {
                        'amount': amount,
                        'narration': narration,
                        'publishedReAt': now,
                        'publishedByName': actor_email,
                    }},
                )
                updated += 1
            else:
                doc = {
                    'id': str(uuid.uuid4()),
                    'promoterId': inc['promoterId'],
                    'promoterUserId': promoter_user_id,
                    'promoterName': promoter_name,
                    'promoterLoginId': login_id,
                    'storeId': inc.get('storeId', ''),
                    'storeName': inc.get('storeName', ''),
                    'narration': narration,
                    'amount': amount,
                    'status': 'awaiting_promoter',
                    'uploadedBy': actor_user_id,
                    'uploadedByName': actor_email,
                    'uploadedAt': now,
                    'uploadBatchId': batch_id,
                    # Bridge metadata — used by `key` for idempotency
                    'incentiveMonth': month,
                    'incentivePromoterId': inc['promoterId'],
                    'roleType': role_type,
                    'source': 'incentive_calc',
                    'incentiveAmount': amount,
                    'incentiveBreakdown': inc.get('categoryBreakdown', []),
                }
                await db.promoter_payouts.insert_one(doc)
                published += 1
        except Exception as exc:
            logger.exception('Bridge failed for incentive row: %s', exc)
            errors.append({
                'promoterId': inc.get('promoterId'),
                'error': str(exc),
            })

    return {
        'month': month,
        'batchId': batch_id,
        'published': published,
        'updated': updated,
        'skipped': skipped,
        'errors': errors[:50],
        'errorCount': len(errors),
    }
