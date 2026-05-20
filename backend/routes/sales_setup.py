"""Sales Module — Phase 1: Master Data Setup.

Three pieces of master data are needed BEFORE we can ingest the SALE
file and compute the Store Performance report:

  1. Brand profitability  — every brand classified as High / Low / Other
     profit tier (per the source-of-truth `Brand Cat.` sheet).
  2. Item-group → super-group mapping — the raw `ItemGroup` values from
     the sales feed (COOLING PRODUCTS, HOME APPLIANCES, etc.) rolled up
     into the 3 super-groups used in the report (CEHA / Mobile-IT / Solar).
  3. Store zone enrichment — each store gets a `zone` text (DDN+BRL,
     LKO+GKP, …) which the report groups by. ROM (Regional Ops Manager)
     is INFERRED from `users.role IN (head, head_mobile)` joined to
     `users.assignedStores` — no new role/field needed.

All three collections support an idempotent Excel upload via a single
template so the admin can fix typos and re-upload without manual cleanup.
"""
from __future__ import annotations

import io
import logging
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
router = APIRouter(tags=['Sales Module — Master Setup'])


# ─── Brand profitability ──────────────────────────────────────────────────
#
# Seed list extracted verbatim from the Brand Cat. sheet of the source
# Store Performance Report (xlsb). Three tiers — these are the labels
# the report uses; keep them stable so the aggregator can group correctly.

BRAND_PROFITABILITY_SEED = [
    # High Profit Brands
    ('HAIER', 'High Profit Brands'), ('LLOYD', 'High Profit Brands'),
    ('WHIRLPOOL', 'High Profit Brands'), ('AISEN', 'High Profit Brands'),
    ('BAJAJ ELECTRICALS', 'High Profit Brands'), ('HAVELLS', 'High Profit Brands'),
    ('VOLTASBEKO', 'High Profit Brands'), ('CARRIER', 'High Profit Brands'),
    ('V-GUARD', 'High Profit Brands'), ('MITSUBISHI ELECTRIC', 'High Profit Brands'),
    ('EUREKA FORBES', 'High Profit Brands'), ('HINDWARE', 'High Profit Brands'),
    ('SAFESTAB', 'High Profit Brands'), ('FRANKE FABER', 'High Profit Brands'),
    ('MITSUBISHI HEAVY', 'High Profit Brands'), ('LG BEST CARE', 'High Profit Brands'),
    ('ONSITE GO', 'High Profit Brands'), ('LUMINOUS', 'High Profit Brands'),
    ('SUNFLAME', 'High Profit Brands'), ('BOAT', 'High Profit Brands'),
    # Low Profit Brands
    ('LG', 'Low Profit Brands'), ('SAMSUNG', 'Low Profit Brands'),
    ('VOLTAS', 'Low Profit Brands'), ('DAIKIN', 'Low Profit Brands'),
    ('HITACHI', 'Low Profit Brands'), ('SYMPHONY', 'Low Profit Brands'),
    ('JBL', 'Low Profit Brands'), ('BOSCH', 'Low Profit Brands'),
    # Other Brands
    ('GODREJ', 'Other Brands'), ('BLUESTAR', 'Other Brands'),
    ('PANASONIC', 'Other Brands'), ('IFB', 'Other Brands'),
    ('LIEBHERR', 'Other Brands'), ('BLACK & DECKER', 'Other Brands'),
    ('RACOLD', 'Other Brands'),
]

VALID_PROFITABILITY_TIERS = {'High Profit Brands', 'Low Profit Brands', 'Other Brands'}


# ─── Item-group → super-group seed ────────────────────────────────────────
#
# Verbatim from the Store Performance Report.  CEHA = composite of Audio
# & Video + Home Appliances + Kitchen Home Appliances + Extended Warranty.
# Mobile & IT = Mobile & IT Products + IT Accessories. Solar = SOLAR brand
# (no dedicated item-group — handled at brand-tier matching). Categories
# the report ignores (DEEWALI SPECIAL GIFT, DUMMIES, OLD EXCHANGE STOCK,
# OTHERS) are tagged as 'excluded' so the aggregator skips them.

