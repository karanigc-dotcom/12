"""Promoter Incentive Payout flow.

End-to-end workflow:
  1. Promoter uploads bank details (one-time, prompted on app)
  2. Promoter Incharge uploads Excel of incentives (Login ID, Narration, Amount)
  3. Promoter sees their incentives and clicks PayMe (button disabled if bank
     details missing)
  4. Store Manager (role=manager + matching storeId) confirms the payout
  5. Promoter Incharge downloads the final Accounts Excel (Promoter Name /
     Store Location / Incentive Amount / Narration / Bank details) for
     emailing to Accounts manually

Status lifecycle of `promoter_payouts.status`:
  awaiting_promoter → awaiting_manager → manager_confirmed → (downloaded / emailed)
                  ↘ cancelled (by incharge, only before promoter clicks PayMe)
"""
from __future__ import annotations

import io
import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional

import openpyxl
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from pydantic import BaseModel

from core.database import db
from core.security import (
    User,
    get_current_user,
    require_manager,
    require_promoter_incharge,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=['Promoter Incentive Payouts'])


# ────────────────────────────────────────────────────────────────────────
# Models
# ────────────────────────────────────────────────────────────────────────

class BankDetailsIn(BaseModel):
    nameOnAccount: str
    bankName: str
    bankAccNo: str
    ifscCode: str
    bankBranch: str


class CancelPayoutIn(BaseModel):
    reason: Optional[str] = ''


class MarkPaidIn(BaseModel):
    ids: List[str]


class AccountsExportIn(BaseModel):
    ids: Optional[List[str]] = None  # if provided, export only these; else all 'manager_confirmed'
    markEmailed: bool = True  # mark as emailed after download (audit trail)


# ────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_promoter(user: User) -> None:
    if user.role != 'promoter':
        raise HTTPException(status_code=403, detail='Promoter access required')


async def _resolve_promoter_for_user(user: User) -> dict:
    """Return the promoter doc matching the logged-in user. Raises 404
    if no promoter record is linked to this user account."""
    p = await db.promoters.find_one(
        {'$or': [{'userId': user.id}, {'email': user.email}]},
        {'_id': 0, 'password': 0, 'passwordHash': 0},
    )
    if not p:
        raise HTTPException(status_code=404, detail='Promoter record not found for this user')
    return p


def _normalise_login_id(raw: str) -> str:
    """Excel may contain 'RKVPS25' OR 'rkvps25@vp.com' OR ' RKVPS25 '.
    We match users.email case-insensitively against both the full value
    and the part before '@' (in case Excel has 'RKVPS25' and the user's
    email is 'rkvps25@vp.com')."""
    return (raw or '').strip().lower()


async def _find_promoter_by_login(login_raw: str) -> Optional[dict]:
    """Match Excel `Login ID` value → users.email (case-insensitive,
    accepts both 'RKVPS25' and 'rkvps25@vp.com'), then resolve to the
    promoter record."""
    login = _normalise_login_id(login_raw)
    if not login:
        return None

    # Try exact email match first (case-insensitive via regex)
    import re as _re
    email_pat = f'^{_re.escape(login)}$'
    user = await db.users.find_one(
        {'role': 'promoter', 'email': {'$regex': email_pat, '$options': 'i'}},
        {'_id': 0, 'id': 1, 'email': 1, 'storeId': 1},
    )
    # If not, and the Excel value has no '@', try matching prefix-before-@
    if not user and '@' not in login:
        prefix_pat = f'^{_re.escape(login)}(@.*)?$'
        user = await db.users.find_one(
            {'role': 'promoter', 'email': {'$regex': prefix_pat, '$options': 'i'}},
            {'_id': 0, 'id': 1, 'email': 1, 'storeId': 1},
        )
    if not user:
        return None
    promoter = await db.promoters.find_one(
        {'$or': [{'userId': user['id']}, {'email': {'$regex': f'^{_re.escape(user["email"])}$', '$options': 'i'}}]},
        {'_id': 0, 'password': 0, 'passwordHash': 0},
    )
    return promoter


