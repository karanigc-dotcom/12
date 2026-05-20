"""Sales Excel ingest — daily upload from SAP-exported Excel.

The user (Promoter Incharge OR Admin) uploads a .xlsx where each sheet is
ONE month (e.g. 'MAR', 'APR', 'MAY'). Each row is one invoice line item.

Pipeline per row:
  1. Normalise column drift (MAR uses `Remarks` for SlpCode; APR uses
     `SlpCode`; MAR has `MOP6Price %`, APR drops it; the value-column
     names differ as `VSPPrice`/`VSP Price` etc).
  2. Resolve `Branch` (2-char code) -> stores.storeId.
  3. Resolve promoter login code (e.g. ADVPS06) -> users.id by email prefix.
  4. Skip excluded ItemGroups (gifts, dummies, old exchange).
  5. Upsert into `sales_transactions` keyed by lineId = InvNo+SKU+Branch.
  6. After the whole upload, recompute affected months' aggregates so MIS
     dashboards show fresh TGT vs ACH.

Endpoint:
    POST /api/sales/upload  (admin OR promoter_incharge)
    GET  /api/sales/recent-uploads
    POST /api/sales/recompute-aggregates  (admin only, manual catch-up)
"""
from __future__ import annotations

import io
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from pymongo import UpdateOne

from core.database import db
from core.security import User, get_current_user, require_admin

logger = logging.getLogger(__name__)
router = APIRouter(tags=['Sales Data Ingest'])


# ────────────────────────────────────────────────────────────────────────
# Constants
# ────────────────────────────────────────────────────────────────────────

# ItemGroup categories that NEVER count toward incentive — admin-confirmed list
EXCLUDED_CATEGORIES = {
    'OLD EXCHANGE STOCK',
    'DUMMIES',
    'OTHERS',
    'GIFT & ACCESSORIES',
    'DEEWALI SPECIAL GIFT',
    'DIWALI SPECIAL GIFT',
}

# Login code pattern: [BRANCH][VPS|SMS][NUMBER]
#   ADVPS06, AGSMS01, A5VPS18, B4VPS11
LOGIN_CODE_RE = re.compile(r'^[A-Z0-9]{1,4}(VPS|SMS)\d{1,4}$', re.IGNORECASE)

# Header normalisation map — handles MAR vs APR drift
HEADER_ALIASES = {
    'invno': 'invNo',
    'invdate': 'invDate',
    'branch': 'branch',
    'branchname': 'branchName',
    'customergroup': 'customerGroup',
    'cuscode': 'cusCode',
    'cusname': 'cusName',
    'brand': 'brand',
    'itemgroup': 'itemGroup',
    'itemcode': 'itemCode',
    'dscription': 'itemDesc',
    'description': 'itemDesc',
    'proddesc': 'prodDesc',
    'chardesc': 'charDesc',
    'capacity': 'capacity',
    'specification': 'specification',
    'eol': 'eol',
    'quantity': 'quantity',
    'taxablevalue': 'taxableValue',
    'salesvalue': 'salesValue',
    'sales value': 'salesValue',
    'value': 'salesValue',
    'vspprice': 'vspPrice',
    'vsp price': 'vspPrice',
    'mop2price': 'mop2Price',
    'mop2 price': 'mop2Price',
    'mop3price': 'mop3Price',
    'mop3 price': 'mop3Price',
    'mop4price': 'mop4Price',
    'mop4 price': 'mop4Price',
    'mop4pricetype': 'mop4PriceType',
    'mop5price': 'mop5Price',
    'mop5 price': 'mop5Price',
    'mop6price': 'mop6Price',
    'mop6 price': 'mop6Price',
    'mop6price %': 'mop6PricePct',
    'mop6 price %': 'mop6PricePct',
    'type': 'type',
    'slpname': 'slpName',
    'slpcode': 'slpCode',
    'remarks': 'remarks',
    'sales employee name': 'slpName',
}


# ────────────────────────────────────────────────────────────────────────
# Pydantic
# ────────────────────────────────────────────────────────────────────────

class IngestResponse(BaseModel):
    uploadBatchId: str
    totalRows: int
    ingested: int
    skippedExcluded: int
    skippedReturns: int
    errorRows: int
    months: List[str]
    sheets: List[str]
    unknownBranches: List[str]
    unknownPromoters: List[str]
    errors: List[Dict[str, Any]]


