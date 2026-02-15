"""Mobile Audit routes - inventory management and serial number verification."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone
import io
import uuid
import random
import logging
import traceback
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import openpyxl

from core.security import User, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE, GEOFENCE_RADIUS_METERS
from services.geo import calculate_distance_meters
from services.ai_verification import verify_serial_number_in_image

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Mobile Audit"])


def require_admin(current_user: User):
    """Verify user is admin."""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


def require_manager(current_user: User):
    """Verify user is manager."""
    if current_user.role != 'manager':
        raise HTTPException(status_code=403, detail='Manager access required')


def require_head(current_user: User):
    """Verify user is retail head."""
    if current_user.role != 'head':
        raise HTTPException(status_code=403, detail='Retail head access required')


# ==================== ADMIN - INVENTORY MANAGEMENT ====================

@router.post('/admin/upload-mobile-inventory')
async def upload_mobile_inventory(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Upload mobile inventory stock sheet (Store Code, Model, Serial Number)."""
    require_admin(current_user)
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        
        results = {
            'success': [],
            'errors': [],
            'total': 0
        }
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            
            results['total'] += 1
            
            try:
                store_code = str(row[0]).strip() if row[0] else None
                model_name = str(row[1]).strip() if row[1] else None
                serial_number = str(row[2]).strip() if row[2] else None
                
                if not store_code or not model_name or not serial_number:
                    results['errors'].append({
                        'row': row_idx,
                        'storeCode': store_code or 'N/A',
                        'error': 'Store Code, Model Name, and Serial Number are required'
                    })
                    continue
                
                inventory_item = {
                    'id': str(uuid.uuid4()),
                    'storeId': store_code,
                    'modelName': model_name,
                    'serialNumber': serial_number,
                    'uploadDate': today,
                    'createdAt': datetime.now(timezone.utc).isoformat()
                }
                
                await db.mobile_inventory.insert_one(inventory_item)
                results['success'].append({
                    'row': row_idx,
                    'storeCode': store_code,
                    'modelName': model_name,
                    'serialNumber': serial_number
                })
                
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeCode': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })
        
        # Generate audit tasks for today
        if results['success']:
            await generate_mobile_audit_tasks(today)
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


async def generate_mobile_audit_tasks(date: str):
    """Generate random mobile audit tasks for all stores with inventory."""
    stores_with_inventory = await db.mobile_inventory.distinct('storeId', {'uploadDate': date})
    
    for store_id in stores_with_inventory:
        inventory = await db.mobile_inventory.find(
            {'storeId': store_id, 'uploadDate': date},
            {'_id': 0}
        ).to_list(1000)
        
        if len(inventory) >= 3:
            selected_mobiles = random.sample(inventory, 3)
        else:
            selected_mobiles = inventory
        
        existing_task = await db.mobile_audit_tasks.find_one({
            'storeId': store_id,
            'date': date
        })
        
        if not existing_task:
            audit_task = {
                'id': str(uuid.uuid4()),
                'storeId': store_id,
                'date': date,
                'assignedMobiles': [
                    {
                        'id': m['id'],
                        'modelName': m['modelName'],
                        'serialNumber': m['serialNumber']
                    }
                    for m in selected_mobiles
                ],
                'submittedImages': [],
                'status': 'pending',
                'createdAt': datetime.now(timezone.utc).isoformat()
            }
            await db.mobile_audit_tasks.insert_one(audit_task)


@router.get('/admin/mobile-inventory')
async def get_mobile_inventory(date: str = None, store_id: str = None, current_user: User = Depends(get_current_user)):
    """Get mobile inventory."""
    require_admin(current_user)
    
    query = {}
    if date:
        query['uploadDate'] = date
    if store_id:
        query['storeId'] = store_id
    
    inventory = await db.mobile_inventory.find(query, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    return inventory


@router.get('/admin/mobile-inventory-stats')
async def get_mobile_inventory_stats(current_user: User = Depends(get_current_user)):
    """Get mobile inventory statistics."""
    require_admin(current_user)
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    total_inventory = await db.mobile_inventory.count_documents({'uploadDate': today})
    total_stores = len(await db.mobile_inventory.distinct('storeId', {'uploadDate': today}))
    
    audit_tasks = await db.mobile_audit_tasks.find({'date': today}, {'_id': 0}).to_list(500)
    
    completed_audits = len([t for t in audit_tasks if t.get('status') == 'completed'])
    partial_audits = len([t for t in audit_tasks if t.get('status') == 'partial'])
    pending_audits = len([t for t in audit_tasks if t.get('status') == 'pending'])
    
    return {
        'date': today,
        'totalInventoryItems': total_inventory,
        'totalStores': total_stores,
        'auditStats': {
            'completed': completed_audits,
            'partial': partial_audits,
            'pending': pending_audits,
            'total': len(audit_tasks)
        }
    }


@router.get('/admin/download-inventory-template')
async def download_inventory_template(current_user: User = Depends(get_current_user)):
    """Download template for mobile inventory upload."""
    require_admin(current_user)
    
    wb = Workbook()
    ws = wb.active
    ws.title = 'Mobile Inventory Template'
    
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    headers = ['Store Code', 'Model Name', 'Serial Number']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    ws.append(['STR001', 'Samsung Galaxy S24', 'IMEI123456789012345'])
    ws.append(['STR001', 'iPhone 15 Pro', 'IMEI987654321098765'])
    ws.append(['STR002', 'OnePlus 12', 'IMEI111222333444555'])
    
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 25
    ws.column_dimensions['C'].width = 25
    
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=mobile_inventory_template.xlsx'}
    )