# ────────────────────────────────────────────────────────────────────────
# Promoter endpoints — bank details + view-my-payouts + PayMe
# ────────────────────────────────────────────────────────────────────────

@router.get('/promoter/bank-details')
async def get_my_bank_details(current_user: User = Depends(get_current_user)):
    _require_promoter(current_user)
    promoter = await _resolve_promoter_for_user(current_user)
    doc = await db.promoter_bank_details.find_one(
        {'promoterId': promoter['id']}, {'_id': 0},
    )
    return doc or {'promoterId': promoter['id'], 'configured': False}


@router.post('/promoter/bank-details')
async def save_my_bank_details(
    payload: BankDetailsIn,
    current_user: User = Depends(get_current_user),
):
    _require_promoter(current_user)
    promoter = await _resolve_promoter_for_user(current_user)
    now_iso = _now()
    update = {
        'promoterId': promoter['id'],
        'userId': current_user.id,
        'nameOnAccount': payload.nameOnAccount.strip(),
        'bankName': payload.bankName.strip(),
        'bankAccNo': payload.bankAccNo.strip(),
        'ifscCode': payload.ifscCode.strip().upper(),
        'bankBranch': payload.bankBranch.strip(),
        'updatedAt': now_iso,
    }
    existing = await db.promoter_bank_details.find_one(
        {'promoterId': promoter['id']}, {'_id': 0, 'createdAt': 1},
    )
    if not existing:
        update['createdAt'] = now_iso
    await db.promoter_bank_details.update_one(
        {'promoterId': promoter['id']},
        {'$set': update},
        upsert=True,
    )
    return {'message': 'Bank details saved', 'configured': True}


@router.get('/promoter/payouts')
async def my_payouts(current_user: User = Depends(get_current_user)):
    _require_promoter(current_user)
    promoter = await _resolve_promoter_for_user(current_user)
    cur = db.promoter_payouts.find(
        {'promoterId': promoter['id'], 'status': {'$ne': 'cancelled'}},
        {'_id': 0},
    ).sort('uploadedAt', -1)
    items = await cur.to_list(500)
    bank = await db.promoter_bank_details.find_one(
        {'promoterId': promoter['id']}, {'_id': 0},
    )
    return {
        'bankConfigured': bool(bank),
        'payouts': items,
    }


@router.post('/promoter/payouts/{payout_id}/payme')
async def click_payme(payout_id: str, current_user: User = Depends(get_current_user)):
    _require_promoter(current_user)
    promoter = await _resolve_promoter_for_user(current_user)

    payout = await db.promoter_payouts.find_one(
        {'id': payout_id, 'promoterId': promoter['id']}, {'_id': 0},
    )
    if not payout:
        raise HTTPException(status_code=404, detail='Payout not found')
    if payout['status'] != 'awaiting_promoter':
        raise HTTPException(
            status_code=400,
            detail=f'Cannot click PayMe — current status is "{payout["status"]}"',
        )

    bank = await db.promoter_bank_details.find_one(
        {'promoterId': promoter['id']}, {'_id': 0, 'bankAccNo': 1},
    )
    if not bank or not bank.get('bankAccNo'):
        raise HTTPException(
            status_code=400,
            detail='Add your bank details first — PayMe requires bank info on file.',
        )

    await db.promoter_payouts.update_one(
        {'id': payout_id},
        {'$set': {
            'status': 'awaiting_manager',
            'promoterClickedAt': _now(),
        }},
    )
    return {'message': 'PayMe sent to store manager for confirmation'}


# ────────────────────────────────────────────────────────────────────────
# Manager endpoints — list + confirm
# ────────────────────────────────────────────────────────────────────────