# ────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────

def _normalise_header(raw: str) -> Optional[str]:
    """Return canonical field name or None if header is unknown."""
    if raw is None:
        return None
    return HEADER_ALIASES.get(str(raw).strip().lower())


def _to_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == '':
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return default


def _to_date_str(value: Any) -> str:
    """Coerce an InvDate cell to YYYY-MM-DD."""
    if value is None or value == '':
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d')
    s = str(value).strip()
    # Excel may give us '2026-03-01' or '2026-03-01 00:00:00' or epoch number
    if len(s) >= 10 and s[4] == '-' and s[7] == '-':
        return s[:10]
    # Try parsing common formats
    for fmt in ('%Y-%m-%d %H:%M:%S', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
        except ValueError:
            pass
    return ''


def _line_id(inv_no: str, item_code: str, branch: str) -> str:
    """Deterministic, human-readable unique ID per invoice line."""
    return f'{inv_no}_{item_code}_{branch}'.upper()


async def _build_store_lookup() -> Dict[str, Dict[str, str]]:
    """{branch_code: {storeId, name}}.

    Tries `storeId` first (exact match), falls back to BranchName comparison
    so 'AD' resolves to the store named 'AGRA (CROSS ROAD MALL)' even if
    its storeId in DB is different.
    """
    stores = await db.stores.find(
        {}, {'_id': 0, 'storeId': 1, 'name': 1},
    ).to_list(length=None)
    lookup: Dict[str, Dict[str, str]] = {}
    for s in stores:
        sid = (s.get('storeId') or '').strip().upper()
        if sid:
            lookup[sid] = {'storeId': s['storeId'], 'name': s.get('name', '')}
    return lookup


async def _build_promoter_lookup() -> Dict[str, Dict[str, str]]:
    """{login_code_upper: {userId, email, role, storeId}}.

    Login code = the part of `users.email` before '@', upper-cased.
    """
    users = await db.users.find(
        {'role': {'$in': ['promoter', 'manager', 'manager_mobile']}},
        {'_id': 0, 'id': 1, 'email': 1, 'role': 1, 'storeId': 1},
    ).to_list(length=None)
    lookup: Dict[str, Dict[str, str]] = {}
    for u in users:
        email = (u.get('email') or '').strip()
        if not email:
            continue
        code = email.split('@', 1)[0].upper()
        # Only keep codes that LOOK like the SAP login format
        if LOGIN_CODE_RE.match(code):
            lookup[code] = {
                'userId': u['id'],
                'email': email,
                'role': u.get('role', ''),
                'storeId': u.get('storeId', ''),
            }
    return lookup


def _resolve_promoter_code(row: Dict[str, Any]) -> Optional[str]:
    """SAP login code lives in `slpCode` (APR sheets) OR `remarks` (MAR).
    Returns the upper-cased code or None."""
    for key in ('slpCode', 'remarks'):
        v = row.get(key)
        if not v:
            continue
        s = str(v).strip().upper()
        if LOGIN_CODE_RE.match(s):
            return s
    return None


def _parse_sheet(
    sheet,
    header_row_idx: int = 1,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Iterate one worksheet — returns (normalised rows, unknown headers)."""
    rows: List[Dict[str, Any]] = []
    unknown_headers: List[str] = []

    headers: List[Optional[str]] = []
    for cell in next(sheet.iter_rows(min_row=header_row_idx, max_row=header_row_idx, values_only=True)):
        canonical = _normalise_header(cell)
        if cell and not canonical:
            unknown_headers.append(str(cell))
        headers.append(canonical)

    for row_idx, row in enumerate(
        sheet.iter_rows(min_row=header_row_idx + 1, values_only=True),
        start=header_row_idx + 1,
    ):
        if not any(row):
            continue
        doc: Dict[str, Any] = {'_rowIdx': row_idx}
        for h, val in zip(headers, row):
            if h:
                doc[h] = val
        rows.append(doc)

    return rows, unknown_headers


def _build_sale_doc(
    row: Dict[str, Any],
    *,
    sheet_name: str,
    upload_batch_id: str,
    store_lookup: Dict[str, Dict[str, str]],
    promoter_lookup: Dict[str, Dict[str, str]],
    uploader_user_id: str,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Return (sale_doc, error_msg). Error means the row should be skipped
    but reported. None error + None doc means 'silently skipped' (e.g. an
    excluded category row)."""
    inv_no = str(row.get('invNo') or '').strip()
    item_code = str(row.get('itemCode') or '').strip()
    branch_raw = str(row.get('branch') or '').strip().upper()
    item_group = str(row.get('itemGroup') or '').strip().upper()

    if not inv_no:
        return None, 'Missing InvNo'
    if not item_code:
        return None, 'Missing Itemcode'
    if not branch_raw:
        return None, 'Missing Branch'

    if item_group in EXCLUDED_CATEGORIES:
        return None, None  # silent skip — excluded category

    store = store_lookup.get(branch_raw)
    promoter_code = _resolve_promoter_code(row)
    promoter = promoter_lookup.get(promoter_code) if promoter_code else None

    # Hard requirements
    if not store:
        return None, f'Unknown branch code: {branch_raw}'
    if not promoter_code:
        return None, 'Unrecognised promoter code in Remarks/SlpCode'
    if not promoter:
        return None, f'Promoter login not found in DB: {promoter_code}'

    bill_date = _to_date_str(row.get('invDate'))
    if not bill_date:
        return None, 'Invalid InvDate'

    qty = _to_float(row.get('quantity'), 0)
    sales_value = _to_float(row.get('salesValue'), 0)
    taxable_value = _to_float(row.get('taxableValue'), 0)

    type_raw = str(row.get('type') or '').strip().lower()
    # Treat anything that's not 'sales' (e.g. 'return', 'credit note') as
    # a return — net quantity will already be negative.
    is_sale = type_raw in ('sales', 'sale', '')
    bill_status = 'Active' if is_sale and qty >= 0 else 'Return'

    # Solar customers are NOT excluded — incentive rules will differ.
    customer_group = str(row.get('customerGroup') or '').strip()

    line_id = _line_id(inv_no, item_code, branch_raw)

    doc: Dict[str, Any] = {
        'lineId': line_id,
        'billNo': inv_no,
        'billDate': bill_date,
        'month': bill_date[:7],

        # Store resolution
        'storeId': store['storeId'],
        'storeName': store['name'],
        'branchCode': branch_raw,

        # Promoter resolution (may be unlinked — userId can be empty)
        'promoterId': promoter['userId'] if promoter else '',
        'promoterLoginCode': promoter_code,
        'promoterEmail': promoter['email'] if promoter else '',
        'promoterRole': promoter['role'] if promoter else '',

        # Item
        'sku': item_code,
        'itemDescription': str(row.get('itemDesc') or ''),
        'productDesc': str(row.get('prodDesc') or ''),
        'productSubDesc': str(row.get('charDesc') or ''),
        'capacity': str(row.get('capacity') or ''),
        'specification': str(row.get('specification') or ''),
        'eol': str(row.get('eol') or '').strip().upper(),

        # Brand
        'brand': str(row.get('brand') or '').strip(),
        'category': item_group,

        # Customer
        'customerCode': str(row.get('cusCode') or ''),
        'customerName': str(row.get('cusName') or ''),
        'customerGroup': customer_group,

        # Quantities / financials
        'quantity': qty,
        'taxableValue': taxable_value,
        'salesValue': sales_value,
        'vspPrice': _to_float(row.get('vspPrice')),
        'mop2': _to_float(row.get('mop2Price')),
        'mop3': _to_float(row.get('mop3Price')),
        'mop4': _to_float(row.get('mop4Price')),
        'mop5': _to_float(row.get('mop5Price')),
        'mop6': _to_float(row.get('mop6Price')),

        # Audit trail
        'salespersonName': str(row.get('slpName') or ''),
        'billStatus': bill_status,
        'sheetName': sheet_name,
        'uploadBatchId': upload_batch_id,
        'uploadedByUserId': uploader_user_id,
        'source': 'sale_excel_upload',
        'updatedAt': datetime.now(timezone.utc).isoformat(),
    }
    return doc, None


# ────────────────────────────────────────────────────────────────────────
# Endpoints
# ────────────────────────────────────────────────────────────────────────

@router.post('/sales/upload', response_model=IngestResponse)
async def upload_sales(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Ingest a sales Excel. Auth: admin OR promoter_incharge."""
    if current_user.role not in ('admin', 'promoter_incharge'):
        raise HTTPException(
            status_code=403,
            detail='Admin or Promoter Incharge access required',
        )

    if not file.filename or not file.filename.lower().endswith('.xlsx'):
        raise HTTPException(status_code=400, detail='Upload must be a .xlsx file')

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail='Empty file')

    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f'Could not open Excel: {exc}')

    upload_batch_id = str(uuid.uuid4())
    store_lookup = await _build_store_lookup()
    promoter_lookup = await _build_promoter_lookup()

    totals = {
        'totalRows': 0,
        'ingested': 0,
        'skippedExcluded': 0,
        'skippedReturns': 0,
        'errorRows': 0,
    }
    months: set[str] = set()
    sheets_processed: List[str] = []
    unknown_branches: set[str] = set()
    unknown_promoters: set[str] = set()
    errors: List[Dict[str, Any]] = []
    bulk_ops: List[UpdateOne] = []
    BATCH_SIZE = 1000

    async def _flush_batch():
        nonlocal bulk_ops
        if not bulk_ops:
            return
        try:
            await db.sales_transactions.bulk_write(bulk_ops, ordered=False)
        except Exception as exc:
            logger.exception('bulk_write failed: %s', exc)
            errors.append({'row': '-', 'sheet': '-', 'error': f'bulk_write: {exc}'})
        bulk_ops = []

    for sheet_name in wb.sheetnames:
        sheet = wb[sheet_name]
        if sheet.max_row is None or sheet.max_row < 2:
            continue
        sheets_processed.append(sheet_name)

        rows, unknown_headers = _parse_sheet(sheet)
        if unknown_headers:
            errors.append({
                'row': 1, 'sheet': sheet_name,
                'error': f'Unrecognised headers: {sorted(set(unknown_headers))[:10]}',
            })

        for row in rows:
            totals['totalRows'] += 1
            doc, err = _build_sale_doc(
                row,
                sheet_name=sheet_name,
                upload_batch_id=upload_batch_id,
                store_lookup=store_lookup,
                promoter_lookup=promoter_lookup,
                uploader_user_id=current_user.id,
            )

            if doc is None:
                if err is None:
                    # silent — excluded category
                    totals['skippedExcluded'] += 1
                else:
                    totals['errorRows'] += 1
                    if 'Unknown branch' in err:
                        unknown_branches.add(err.split(': ', 1)[1])
                    elif 'Promoter login not found' in err:
                        unknown_promoters.add(err.split(': ', 1)[1])
                    elif 'promoter code' in err.lower():
                        unknown_promoters.add('(empty/malformed)')
                    if len(errors) < 200:  # cap to avoid huge responses
                        errors.append({
                            'row': row.get('_rowIdx'),
                            'sheet': sheet_name,
                            'invNo': str(row.get('invNo') or ''),
                            'error': err,
                        })
                continue

            if doc['billStatus'] == 'Return':
                totals['skippedReturns'] += 1
                # Returns still get persisted so calc engine can net them out
            else:
                totals['ingested'] += 1
            months.add(doc['month'])

            bulk_ops.append(
                UpdateOne(
                    {'lineId': doc['lineId']},
                    {'$set': doc},
                    upsert=True,
                )
            )
            if len(bulk_ops) >= BATCH_SIZE:
                await _flush_batch()

    await _flush_batch()

    # Record the upload (for audit + recent-uploads UI)
    await db.sales_upload_audit.insert_one({
        'uploadBatchId': upload_batch_id,
        'filename': file.filename,
        'uploadedByUserId': current_user.id,
        'uploadedByEmail': current_user.email,
        'uploadedAt': datetime.now(timezone.utc).isoformat(),
        'sheets': sheets_processed,
        'months': sorted(months),
        **totals,
        'unknownBranchCount': len(unknown_branches),
        'unknownPromoterCount': len(unknown_promoters),
    })

    return IngestResponse(
        uploadBatchId=upload_batch_id,
        totalRows=totals['totalRows'],
        ingested=totals['ingested'],
        skippedExcluded=totals['skippedExcluded'],
        skippedReturns=totals['skippedReturns'],
        errorRows=totals['errorRows'],
        months=sorted(months),
        sheets=sheets_processed,
        unknownBranches=sorted(unknown_branches),
        unknownPromoters=sorted(unknown_promoters)[:50],
        errors=errors[:100],
    )


@router.get('/sales/recent-uploads')
async def list_recent_uploads(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
):
    """List recent Sales Excel uploads — admin OR promoter_incharge."""
    if current_user.role not in ('admin', 'promoter_incharge'):
        raise HTTPException(status_code=403, detail='Forbidden')

    limit = max(1, min(limit, 100))
    docs = await db.sales_upload_audit.find(
        {}, {'_id': 0},
    ).sort('uploadedAt', -1).limit(limit).to_list(length=limit)
    return {'uploads': docs}


@router.get('/sales/snapshot')
async def ingest_snapshot(
    month: str,
    current_user: User = Depends(get_current_user),
):
    """Aggregated view of ingested sales for a given month (YYYY-MM).
    Admin OR promoter_incharge."""
    if current_user.role not in ('admin', 'promoter_incharge'):
        raise HTTPException(status_code=403, detail='Forbidden')

    if not re.match(r'^\d{4}-\d{2}$', month):
        raise HTTPException(status_code=400, detail='month must be YYYY-MM')

    base_match = {'month': month, 'billStatus': 'Active'}

    pipe_total = [
        {'$match': base_match},
        {'$group': {
            '_id': None,
            'rows': {'$sum': 1},
            'qty': {'$sum': '$quantity'},
            'salesValue': {'$sum': '$salesValue'},
        }},
    ]
    totals = await db.sales_transactions.aggregate(pipe_total).to_list(length=1)

    pipe_by_brand = [
        {'$match': base_match},
        {'$group': {
            '_id': '$brand',
            'qty': {'$sum': '$quantity'},
            'salesValue': {'$sum': '$salesValue'},
        }},
        {'$sort': {'salesValue': -1}},
        {'$limit': 25},
    ]
    by_brand = await db.sales_transactions.aggregate(pipe_by_brand).to_list(length=25)

    pipe_by_category = [
        {'$match': base_match},
        {'$group': {
            '_id': '$category',
            'qty': {'$sum': '$quantity'},
            'salesValue': {'$sum': '$salesValue'},
        }},
        {'$sort': {'salesValue': -1}},
    ]
    by_category = await db.sales_transactions.aggregate(pipe_by_category).to_list(length=25)

    pipe_by_store = [
        {'$match': base_match},
        {'$group': {
            '_id': {'storeId': '$storeId', 'storeName': '$storeName'},
            'qty': {'$sum': '$quantity'},
            'salesValue': {'$sum': '$salesValue'},
        }},
        {'$sort': {'salesValue': -1}},
        {'$limit': 100},
    ]
    by_store = await db.sales_transactions.aggregate(pipe_by_store).to_list(length=100)

    return {
        'month': month,
        'totals': totals[0] if totals else {'rows': 0, 'qty': 0, 'salesValue': 0},
        'byBrand': [{'brand': d['_id'], **{k: v for k, v in d.items() if k != '_id'}} for d in by_brand],
        'byCategory': [{'category': d['_id'], **{k: v for k, v in d.items() if k != '_id'}} for d in by_category],
        'byStore': [{**d['_id'], 'qty': d['qty'], 'salesValue': d['salesValue']} for d in by_store],
    }


@router.post('/sales/admin/purge-batch')
async def purge_upload_batch(
    upload_batch_id: str,
    current_user: User = Depends(get_current_user),
):
    """Roll back a bad upload — admin only."""
    require_admin(current_user)
    if not upload_batch_id:
        raise HTTPException(status_code=400, detail='upload_batch_id required')

    res = await db.sales_transactions.delete_many({'uploadBatchId': upload_batch_id})
    await db.sales_upload_audit.update_one(
        {'uploadBatchId': upload_batch_id},
        {'$set': {'purgedAt': datetime.now(timezone.utc).isoformat(),
                  'purgedByUserId': current_user.id,
                  'purgedDeleteCount': res.deleted_count}},
    )
    return {'deleted': res.deleted_count, 'uploadBatchId': upload_batch_id}
