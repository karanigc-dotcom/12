"""Purchase Order scanner + SAP-match routes.

Access: po_manager (or admin).
Storage:
    db.sap_items       — master item catalogue (uploaded via Excel)
    db.po_scans        — saved / confirmed POs
    db.po_learning     — ocrText -> itemDescription mapping for smarter matches
"""
import io
import logging
import re
import uuid
from datetime import datetime, timezone

import openpyxl
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from rapidfuzz import fuzz, process

from core.database import db
from core.security import User, get_current_user, require_po_manager
from services.po_ocr import ocr_po_image, read_upload_as_b64, SUPPORTED_MODELS, DEFAULT_MODEL
from services.po_parser import clean_line, parse_po_lines

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/po', tags=['PO Scanner'])


# ─── SAP Items Master (Excel upload) ───────────────────────────────

@router.get('/sap-items/template')
async def sap_items_template(current_user: User = Depends(get_current_user)):
    """Download the Excel template for bulk-uploading SAP items."""
    require_po_manager(current_user)
    wb = Workbook()
    ws = wb.active
    ws.title = 'SAP Items'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['Item No.', 'Item Description', 'ManufacturerName'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    ws.append(['SKU-001', 'Ace 7.0 Sup Soak Grey', 'BrandCo'])
    ws.append(['SKU-002', 'Ace 7.0 Sup Soak Wine', 'BrandCo'])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 32
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=sap_items_template.xlsx'},
    )