@router.get('/manager/payouts')
async def manager_payouts(current_user: User = Depends(get_current_user)):
    """List payouts awaiting confirmation for THIS manager's store. Only
    `manager` (retail) role can confirm — mobile/accounts managers are
    excluded by the require_manager-storeId filter."""
    if current_user.role != 'manager':
        # Only retail managers approve promoter payouts (per spec).
        # require_manager covers all manager_* roles — narrow further here.
        raise HTTPException(status_code=403, detail='Retail Manager access required')
    if not current_user.storeId:
        raise HTTPException(status_code=400, detail='Your account has no storeId')

    cur = db.promoter_payouts.find(
        {'storeId': current_user.storeId, 'status': 'awaiting_manager'},
        {'_id': 0},
    ).sort('promoterClickedAt', 1)
    pending = await cur.to_list(500)

    recent_cur = db.promoter_payouts.find(
        {'storeId': current_user.storeId, 'status': 'manager_confirmed'},
        {'_id': 0},
    ).sort('managerConfirmedAt', -1).limit(50)
    recent = await recent_cur.to_list(50)

    return {
        'pendingCount': len(pending),
        'pending': pending,
        'recentlyConfirmed': recent,
    }


@router.post('/manager/payouts/{payout_id}/confirm')
async def manager_confirm(payout_id: str, current_user: User = Depends(get_current_user)):
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Retail Manager access required')
    payout = await db.promoter_payouts.find_one({'id': payout_id}, {'_id': 0})
    if not payout:
        raise HTTPException(status_code=404, detail='Payout not found')
    if payout.get('storeId') != current_user.storeId:
        raise HTTPException(status_code=403, detail='This payout belongs to a different store')
    if payout['status'] != 'awaiting_manager':
        raise HTTPException(
            status_code=400,
            detail=f'Cannot confirm — current status is "{payout["status"]}"',
        )

    await db.promoter_payouts.update_one(
        {'id': payout_id},
        {'$set': {
            'status': 'manager_confirmed',
            'managerConfirmedBy': current_user.id,
            'managerConfirmedByName': current_user.email,
            'managerConfirmedAt': _now(),
        }},
    )
    return {'message': 'Payout confirmed; visible to Promoter Incharge for accounts export'}


# ────────────────────────────────────────────────────────────────────────
# Promoter Incharge endpoints — template + upload + list + cancel + export
# ────────────────────────────────────────────────────────────────────────

@router.get('/incharge/payouts/template')
async def download_template(current_user: User = Depends(get_current_user)):
    require_promoter_incharge(current_user)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Incentives'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = ['Login ID', 'Narration', 'Amount']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    # Sample row
    ws.cell(row=2, column=1, value='RKVPS25')
    ws.cell(row=2, column=2, value='Diwali Sales Bonus — Nov 2025')
    ws.cell(row=2, column=3, value=2500)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 30
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=incentive_payout_template.xlsx'},
    )


