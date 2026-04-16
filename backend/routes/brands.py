"""Brand Master CRUD and bulk upload routes — extracted from promoter.py."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone
from pydantic import BaseModel
import uuid
import io
import logging
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
import openpyxl

from core.security import User, get_current_user, require_admin
from core.database import db

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Brand Master"])


class BrandCreate(BaseModel):
    name: str
    category: str


@router.get('/admin/brands')
async def get_brands(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)


@router.post('/admin/brands')
async def create_brand(data: BrandCreate, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    existing = await db.brands.find_one({'name': data.name})
    if existing:
        raise HTTPException(status_code=400, detail=f'Brand "{data.name}" already exists')
    doc = {'id': str(uuid.uuid4()), 'name': data.name, 'category': data.category,
           'createdAt': datetime.now(timezone.utc).isoformat()}
    await db.brands.insert_one(doc)
    doc.pop('_id', None)
    return doc


@router.put('/admin/brands/{brand_id}')
async def update_brand(brand_id: str, data: BrandCreate, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.brands.update_one({'id': brand_id}, {'$set': {'name': data.name, 'category': data.category}})
    return await db.brands.find_one({'id': brand_id}, {'_id': 0})


@router.delete('/admin/brands/{brand_id}')
async def delete_brand(brand_id: str, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.brands.delete_one({'id': brand_id})
    return {'success': True}


@router.get('/brands')
async def get_brands_public(current_user: User = Depends(get_current_user)):
    """Any logged-in user can fetch brands list (for dropdowns)."""
    return await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)


@router.get('/admin/export-brands')
async def export_brands(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    brands = await db.brands.find({}, {'_id': 0}).sort('name', 1).to_list(500)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Brands'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    for col, h in enumerate(['Brand Name', 'Category'], 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont
    for b in brands:
        ws.append([b.get('name', ''), b.get('category', '')])
    ws.column_dimensions['A'].width = 30
    ws.column_dimensions['B'].width = 15
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': 'attachment; filename=brand_master.xlsx'})


@router.post('/admin/bulk-upload-brands')
async def bulk_upload_brands(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk upload brands. Updates existing by name, creates new ones."""
    require_admin(current_user)
    contents = await file.read()
    wb_file = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    ws = wb_file.active
    results = {'created': 0, 'updated': 0, 'errors': [], 'total': 0}

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            name = str(row[0]).strip() if row[0] else None
            category = str(row[1]).strip() if len(row) > 1 and row[1] else 'Retail'
            if not name:
                results['errors'].append({'row': row_idx, 'error': 'Brand name required'})
                continue
            if category not in ('Retail', 'Mobile', 'Finance'):
                category = 'Retail'
            existing = await db.brands.find_one({'name': {'$regex': f'^{name}$', '$options': 'i'}})
            if existing:
                await db.brands.update_one({'id': existing['id']}, {'$set': {'name': name, 'category': category}})
                results['updated'] += 1
            else:
                await db.brands.insert_one({'id': str(uuid.uuid4()), 'name': name, 'category': category,
                                            'createdAt': datetime.now(timezone.utc).isoformat()})
                results['created'] += 1
        except Exception as e:
            results['errors'].append({'row': row_idx, 'error': str(e)})
    return results