@router.get('/admin/mobile-audit-results')
async def get_mobile_audit_results(date: str = None, current_user: User = Depends(get_current_user)):
    """Get mobile audit results for admin."""
    require_admin(current_user)
    
    query = {}
    if date:
        query['date'] = date
    else:
        query['date'] = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    audit_tasks = await db.mobile_audit_tasks.find(query, {'_id': 0}).to_list(500)
    
    # Batch fetch all stores to avoid N+1 queries
    store_ids = list(set(t['storeId'] for t in audit_tasks if t.get('storeId')))
    stores = await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(len(store_ids) or 1)
    store_map = {s['storeId']: s for s in stores}
    
    for task in audit_tasks:
        store = store_map.get(task.get('storeId'))
        task['storeName'] = store.get('name', 'Unknown') if store else 'Unknown'
    
    return audit_tasks


# ==================== MANAGER - MOBILE AUDIT ====================

@router.get('/manager/mobile-audit')
async def get_manager_mobile_audit(current_user: User = Depends(get_current_user)):
    """Get today's mobile audit task for the manager."""
    require_manager(current_user)
    
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    audit_task = await db.mobile_audit_tasks.find_one(
        {'storeId': current_user.storeId, 'date': today},
        {'_id': 0}
    )
    
    if not audit_task:
        return {'hasAuditTask': False, 'message': 'No mobile audit task for today'}
    
    return {
        'hasAuditTask': True,
        'auditTask': audit_task
    }