ITEM_GROUP_SEED = [
    ('AUDIO & VIDEO', 'CEHA', 'Audio & Video'),
    ('HOME APPLIANCES', 'CEHA', 'Home Appliances'),
    ('KITCHEN HOME APPLIANCES', 'CEHA', 'Kitchen Home Appliances'),
    ('EXTENDED WARRANTY', 'CEHA', 'Extended Warranty'),
    ('COOLING PRODUCTS', 'CEHA', 'Cooling Products'),
    ('MOBILE & IT PRODUCTS', 'MOBILE_IT', 'Mobile & IT'),
    ('IT ACCESSORIES', 'MOBILE_IT', 'IT Accessories'),
    ('OLD EXCHANGE STOCK', 'EXCLUDED', 'Old Exchange (excluded)'),
    ('DUMMIES', 'EXCLUDED', 'Dummies (excluded)'),
    ('GIFT & ACCESSORIES', 'EXCLUDED', 'Gifts (excluded)'),
    ('DEEWALI SPECIAL GIFT', 'EXCLUDED', 'Diwali Gifts (excluded)'),
    ('OTHERS', 'EXCLUDED', 'Others (excluded)'),
]

VALID_SUPER_GROUPS = {'CEHA', 'MOBILE_IT', 'SOLAR', 'EXCLUDED'}


# ─── Models ───────────────────────────────────────────────────────────────

class BrandRow(BaseModel):
    name: str
    profitability: str


class ItemGroupRow(BaseModel):
    itemGroup: str
    superGroup: str
    displayName: Optional[str] = None


# ─── Common helpers ───────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _header_style(cell):
    cell.fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    cell.font = Font(color='FFFFFF', bold=True)


def _build_template(headers: List[str], sample_rows: List[List]) -> StreamingResponse:
    wb = Workbook()
    ws = wb.active
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        _header_style(c)
        ws.column_dimensions[c.column_letter].width = max(18, len(h) + 4)
    for ridx, row in enumerate(sample_rows, 2):
        for cidx, val in enumerate(row, 1):
            ws.cell(row=ridx, column=cidx, value=val)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ─── Brand profitability — list / seed / upload ──────────────────────────

