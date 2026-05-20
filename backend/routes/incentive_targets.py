"""Store × Category × Month target storage.

Used by:
  - The Phase-1 incentive calc engine (rule pattern #6: target-gate — SM bonus
    only if their category target is met).
  - Manager/Head/Admin MIS dashboards (TGT vs ACH, future Phase-B work).

Schema (one doc per storeId × category × month):
  { id, storeId, category, month (YYYY-MM),
    targetQty: float, targetValue: float,
    uploadedByUserId, uploadedAt, source: 'excel'|'manual' }

Excel template columns (admin downloads, fills, uploads):
  StoreId | Category | Month | TargetQty | TargetValue
"""
from __future__ import annotations

import io
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

import openpyxl
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel

from core.database import db
from core.security import User, get_current_user, require_admin

logger = logging.getLogger(__name__)
router = APIRouter(tags=['Incentive Targets'])


class TargetRow(BaseModel):
    storeId: str
    category: str
    month: str
    targetQty: float
    targetValue: float


# ─── Upload template ──────────────────────────────────────────────
@router.get('/admin/targets/template')
async def download_targets_template(current_user: User = Depends(get_current_user)):
    """Admin downloads an Excel template to fill targets."""
    require_admin(current_user)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Targets'
    headers = ['StoreId', 'Category', 'Month', 'TargetQty', 'TargetValue']
    ws.append(headers)
    for col_idx, _ in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1f2937')
    # Sample row
    ws.append(['STR001', 'COOLING PRODUCTS', '2026-03', 50, 1500000])
    ws.append(['STR001', 'HOME APPLIANCES', '2026-03', 30, 900000])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=targets_template.xlsx'},
    )


# ─── Upload (replace by storeId+category+month) ───────────────────
@router.post('/admin/targets/upload')
async def upload_targets(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Admin uploads a filled-in targets Excel.

    Upserts by (storeId, category, month). Returns per-row error report."""
    require_admin(current_user)
    if not file.filename or not file.filename.lower().endswith('.xlsx'):
        raise HTTPException(status_code=400, detail='Upload must be a .xlsx file')

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail='Empty file')

    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f'Could not open Excel: {exc}')

    ws = wb.active
    rows = list(ws.iter_rows(min_row=2, values_only=True))

    inserted = 0
    errors: List[dict] = []
    months = set()

    now = datetime.now(timezone.utc).isoformat()

    for idx, row in enumerate(rows, start=2):
        if not any(row):
            continue
        try:
            store_id = str(row[0] or '').strip()
            category = str(row[1] or '').strip().upper()
            month = str(row[2] or '').strip()
            qty = float(row[3] or 0)
            value = float(row[4] or 0)

            if not store_id or not category:
                errors.append({'row': idx, 'error': 'Missing StoreId or Category'})
                continue
            if not re.match(r'^\d{4}-\d{2}$', month):
                errors.append({'row': idx, 'error': f'Bad month format: {month!r} (need YYYY-MM)'})
                continue

            await db.store_category_targets.update_one(
                {'storeId': store_id, 'category': category, 'month': month},
                {'$set': {
                    'storeId': store_id,
                    'category': category,
                    'month': month,
                    'targetQty': qty,
                    'targetValue': value,
                    'uploadedByUserId': current_user.id,
                    'uploadedAt': now,
                    'source': 'excel',
                },
                 '$setOnInsert': {'id': str(uuid.uuid4())}},
                upsert=True,
            )
            inserted += 1
            months.add(month)
        except Exception as exc:
            errors.append({'row': idx, 'error': str(exc)})

    return {
        'ingested': inserted,
        'errorRows': len(errors),
        'errors': errors[:100],
        'months': sorted(months),
    }


# ─── List / filter ────────────────────────────────────────────────
@router.get('/admin/targets')
async def list_targets(
    month: Optional[str] = None,
    storeId: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    query = {}
    if month:
        if not re.match(r'^\d{4}-\d{2}$', month):
            raise HTTPException(status_code=400, detail='month must be YYYY-MM')
        query['month'] = month
    if storeId:
        query['storeId'] = storeId
    docs = await db.store_category_targets.find(
        query, {'_id': 0},
    ).sort([('month', -1), ('storeId', 1), ('category', 1)]).to_list(length=5000)
    return {'targets': docs, 'count': len(docs)}


# ─── Single upsert (form-based, no Excel) ─────────────────────────
@router.post('/admin/targets')
async def upsert_target(
    data: TargetRow,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    if not re.match(r'^\d{4}-\d{2}$', data.month):
        raise HTTPException(status_code=400, detail='month must be YYYY-MM')
    res = await db.store_category_targets.update_one(
        {'storeId': data.storeId, 'category': data.category.upper(), 'month': data.month},
        {'$set': {
            'storeId': data.storeId,
            'category': data.category.upper(),
            'month': data.month,
            'targetQty': data.targetQty,
            'targetValue': data.targetValue,
            'uploadedByUserId': current_user.id,
            'uploadedAt': datetime.now(timezone.utc).isoformat(),
            'source': 'manual',
        }, '$setOnInsert': {'id': str(uuid.uuid4())}},
        upsert=True,
    )
    return {'success': True, 'upserted': bool(res.upserted_id), 'modified': res.modified_count}


@router.delete('/admin/targets/{storeId}/{category}/{month}')
async def delete_target(
    storeId: str, category: str, month: str,
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    res = await db.store_category_targets.delete_one(
        {'storeId': storeId, 'category': category.upper(), 'month': month}
    )
    return {'deleted': res.deleted_count}