@router.post('/manager/submit-mobile-audit')
async def submit_mobile_audit(audit_data: dict, current_user: User = Depends(get_current_user)):
    """Submit a mobile audit photo with AI verification."""
    try:
        require_manager(current_user)
        logger.info(f"Mobile audit submission from user {current_user.id}")
        
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        
        audit_task = await db.mobile_audit_tasks.find_one(
            {'storeId': current_user.storeId, 'date': today},
            {'_id': 0}
        )
        
        if not audit_task:
            logger.warning(f"No audit task found for store {current_user.storeId} on {today}")
            raise HTTPException(status_code=404, detail='No mobile audit task found for today')
        
        mobile_id = audit_data.get('mobileId')
        image_url = audit_data.get('imageUrl')
        latitude = audit_data.get('latitude')
        longitude = audit_data.get('longitude')
        
        logger.info(f"Audit data: mobileId={mobile_id}, hasImage={bool(image_url)}, lat={latitude}, lon={longitude}")
        
        if not mobile_id or not image_url:
            raise HTTPException(status_code=400, detail='Mobile ID and image are required')
        
        # Find the expected serial number
        assigned_mobile = next(
            (m for m in audit_task.get('assignedMobiles', []) if m.get('id') == mobile_id),
            None
        )
        
        if not assigned_mobile:
            logger.warning(f"Mobile {mobile_id} not found in audit task")
            raise HTTPException(status_code=404, detail='Mobile not found in audit task')
        
        expected_serial = assigned_mobile.get('serialNumber', '')
        logger.info(f"Expected serial: {expected_serial}")
        
        # Geo-fencing check
        store = await db.stores.find_one({'storeId': current_user.storeId}, {'_id': 0})
        if store and store.get('latitude') and store.get('longitude') and latitude and longitude:
            distance = calculate_distance_meters(
                latitude,
                longitude,
                store['latitude'],
                store['longitude']
            )
            logger.info(f"Geo-fence check: distance={round(distance)}m, limit={GEOFENCE_RADIUS_METERS}m")
            
            if distance > GEOFENCE_RADIUS_METERS:
                logger.warning(f"Geo-fence violation: {round(distance)}m > {GEOFENCE_RADIUS_METERS}m")
                raise HTTPException(
                    status_code=400,
                    detail=f'You must be within {GEOFENCE_RADIUS_METERS} meters of the store to submit audit. Current distance: {round(distance)} meters'
                )
        
        # AI Verification
        logger.info("Starting AI verification...")
        verification_result = await verify_serial_number_in_image(image_url, expected_serial)
        logger.info(f"AI verification result: {verification_result.get('status')}, confidence: {verification_result.get('confidence')}")
        
        # Create the submitted image record
        submitted_image = {
            'mobileId': mobile_id,
            'imageUrl': image_url,
            'submittedAt': datetime.now(timezone.utc).isoformat(),
            'latitude': latitude,
            'longitude': longitude,
            'expectedSerial': expected_serial,
            'verification': verification_result,  # Store as 'verification' for consistency
            'verificationStatus': verification_result.get('status', 'needs_review'),
            'extractedSerial': verification_result.get('extracted_serial', '')
        }
        
        await db.mobile_audit_tasks.update_one(
            {'storeId': current_user.storeId, 'date': today},
            {
                '$push': {'submittedImages': submitted_image},
                '$set': {'updatedAt': datetime.now(timezone.utc).isoformat()}
            }
        )
        
        # Update task status
        updated_task = await db.mobile_audit_tasks.find_one(
            {'storeId': current_user.storeId, 'date': today},
            {'_id': 0}
        )
        
        total_mobiles = len(updated_task.get('assignedMobiles', []))
        submitted_count = len(updated_task.get('submittedImages', []))
        
        if submitted_count >= total_mobiles:
            new_status = 'completed'
        elif submitted_count > 0:
            new_status = 'partial'
        else:
            new_status = 'pending'
        
        await db.mobile_audit_tasks.update_one(
            {'storeId': current_user.storeId, 'date': today},
            {'$set': {'status': new_status}}
        )
        
        logger.info(f"Mobile audit submitted successfully. Status: {new_status}, {submitted_count}/{total_mobiles}")
        
        # If verification failed or needs review, create a failed audit resolution
        verification_status = verification_result.get('status', 'needs_review')
        if verification_status in ['failed', 'needs_review']:
            logger.info(f"Creating failed audit resolution for status: {verification_status}")
            
            # Get store details
            store_name = store.get('name', 'Unknown Store') if store else 'Unknown Store'
            
            # Get retail head for this store
            retail_head_id = store.get('assignedHeadId') if store else None
            retail_head_email = ""
            if retail_head_id:
                head_user = await db.users.find_one({'id': retail_head_id}, {'_id': 0, 'email': 1})
                retail_head_email = head_user.get('email', '') if head_user else ""
            
            # Create failed audit resolution record
            failed_resolution = {
                'id': str(uuid.uuid4()),
                'auditTaskId': updated_task.get('id', ''),
                'auditDate': today,
                'storeId': current_user.storeId,
                'storeName': store_name,
                'mobileId': mobile_id,
                'modelName': target_mobile.get('model', 'Unknown'),
                'expectedSerial': expected_serial,
                'originalImageUrl': image_url,
                'originalSubmittedAt': datetime.now(timezone.utc).isoformat(),
                'foundSerials': verification_result.get('found_serials', []),
                'aiConfidence': verification_result.get('confidence', 0),
                'aiMessage': verification_result.get('message', ''),
                'managerId': current_user.id,
                'managerEmail': current_user.email,
                'retailHeadId': retail_head_id or '',
                'retailHeadEmail': retail_head_email,
                'status': 'pending',
                'createdAt': datetime.now(timezone.utc).isoformat(),
                'updatedAt': datetime.now(timezone.utc).isoformat()
            }
            
            await db.failed_audit_resolutions.insert_one(failed_resolution)
            logger.info(f"Created failed audit resolution: {failed_resolution['id']}")
        
        return {
            'success': True,
            'message': 'Audit photo submitted successfully',
            'verification': verification_result,
            'taskStatus': new_status,
            'submittedCount': submitted_count,
            'totalRequired': total_mobiles
        }
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"Mobile audit submission error: {str(e)}\n{traceback.format_exc()}"
        logger.error(error_msg)
        raise HTTPException(status_code=500, detail=f"Mobile audit submission failed: {str(e)}")


# ==================== RETAIL HEAD - MOBILE AUDIT REVIEW ====================

@router.get('/head/mobile-audit-results')
async def get_head_mobile_audit_results(date: str = None, current_user: User = Depends(get_current_user)):
    """Get mobile audit results for retail head's assigned stores."""
    require_head(current_user)
    
    query = {
        'storeId': {'$in': current_user.assignedStores or []}
    }
    if date:
        query['date'] = date
    else:
        query['date'] = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    
    audit_tasks = await db.mobile_audit_tasks.find(query, {'_id': 0}).to_list(500)
    
    # Batch fetch all stores to avoid N+1 queries
    store_ids = list(set(t['storeId'] for t in audit_tasks if t.get('storeId')))
    stores = await db.stores.find({'storeId': {'$in': store_ids}}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(len(store_ids) or 1)
    store_map = {s['storeId']: s for s in stores}
    
    for task in audit_tasks:
        store = store_map.get(task.get('storeId'))
        task['storeName'] = store.get('name', 'Unknown') if store else 'Unknown'
    
    return audit_tasks