@router.get('/admin/sales-setup/brands')
async def list_brands(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    items = await db.brand_profitability.find({}, {'_id': 0}).sort('name', 1).to_list(500)
    by_tier: dict = {'High Profit Brands': 0, 'Low Profit Brands': 0, 'Other Brands': 0}
    for b in items:
        by_tier[b.get('profitability', 'Other Brands')] = by_tier.get(b.get('profitability', 'Other Brands'), 0) + 1
    return {'brands': items, 'counts': by_tier, 'total': len(items)}


@router.post('/admin/sales-setup/brands/seed')
async def seed_brands(current_user: User = Depends(get_current_user)):
    """Insert the 35 brands from the source Brand Cat. sheet. Existing
    brands are LEFT UNTOUCHED — admin's manual edits are preserved.
    Use the Excel upload to overwrite."""
    require_admin(current_user)
    inserted = 0
    skipped = 0
    for name, tier in BRAND_PROFITABILITY_SEED:
        existing = await db.brand_profitability.find_one({'name': name})
        if existing:
            skipped += 1
            continue
        await db.brand_profitability.insert_one({
            'name': name,
            'profitability': tier,
            'createdAt': _now(),
            'source': 'seed',
        })
        inserted += 1
    return {'inserted': inserted, 'skipped_already_present': skipped}


@router.get('/admin/sales-setup/brands/template')
async def brand_template(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    buf = _build_template(
        ['Brand Name', 'Profitability'],
        [
            ['HAIER', 'High Profit Brands'],
            ['SAMSUNG', 'Low Profit Brands'],
            ['GODREJ', 'Other Brands'],
        ],
    )
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=brand_profitability_template.xlsx'},
    )


@router.post('/admin/sales-setup/brands/upload')
async def upload_brands(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Bulk-upsert brand profitability. Match by `Brand Name` (case-
    insensitive); existing rows are updated, missing rows are inserted.

    Rejects rows whose `Profitability` value isn't one of the canonical
    tiers — the report aggregator pivots on these exact strings."""
    require_admin(current_user)
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Excel (.xlsx) file required')

    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Could not read Excel: {e}')
    ws = wb.active

    upserted = 0
    errors: list[dict] = []
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if row is None or all(c is None or str(c).strip() == '' for c in row):
            continue
        name_raw = (str(row[0]) if row[0] else '').strip()
        tier_raw = (str(row[1]) if len(row) > 1 and row[1] else '').strip()
        if not name_raw:
            errors.append({'row': idx, 'error': 'Brand Name is empty'})
            continue
        if tier_raw not in VALID_PROFITABILITY_TIERS:
            errors.append({
                'row': idx, 'brand': name_raw,
                'error': f'Profitability must be one of {sorted(VALID_PROFITABILITY_TIERS)} — got {tier_raw!r}',
            })
            continue
        await db.brand_profitability.update_one(
            {'name': name_raw.upper()},
            {'$set': {
                'name': name_raw.upper(),
                'profitability': tier_raw,
                'updatedAt': _now(),
                'updatedBy': current_user.email,
            }},
            upsert=True,
        )
        upserted += 1
    return {
        'upserted': upserted,
        'errors': errors,
        'totalRowsParsed': upserted + len(errors),
    }


# ─── Item-group → super-group ────────────────────────────────────────────

@router.get('/admin/sales-setup/item-groups')
async def list_item_groups(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    items = await db.item_group_mapping.find({}, {'_id': 0}).sort('itemGroup', 1).to_list(500)
    by_super = {}
    for it in items:
        sg = it.get('superGroup', 'EXCLUDED')
        by_super[sg] = by_super.get(sg, 0) + 1
    return {'itemGroups': items, 'counts': by_super, 'total': len(items)}


@router.post('/admin/sales-setup/item-groups/seed')
async def seed_item_groups(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    inserted = 0
    skipped = 0
    for ig, sg, display in ITEM_GROUP_SEED:
        existing = await db.item_group_mapping.find_one({'itemGroup': ig})
        if existing:
            skipped += 1
            continue
        await db.item_group_mapping.insert_one({
            'itemGroup': ig,
            'superGroup': sg,
            'displayName': display,
            'createdAt': _now(),
            'source': 'seed',
        })
        inserted += 1
    return {'inserted': inserted, 'skipped_already_present': skipped}


@router.get('/admin/sales-setup/item-groups/template')
async def item_group_template(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    buf = _build_template(
        ['Item Group', 'Super Group', 'Display Name'],
        [
            ['COOLING PRODUCTS', 'CEHA', 'Cooling Products'],
            ['MOBILE & IT PRODUCTS', 'MOBILE_IT', 'Mobile & IT'],
            ['OLD EXCHANGE STOCK', 'EXCLUDED', 'Old Exchange (excluded)'],
        ],
    )
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=item_group_mapping_template.xlsx'},
    )


@router.post('/admin/sales-setup/item-groups/upload')
async def upload_item_groups(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Bulk-upsert item-group → super-group. Match by ItemGroup name
    (case-insensitive). Rejects rows whose Super Group isn't one of the
    canonical four (CEHA / MOBILE_IT / SOLAR / EXCLUDED)."""
    require_admin(current_user)
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Excel (.xlsx) file required')
    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Could not read Excel: {e}')
    ws = wb.active

    upserted = 0
    errors: list[dict] = []
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if row is None or all(c is None or str(c).strip() == '' for c in row):
            continue
        ig_raw = (str(row[0]) if row[0] else '').strip().upper()
        sg_raw = (str(row[1]) if len(row) > 1 and row[1] else '').strip().upper()
        display = (str(row[2]) if len(row) > 2 and row[2] else '').strip() or ig_raw.title()
        if not ig_raw:
            errors.append({'row': idx, 'error': 'Item Group is empty'})
            continue
        if sg_raw not in VALID_SUPER_GROUPS:
            errors.append({
                'row': idx, 'itemGroup': ig_raw,
                'error': f'Super Group must be one of {sorted(VALID_SUPER_GROUPS)} — got {sg_raw!r}',
            })
            continue
        await db.item_group_mapping.update_one(
            {'itemGroup': ig_raw},
            {'$set': {
                'itemGroup': ig_raw,
                'superGroup': sg_raw,
                'displayName': display,
                'updatedAt': _now(),
                'updatedBy': current_user.email,
            }},
            upsert=True,
        )
        upserted += 1
    return {
        'upserted': upserted,
        'errors': errors,
        'totalRowsParsed': upserted + len(errors),
    }


# ─── Store zone enrichment ───────────────────────────────────────────────

@router.get('/admin/sales-setup/store-zones')
async def list_store_zones(current_user: User = Depends(get_current_user)):
    """Lists every store with its current `zone` value (if set) AND its
    inferred ROM/ROM-Mobile (joined from users.assignedStores). Lets the
    admin see at a glance which stores need a zone, and which ROM owns
    each store — without leaving the page."""
    require_admin(current_user)
    stores = await db.stores.find(
        {}, {'_id': 0, 'storeId': 1, 'name': 1, 'city': 1, 'state': 1, 'zone': 1},
    ).sort('storeId', 1).to_list(1000)

    # Bulk-fetch all heads + their assignedStores to build a reverse map
    rom_map: dict = {}  # storeId → {romName, romId}
    rom_mobile_map: dict = {}
    async for u in db.users.find(
        {'role': {'$in': ['head', 'head_mobile']}},
        {'_id': 0, 'id': 1, 'email': 1, 'name': 1, 'role': 1, 'assignedStores': 1},
    ):
        target = rom_map if u.get('role') == 'head' else rom_mobile_map
        for sid in (u.get('assignedStores') or []):
            target[sid] = {
                'id': u.get('id'), 'name': u.get('name') or u.get('email'), 'role': u.get('role'),
            }

    out = []
    for s in stores:
        sid = s.get('storeId')
        out.append({
            **s,
            'rom': rom_map.get(sid),
            'romMobile': rom_mobile_map.get(sid),
        })

    zoned = sum(1 for s in out if s.get('zone'))
    return {
        'stores': out,
        'total': len(out),
        'withZone': zoned,
        'withoutZone': len(out) - zoned,
    }


@router.get('/admin/sales-setup/store-zones/template')
async def store_zone_template(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    # Pre-populate the template with EVERY existing store so admin only
    # needs to fill the Zone column — no manual typing of storeIds.
    stores = await db.stores.find(
        {}, {'_id': 0, 'storeId': 1, 'name': 1, 'zone': 1},
    ).sort('storeId', 1).to_list(1000)
    rows = [[s['storeId'], s.get('name', ''), s.get('zone', '')] for s in stores]
    if not rows:
        rows = [['AD', 'AGRA (CROSS ROAD MALL)', 'AGRA'], ['LK', 'LUCKNOW', 'LKO+GKP']]
    buf = _build_template(['Store ID', 'Store Name (ref)', 'Zone'], rows)
    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=store_zones_template.xlsx'},
    )


@router.post('/admin/sales-setup/store-zones/upload')
async def upload_store_zones(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Bulk-set `zone` on each store. Match by `Store ID` (case-sensitive
    — matches the 2-letter SAP branch codes). Stores whose ID isn't
    found are reported in the errors list so the admin can spot typos."""
    require_admin(current_user)
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Excel (.xlsx) file required')
    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Could not read Excel: {e}')
    ws = wb.active

    updated = 0
    errors: list[dict] = []
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if row is None or all(c is None or str(c).strip() == '' for c in row):
            continue
        sid = (str(row[0]) if row[0] else '').strip()
        zone = (str(row[2]) if len(row) > 2 and row[2] else '').strip()
        if not sid:
            errors.append({'row': idx, 'error': 'Store ID is empty'})
            continue
        if not zone:
            # Empty zone = clear the field rather than skip — allows admin
            # to un-set a wrong zone by leaving the cell blank.
            zone = None
        result = await db.stores.update_one(
            {'storeId': sid},
            {'$set': {'zone': zone, 'updatedAt': _now()}},
        )
        if result.matched_count == 0:
            errors.append({'row': idx, 'storeId': sid, 'error': 'Store ID not found in app'})
            continue
        updated += 1
    return {
        'updated': updated,
        'errors': errors,
        'totalRowsParsed': updated + len(errors),
    }