@router.post('/sap-items/upload')
async def sap_items_upload(
    mode: str = 'append',
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Upload SAP items master (Excel). mode=append | overwrite."""
    require_po_manager(current_user)
    content = await file.read()
    ws = openpyxl.load_workbook(io.BytesIO(content), data_only=True).active

    # Header → index
    headers = [str(c.value or '').strip().lower() for c in ws[1]]
    col = {h: i for i, h in enumerate(headers)}
    k_no = next((col[k] for k in ('item no.', 'item no', 'itemno', 'sku') if k in col), None)
    k_desc = next((col[k] for k in ('item description', 'description', 'desc') if k in col), None)
    k_mfr = next((col[k] for k in ('manufacturername', 'manufacturer name', 'manufacturer', 'brand') if k in col), None)
    if k_no is None or k_desc is None:
        raise HTTPException(400, "Required columns 'Item No.' and 'Item Description' not found")

    if mode == 'overwrite':
        await db.sap_items.delete_many({})

    created = 0
    updated = 0
    errors: list[dict] = []
    bulk: list[dict] = []
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        try:
            item_no = str(row[k_no] or '').strip()
            desc = str(row[k_desc] or '').strip()
            if not item_no or not desc:
                continue
            mfr = str(row[k_mfr] or '').strip() if k_mfr is not None else ''
            bulk.append({
                'id': str(uuid.uuid4()),
                'itemNo': item_no,
                'itemDescription': desc,
                'itemDescriptionLower': desc.lower(),
                'manufacturerName': mfr,
                'updatedAt': datetime.now(timezone.utc).isoformat(),
            })
        except Exception as e:  # pragma: no cover
            errors.append({'row': idx, 'error': str(e)})

    # Fetch existing item numbers in one query
    existing_nos = set()
    if bulk and mode != 'overwrite':
        item_nos = [it['itemNo'] for it in bulk]
        async for existing in db.sap_items.find(
            {'itemNo': {'$in': item_nos}}, {'_id': 0, 'itemNo': 1}
        ):
            existing_nos.add(existing['itemNo'])

    # Separate into insert vs update
    to_insert = [it for it in bulk if it['itemNo'] not in existing_nos]
    to_update = [it for it in bulk if it['itemNo'] in existing_nos]

    # Bulk insert
    if to_insert:
        await db.sap_items.insert_many(to_insert)
        created = len(to_insert)

    # Bulk update (one by one, but using async gather for speed)
    if to_update:
        from pymongo import UpdateOne
        ops = [UpdateOne({'itemNo': it['itemNo']}, {'$set': it}) for it in to_update]
        # Process in batches of 500 to avoid timeouts
        for i in range(0, len(ops), 500):
            batch = ops[i:i + 500]
            await db.sap_items.bulk_write(batch, ordered=False)
        updated = len(to_update)

    # Ensure index on itemDescriptionLower for faster search
    try:
        await db.sap_items.create_index('itemDescriptionLower')
        await db.sap_items.create_index('itemNo', unique=True)
    except Exception:
        pass

    return {'created': created, 'updated': updated, 'errors': errors,
            'total': await db.sap_items.count_documents({})}


@router.get('/sap-items')
async def sap_items_list(
    search: str = '',
    limit: int = 100,
    current_user: User = Depends(get_current_user),
):
    require_po_manager(current_user)
    q: dict = {}
    if search:
        q['itemDescriptionLower'] = {'$regex': search.lower(), '$options': 'i'}
    items = await db.sap_items.find(q, {'_id': 0, 'itemDescriptionLower': 0}).limit(min(limit, 500)).to_list(500)
    total = await db.sap_items.count_documents({})
    return {'items': items, 'total': total}


@router.delete('/sap-items')
async def sap_items_clear(current_user: User = Depends(get_current_user)):
    require_po_manager(current_user)
    r = await db.sap_items.delete_many({})
    return {'deleted': r.deleted_count}


# ─── OCR + Parse ───────────────────────────────────────────────────

@router.get('/models')
async def list_models(current_user: User = Depends(get_current_user)):
    """List available OCR vision models the user can pick."""
    require_po_manager(current_user)
    return {
        'default': DEFAULT_MODEL,
        'models': list(SUPPORTED_MODELS.keys()),
    }


@router.post('/scan')
async def scan_po(
    model: str = DEFAULT_MODEL,
    po_format: str = 'auto',
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Upload PO image → vision OCR → rule-based parser → enriched SAP matches.

    `po_format`: auto | tabular | base_variant | mixed
    """
    require_po_manager(current_user)
    content = await file.read()
    b64 = read_upload_as_b64(content)
    try:
        raw_text = await ocr_po_image(b64, model=model)
    except Exception as e:
        logger.exception('OCR failed')
        raise HTTPException(500, f'OCR failed: {e}')

    return await _build_scan_response(raw_text, po_format=po_format)


@router.post('/reparse')
async def reparse_text(payload: dict, current_user: User = Depends(get_current_user)):
    """Re-run the parser + SAP match on user-edited OCR text (no new OCR call)."""
    require_po_manager(current_user)
    raw_text = (payload.get('ocrText') or '').strip()
    if not raw_text:
        raise HTTPException(400, 'ocrText is required')
    po_format = (payload.get('poFormat') or 'auto').strip()
    return await _build_scan_response(raw_text, po_format=po_format)


@router.get('/match')
async def match_free_text(
    q: str,
    po_format: str = 'auto',
    current_user: User = Depends(get_current_user),
):
    """Free-text matcher — used by the manual-entry UI to autocomplete SKUs."""
    require_po_manager(current_user)
    q = (q or '').strip()
    if not q:
        return {'matches': []}
    items = await db.sap_items.find(
        {}, {'_id': 0, 'itemNo': 1, 'itemDescription': 1, 'manufacturerName': 1}
    ).to_list(20000)
    learning = await db.po_learning.find({}, {'_id': 0}).to_list(5000)
    learning_map = {rec['ocrKey']: rec for rec in learning}
    return {'matches': _match(q, items, learning_map, po_format=po_format)}


async def _build_scan_response(raw_text: str, po_format: str = 'auto') -> dict:
    parsed = parse_po_lines(raw_text, po_format=po_format)
    items = await db.sap_items.find(
        {}, {'_id': 0, 'itemNo': 1, 'itemDescription': 1, 'manufacturerName': 1}
    ).to_list(20000)
    learning = await db.po_learning.find({}, {'_id': 0}).to_list(5000)
    learning_map = {rec['ocrKey']: rec for rec in learning}

    for row in parsed:
        row['matches'] = _match(row['fullString'], items, learning_map, po_format=po_format)
        top = row['matches'][0] if row['matches'] else None
        row['bestMatch'] = top
        row['autoSelect'] = bool(top and top['confidence'] >= 95)

    return {'ocrText': raw_text, 'items': parsed}


def _normalize_for_match(text: str) -> str:
    """Lowercase + strip brackets/parens (keep their content) + normalize common
    abbreviations (DZL=dazzle, etc.) + collapse punctuation.
    """
    s = text.lower()
    # Keep bracket/paren CONTENT; just remove the brackets themselves
    s = re.sub(r'[\(\)\[\]\{\}]', ' ', s)
    # Normalize abbreviations commonly used in SAP descriptions
    s = re.sub(r'\bdzl\b', 'dazzle', s)
    s = re.sub(r'\bdazzel\b', 'dazzle', s)
    # Collapse punctuation but PRESERVE hyphens — they are structural in SKU codes
    s = re.sub(r'[^\w\s.\-]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def _match(query: str, items: list[dict], learning_map: dict,
           po_format: str = 'auto') -> list[dict]:
    """Return top 5 SAP item matches for a query string, sorted by confidence desc.

    Mode-aware scoring:
      - `tabular`: primary scorer is partial_ratio (SKU substring match). Best for
        queries like "hrd-2115pwga" vs catalog "HRD-2115PWGA-N".
      - `base_variant` / `auto` / `mixed`: primary scorer is token_set_ratio. Best
        for natural-language descriptions where word overlap matters.
    """
    q = clean_line(query)
    if not q or not items:
        return []
    # 1. Learning-based exact/near-exact hit
    learn = learning_map.get(q)
    if learn:
        item = next((i for i in items if i['itemNo'] == learn['itemNo']), None)
        if item:
            return [{
                **item,
                'confidence': 99,
                'reason': 'learned',
            }]

    # 2. Fuzzy match via rapidfuzz over normalized itemDescription
    choices = {i['itemNo']: _normalize_for_match(i['itemDescription']) for i in items}
    by_no = {i['itemNo']: i for i in items}

    mode = (po_format or 'auto').lower()
    if mode == 'tabular':
        primary = fuzz.partial_ratio
        secondary = fuzz.token_set_ratio
    else:
        primary = fuzz.token_set_ratio
        secondary = fuzz.partial_ratio

    results = process.extract(q, choices, scorer=primary, limit=8)

    # Secondary pass: bump up matches that score well on the other scorer too.
    final: list[dict] = []
    seen: set = set()
    for desc, score, item_no in results:
        if score < 50:
            continue
        alt = secondary(q, choices[item_no])
        final_score = max(score, alt - 5)  # secondary gets a small penalty
        if item_no in seen:
            continue
        seen.add(item_no)
        item = by_no.get(item_no)
        if not item:
            continue
        final.append({**item, 'confidence': int(final_score), 'reason': 'fuzzy'})

    # Re-sort by final score desc, take top 5
    final.sort(key=lambda x: x['confidence'], reverse=True)
    return final[:5]


# ─── Confirm / Save ────────────────────────────────────────────────

@router.post('/confirm')
async def confirm_po(payload: dict, current_user: User = Depends(get_current_user)):
    """Persist a confirmed PO and record learning entries.

    Expects: {
      poNumber: str,
      items: [ {ocrText, itemNo, itemDescription, manufacturerName, quantity}, ... ],
    }
    """
    require_po_manager(current_user)
    po_number = (payload.get('poNumber') or '').strip() or f'PO-{datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")}'
    items = payload.get('items') or []
    if not items:
        raise HTTPException(400, 'No items to confirm')

    # Validate: each item needs SOMETHING — either an itemNo (matched SAP item)
    # OR a non-empty itemDescription (a "pending SKU" the user typed manually).
    cleaned: list[dict] = []
    for it in items:
        item_no = (it.get('itemNo') or '').strip()
        desc = (it.get('itemDescription') or '').strip() or (it.get('ocrText') or '').strip()
        if not item_no and not desc:
            continue  # blank row — skip
        cleaned.append({
            **it,
            'itemNo': item_no,
            'itemDescription': desc,
            'pendingSku': not bool(item_no),  # flag for UI / reporting
        })
    if not cleaned:
        raise HTTPException(400, 'No items to confirm')
    items = cleaned

    # Derive brand: one PO = one brand. Take the most common manufacturerName.
    from collections import Counter
    brand_counts = Counter([(it.get('manufacturerName') or '').strip() for it in items if (it.get('manufacturerName') or '').strip()])
    brand = brand_counts.most_common(1)[0][0] if brand_counts else ''

    now = datetime.now(timezone.utc)
    doc = {
        'id': str(uuid.uuid4()),
        'poNumber': po_number,
        'brand': brand,
        'items': items,
        'pendingSkuCount': sum(1 for it in items if it.get('pendingSku')),
        'createdBy': current_user.email,
        'createdAt': now.isoformat(),
        'createdDate': now.strftime('%Y-%m-%d'),
    }
    await db.po_scans.insert_one(doc)

    # Record learning: ocrText → chosen itemNo
    for it in items:
        ocr_key = clean_line(it.get('ocrText') or it.get('itemDescription') or '')
        item_no = (it.get('itemNo') or '').strip()
        if not ocr_key or not item_no:
            continue
        existing = await db.po_learning.find_one({'ocrKey': ocr_key, 'itemNo': item_no})
        if existing:
            await db.po_learning.update_one(
                {'ocrKey': ocr_key, 'itemNo': item_no},
                {'$inc': {'count': 1}, '$set': {'lastSeen': doc['createdAt']}},
            )
        else:
            await db.po_learning.insert_one({
                'id': str(uuid.uuid4()),
                'ocrKey': ocr_key,
                'itemNo': item_no,
                'itemDescription': it.get('itemDescription', ''),
                'count': 1,
                'lastSeen': doc['createdAt'],
            })

    return {'success': True, 'poNumber': po_number, 'id': doc['id'],
            'itemCount': len(items)}


@router.get('/list')
async def po_list(
    date_from: str = None,
    date_to: str = None,
    brand: str = None,
    search: str = None,
    current_user: User = Depends(get_current_user),
):
    require_po_manager(current_user)
    q: dict = {}
    if date_from and date_to:
        q['createdDate'] = {'$gte': date_from, '$lte': date_to}
    elif date_from:
        q['createdDate'] = {'$gte': date_from}
    elif date_to:
        q['createdDate'] = {'$lte': date_to}
    if brand and brand != 'all':
        q['brand'] = brand
    if search:
        q['poNumber'] = {'$regex': search, '$options': 'i'}

    items = await db.po_scans.find(q, {'_id': 0}).sort('createdAt', -1).limit(500).to_list(500)
    # Backfill brand for older docs that didn't persist it
    for p in items:
        if not p.get('brand'):
            brands = [(it.get('manufacturerName') or '').strip() for it in p.get('items', []) if (it.get('manufacturerName') or '').strip()]
            p['brand'] = brands[0] if brands else ''

    # Distinct brands for filter dropdown
    brands = await db.po_scans.distinct('brand')
    brands = sorted(b for b in brands if b)
    return {'items': items, 'brands': brands}


@router.get('/{po_id}')
async def po_detail(po_id: str, current_user: User = Depends(get_current_user)):
    require_po_manager(current_user)
    po = await db.po_scans.find_one({'id': po_id}, {'_id': 0})
    if not po:
        raise HTTPException(404, 'PO not found')
    return po


# ─── Export ────────────────────────────────────────────────────────

def _row_for_export(it: dict, po_number: str) -> list:
    return [
        po_number,
        it.get('itemDescription', ''),
        it.get('manufacturerName', ''),
        it.get('itemNo', ''),
        it.get('quantity', 0),
    ]


@router.get('/{po_id}/excel')
async def po_excel(po_id: str, current_user: User = Depends(get_current_user)):
    require_po_manager(current_user)
    po = await db.po_scans.find_one({'id': po_id}, {'_id': 0})
    if not po:
        raise HTTPException(404, 'PO not found')
    wb = Workbook()
    ws = wb.active
    ws.title = 'PO'
    hf = PatternFill(start_color='1e3a8a', end_color='1e3a8a', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['PO Number', 'Item Description', 'ManufacturerName', 'Item No.', 'Quantity'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    for it in po['items']:
        ws.append(_row_for_export(it, po['poNumber']))
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 26
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={po["poNumber"]}.xlsx'},
    )


@router.get('/{po_id}/pdf')
async def po_pdf(po_id: str, current_user: User = Depends(get_current_user)):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet

    require_po_manager(current_user)
    po = await db.po_scans.find_one({'id': po_id}, {'_id': 0})
    if not po:
        raise HTTPException(404, 'PO not found')

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=po['poNumber'],
                            topMargin=18 * mm, bottomMargin=12 * mm,
                            leftMargin=12 * mm, rightMargin=12 * mm)
    styles = getSampleStyleSheet()
    els: list = []
    els.append(Paragraph("<b>VALUE PLUS — Purchase Order</b>", styles['Heading2']))
    els.append(Paragraph(f"PO Number: {po['poNumber']}", styles['Normal']))
    els.append(Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%b %d, %Y %H:%M UTC')}", styles['Normal']))
    els.append(Spacer(1, 12))

    data = [['Item Description', 'Manufacturer', 'Item No.', 'Qty']]
    for it in po['items']:
        data.append([it.get('itemDescription', ''), it.get('manufacturerName', ''),
                     it.get('itemNo', ''), str(it.get('quantity', 0))])
    t = Table(data, repeatRows=1, colWidths=[240, 110, 90, 50])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#93c5fd')),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    els.append(t)
    doc.build(els)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type='application/pdf',
        headers={'Content-Disposition': f'attachment; filename={po["poNumber"]}.pdf'},
    )