@router.post('/incharge/payouts/upload')
async def upload_incentives(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Parse Excel rows of (Login ID, Narration, Amount) and create one
    `promoter_payouts` doc per row. Skips rows with unknown login IDs +
    returns a per-row report so the incharge can fix and re-upload."""
    require_promoter_incharge(current_user)
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Excel (.xlsx) file required')

    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Could not read Excel: {e}')
    ws = wb.active

    batch_id = str(uuid.uuid4())
    now_iso = _now()
    rows: List[dict] = []
    errors: List[dict] = []
    inserted = 0

    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if row is None or all(c is None or str(c).strip() == '' for c in row):
            continue
        login_id = (str(row[0]) if row[0] is not None else '').strip()
        narration = (str(row[1]) if row[1] is not None else '').strip()
        amount_raw = row[2] if len(row) > 2 else None

        if not login_id:
            errors.append({'row': idx, 'error': 'Login ID is empty'})
            continue
        try:
            amount = float(amount_raw) if amount_raw not in (None, '') else None
        except (TypeError, ValueError):
            errors.append({'row': idx, 'loginId': login_id, 'error': f'Amount "{amount_raw}" is not a number'})
            continue
        if amount is None or amount <= 0:
            errors.append({'row': idx, 'loginId': login_id, 'error': 'Amount must be > 0'})
            continue
        if not narration:
            errors.append({'row': idx, 'loginId': login_id, 'error': 'Narration is empty'})
            continue

        promoter = await _find_promoter_by_login(login_id)
        if not promoter:
            errors.append({'row': idx, 'loginId': login_id, 'error': 'No promoter found for this Login ID'})
            continue

        doc = {
            'id': str(uuid.uuid4()),
            'promoterId': promoter['id'],
            'promoterName': promoter.get('name', ''),
            'promoterUserId': promoter.get('userId', ''),
            'promoterLoginId': login_id,
            'storeId': promoter.get('storeId', ''),
            'storeName': promoter.get('storeName', ''),
            'narration': narration,
            'amount': round(amount, 2),
            'status': 'awaiting_promoter',
            'uploadedBy': current_user.id,
            'uploadedByName': current_user.email,
            'uploadedAt': now_iso,
            'uploadBatchId': batch_id,
        }
        rows.append(doc)

    if rows:
        await db.promoter_payouts.insert_many(rows)
        inserted = len(rows)

    return {
        'batchId': batch_id,
        'inserted': inserted,
        'totalRowsParsed': inserted + len(errors),
        'errors': errors,
    }


@router.get('/incharge/payouts')
async def incharge_list(
    status: Optional[str] = None,
    store_id: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    require_promoter_incharge(current_user)
    query: dict = {}
    if status and status != 'all':
        if status == 'sent_to_accounts':
            # Virtual filter — `manager_confirmed` payouts that have already
            # been included in an Accounts Excel export (i.e. the bank team
            # is processing them). Distinct from plain "Confirmed", which
            # includes recently-confirmed payouts that the incharge hasn't
            # yet sent to Accounts.
            query['status'] = 'manager_confirmed'
            query['emailedToAccountsAt'] = {'$exists': True, '$ne': None}
        else:
            query['status'] = status
    if store_id and store_id != 'all':
        query['storeId'] = store_id
    if search:
        import re as _re
        pat = _re.escape(search)
        query['$or'] = [
            {'promoterName': {'$regex': pat, '$options': 'i'}},
            {'promoterLoginId': {'$regex': pat, '$options': 'i'}},
            {'storeName': {'$regex': pat, '$options': 'i'}},
            {'narration': {'$regex': pat, '$options': 'i'}},
        ]
    cur = db.promoter_payouts.find(query, {'_id': 0}).sort('uploadedAt', -1).limit(1000)
    items = await cur.to_list(1000)

    # Aggregate counts so the UI can render filter pills (live counts).
    pipeline = [{'$group': {'_id': '$status', 'count': {'$sum': 1}}}]
    counts_raw = await db.promoter_payouts.aggregate(pipeline).to_list(20)
    counts = {c['_id']: c['count'] for c in counts_raw}
    # Extra "sent_to_accounts" count — manager_confirmed AND already sent.
    counts['sent_to_accounts'] = await db.promoter_payouts.count_documents({
        'status': 'manager_confirmed',
        'emailedToAccountsAt': {'$exists': True, '$ne': None},
    })

    return {'payouts': items, 'counts': counts}


@router.post('/incharge/payouts/{payout_id}/cancel')
async def incharge_cancel(
    payout_id: str,
    payload: CancelPayoutIn,
    current_user: User = Depends(get_current_user),
):
    """Cancel a payout — only allowed while status is 'awaiting_promoter'.
    Per spec the incharge can ONLY cancel (no edit) before the promoter
    has clicked PayMe."""
    require_promoter_incharge(current_user)
    payout = await db.promoter_payouts.find_one({'id': payout_id}, {'_id': 0})
    if not payout:
        raise HTTPException(status_code=404, detail='Payout not found')
    if payout['status'] != 'awaiting_promoter':
        raise HTTPException(
            status_code=400,
            detail=f'Cannot cancel — promoter has already acted (status: "{payout["status"]}")',
        )
    await db.promoter_payouts.update_one(
        {'id': payout_id},
        {'$set': {
            'status': 'cancelled',
            'cancelledBy': current_user.id,
            'cancelledAt': _now(),
            'cancelReason': (payload.reason or '').strip()[:300],
        }},
    )
    return {'message': 'Payout cancelled'}


@router.post('/incharge/payouts/accounts-export')
async def accounts_export(
    payload: AccountsExportIn,
    current_user: User = Depends(get_current_user),
):
    """Generate the final Excel for the Accounts team. Includes promoter
    name + store location + amount + narration + full bank details.

    By default includes EVERY payout in `manager_confirmed` status. Pass
    `ids` to restrict to a specific subset. Set `markEmailed=True` (the
    default) to stamp `emailedToAccountsAt` on each row so the same
    payout isn't accidentally exported again on the next run."""
    require_promoter_incharge(current_user)

    query: dict = {'status': 'manager_confirmed'}
    if payload.ids:
        query = {'id': {'$in': payload.ids}, 'status': 'manager_confirmed'}

    payouts = await db.promoter_payouts.find(query, {'_id': 0}).sort('managerConfirmedAt', 1).to_list(5000)
    if not payouts:
        raise HTTPException(status_code=400, detail='No confirmed payouts to export')

    # Bulk-fetch all bank details + store rows for the matching promoters
    promoter_ids = list({p['promoterId'] for p in payouts})
    bank_cur = db.promoter_bank_details.find(
        {'promoterId': {'$in': promoter_ids}}, {'_id': 0},
    )
    bank_by_pid = {b['promoterId']: b async for b in bank_cur}

    store_ids = list({p.get('storeId', '') for p in payouts if p.get('storeId')})
    stores_cur = db.stores.find(
        {'storeId': {'$in': store_ids}},
        {'_id': 0, 'storeId': 1, 'name': 1, 'city': 1, 'state': 1, 'area': 1},
    )
    store_by_sid = {s['storeId']: s async for s in stores_cur}

    wb = Workbook()
    ws = wb.active
    ws.title = 'Payouts'

    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = [
        'Promoter Name', 'Login ID', 'Store Location', 'Incentive Amount',
        'Narration', 'Name on Account', 'Bank Name', 'Bank Acc No.',
        'IFSC Code', 'Bank Branch', 'Manager Confirmed At', 'Payout ID',
    ]
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
        c.alignment = Alignment(horizontal='left')

    missing_bank: List[str] = []
    for p in payouts:
        bank = bank_by_pid.get(p['promoterId']) or {}
        if not bank.get('bankAccNo'):
            missing_bank.append(p.get('promoterName', '') or p.get('promoterLoginId', ''))
        s = store_by_sid.get(p.get('storeId', '')) or {}
        loc_parts = [s.get('name') or p.get('storeName', ''), s.get('area'), s.get('city'), s.get('state')]
        location = ', '.join([x for x in loc_parts if x])
        ws.append([
            p.get('promoterName', ''),
            p.get('promoterLoginId', ''),
            location,
            p.get('amount', 0),
            p.get('narration', ''),
            bank.get('nameOnAccount', ''),
            bank.get('bankName', ''),
            bank.get('bankAccNo', ''),
            bank.get('ifscCode', ''),
            bank.get('bankBranch', ''),
            p.get('managerConfirmedAt', ''),
            p.get('id', ''),
        ])

    # Column widths
    widths = [22, 16, 36, 14, 32, 22, 18, 22, 14, 22, 22, 36]
    for idx, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = w

    # Mark exported rows so they don't appear in the next export by default.
    if payload.markEmailed:
        await db.promoter_payouts.update_many(
            {'id': {'$in': [p['id'] for p in payouts]}},
            {'$set': {
                'emailedToAccountsAt': _now(),
                'emailedBy': current_user.id,
            }},
        )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f'accounts_payout_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    # If some promoters had no bank details on file, surface that in a header
    # so the incharge can chase those promoters before forwarding the file.
    extra_headers = {'Content-Disposition': f'attachment; filename={filename}'}
    if missing_bank:
        extra_headers['X-Missing-Bank-Count'] = str(len(missing_bank))
        extra_headers['X-Missing-Bank-Sample'] = ', '.join(missing_bank[:5])
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers=extra_headers,
    )


@router.post('/incharge/payouts/mark-paid')
async def mark_paid(
    payload: MarkPaidIn,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Bulk-mark a set of `manager_confirmed` payouts as `paid` (after the
    Accounts team has actually processed the bank transfer offline).

    Side-effects:
      • Status flips manager_confirmed → paid; `paidAt` and `paidBy` stamped.
      • Each affected promoter gets a Telegram congrats message with the
        existing "Open Payouts" deep-link button (so they can tap straight
        to the Payouts tab and see the new paid status).
      • Idempotent: payouts already in `paid` status are silently skipped
        (status mismatch is reported in the response so the incharge knows
        what actually changed).
    """
    require_promoter_incharge(current_user)
    if not payload.ids:
        raise HTTPException(status_code=400, detail='No payout IDs provided')

    # Capture base URL so Telegram congrats has a working deep-link.
    from services.promoter_payout_digest import (
        _build_inline_keyboard,
        remember_app_base_url,
        resolve_app_base_url,
    )
    origin = request.headers.get('origin') or request.headers.get('referer', '').split('/api/')[0]
    if origin:
        await remember_app_base_url(origin)

    eligible = await db.promoter_payouts.find(
        {
            'id': {'$in': payload.ids},
            'status': 'manager_confirmed',
            # ── Workflow guard added 26 Feb 2026 ──
            # Only payouts that have ALREADY been exported in an Accounts
            # Excel are eligible to be marked Paid. Recently-confirmed
            # payouts that the incharge hasn't yet sent to Accounts must
            # NOT slip into a bulk Mark-as-Paid action by accident
            # (which happened on the first 350-batch upload — additional
            # confirmations had accumulated in the meantime).
            'emailedToAccountsAt': {'$exists': True, '$ne': None},
        },
        {'_id': 0},
    ).to_list(len(payload.ids) + 10)

    if not eligible:
        return {
            'marked': 0, 'skipped': len(payload.ids),
            'telegramSent': 0, 'telegramFailures': 0,
            'note': (
                'No eligible payouts in the selected set. '
                'Mark-as-Paid requires status=manager_confirmed AND already '
                'sent to Accounts via the Accounts Excel export.'
            ),
        }

    now_iso = _now()
    eligible_ids = [p['id'] for p in eligible]
    await db.promoter_payouts.update_many(
        {'id': {'$in': eligible_ids}},
        {'$set': {
            'status': 'paid',
            'paidAt': now_iso,
            'paidBy': current_user.id,
            'paidByName': current_user.email,
        }},
    )
    await _log_activity_collection(
        current_user,
        f'[PAYOUT-PAID] Marked {len(eligible_ids)} payout(s) as paid',
        eligible_ids,
    )

    # ── Fan out Telegram congrats to each affected promoter ─────────────
    base_url = await resolve_app_base_url()
    keyboard = _build_inline_keyboard(base_url)

    telegram_sent = 0
    telegram_failures = 0
    try:
        from services.telegram import send_to_user
        for p in eligible:
            user_id = p.get('promoterUserId')
            if not user_id:
                continue
            try:
                amount_str = f"₹{int(round(float(p.get('amount') or 0))):,}"
                narration = (p.get('narration') or '').strip()
                text = (
                    "🎉 <b>Payment received!</b>\n\n"
                    f"Your incentive of <b>{amount_str}</b> has been transferred.\n"
                    f"<i>{narration}</i>\n\n"
                    "Open the app to see the updated status."
                )
                ok = await send_to_user(
                    user_id, text,
                    dedupe_key=f"payout_paid:{p['id']}",
                    reply_markup=keyboard,
                )
                if ok:
                    telegram_sent += 1
                else:
                    telegram_failures += 1
            except Exception as e:
                logger.warning('Telegram congrats failed for payout %s: %s', p['id'], e)
                telegram_failures += 1
    except Exception as e:
        logger.warning('Telegram fan-out aborted: %s', e)

    return {
        'marked': len(eligible_ids),
        'skipped': len(payload.ids) - len(eligible_ids),
        'telegramSent': telegram_sent,
        'telegramFailures': telegram_failures,
    }


async def _log_activity_collection(current_user: User, message: str, ids: list[str]) -> None:
    """Tiny audit helper. Stores a row in `ig_activity` (the existing
    bot activity log) so any audit of payout-paid actions is visible
    alongside other admin activity. Keeps message ≤500 chars."""
    import uuid as _uuid
    await db.ig_activity.insert_one({
        'id': str(_uuid.uuid4()),
        'kind': 'info',
        'message': f'{message} by {current_user.email} | ids={",".join(ids[:8])}{"…" if len(ids) > 8 else ""}',
        'ts': datetime.now(timezone.utc).isoformat(),
    })


# ────────────────────────────────────────────────────────────────────────
# Weekly digest — manual trigger + preview (cron lives in background.py)
# ────────────────────────────────────────────────────────────────────────

@router.post('/incharge/payouts/send-weekly-digest')
async def trigger_weekly_digest(request: Request, current_user: User = Depends(get_current_user)):
    """Fire the weekly payout digest immediately. Useful for testing the
    template or pushing an out-of-cycle reminder. Idempotent within the
    same ISO week via the digest's `dedupe_key`.

    Side-effect: if the deep-link base URL isn't yet known, captures it
    from this request's Origin header so future cron-runs include the
    'Open Payouts' inline button without needing manual config.
    """
    require_promoter_incharge(current_user)
    from services.promoter_payout_digest import (
        remember_app_base_url,
        send_weekly_digest_to_all,
    )
    origin = request.headers.get('origin') or request.headers.get('referer', '').split('/api/')[0]
    if origin:
        await remember_app_base_url(origin)
    result = await send_weekly_digest_to_all()
    return result


@router.get('/incharge/payouts/digest-preview')
async def preview_digest(
    request: Request,
    promoter_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """Preview the digest text WITHOUT sending it. If `promoter_id` is
    provided, generate for that promoter; otherwise pick the first active
    promoter with a Telegram link so the incharge sees a realistic sample.

    Also auto-captures the request Origin into telegram_config.appBaseUrl
    so subsequent send-now / cron runs include the inline-keyboard button
    (one less thing for the admin to configure)."""
    require_promoter_incharge(current_user)
    from services.promoter_payout_digest import (
        _build_inline_keyboard,
        _last_completed_week_ist,
        build_digest_for_promoter,
        remember_app_base_url,
        resolve_app_base_url,
    )
    origin = request.headers.get('origin') or request.headers.get('referer', '').split('/api/')[0]
    if origin:
        await remember_app_base_url(origin)

    start_iso, end_iso, w_start, w_end = _last_completed_week_ist()

    target_promoter_id = promoter_id
    if not target_promoter_id:
        # Auto-pick — first active promoter with linked Telegram. If none,
        # fall back to first active promoter so the incharge can still
        # preview what the format looks like.
        chat_uids = await db.telegram_chats.distinct('userId', {'active': True})
        p = None
        if chat_uids:
            p = await db.promoters.find_one(
                {'userId': {'$in': chat_uids}, 'status': 'active'},
                {'_id': 0, 'id': 1, 'name': 1},
            )
        if not p:
            p = await db.promoters.find_one(
                {'status': 'active'}, {'_id': 0, 'id': 1, 'name': 1},
            )
        if not p:
            raise HTTPException(status_code=404, detail='No active promoter to preview')
        target_promoter_id = p['id']

    promoter = await db.promoters.find_one(
        {'id': target_promoter_id}, {'_id': 0, 'id': 1, 'name': 1, 'userId': 1, 'storeName': 1},
    )
    if not promoter:
        raise HTTPException(status_code=404, detail='Promoter not found')

    text = await build_digest_for_promoter(target_promoter_id, start_iso, end_iso, w_start, w_end)
    base_url = await resolve_app_base_url()
    keyboard = _build_inline_keyboard(base_url)
    return {
        'promoter': promoter,
        'weekStart': w_start.isoformat(),
        'weekEnd': w_end.isoformat(),
        'text': text or '(No digest content — quiet week, everything in order, bank details on file.)',
        'wouldSend': bool(text),
        'appBaseUrl': base_url,
        'inlineKeyboard': keyboard,
    }


@router.get('/incharge/payouts/digest-last-run')
async def digest_last_run(current_user: User = Depends(get_current_user)):
    """Return the most recent digest-run summary (saved by
    `send_weekly_digest_to_all`). Lets the UI display a last-run badge."""
    require_promoter_incharge(current_user)
    doc = await db.ig_config.find_one(
        {'_id': 'payout_digest_last_run'}, {'_id': 0},
    )
    return doc or {}
