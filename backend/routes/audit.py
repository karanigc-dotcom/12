"""Mobile Audit routes - inventory management and serial number verification."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone
from typing import Optional
import io
import uuid
import random
import logging
import traceback
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import openpyxl
from pydantic import BaseModel

from core.security import User, get_current_user, require_admin, require_head, require_manager
from core.database import db
from core.config import MAX_PAGE_SIZE, GEOFENCE_RADIUS_METERS
from services.geo import calculate_distance_meters
from services.ai_verification import verify_serial_number_in_image

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Mobile Audit"])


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

        # Clear any existing inventory for today before inserting
        # (re-upload replaces the previous upload for the same date)
        deleted = await db.mobile_inventory.delete_many({'uploadDate': today})
        if deleted.deleted_count > 0:
            logger.info(f"Cleared {deleted.deleted_count} existing inventory items for {today}")

        results = {
            'success': [],
            'errors': [],
            'total': 0,
            'previousItemsCleared': deleted.deleted_count
        }

        # Track seen serial numbers to prevent duplicates within the same upload
        seen_serials = set()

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

                # Skip duplicate serial numbers within the same file
                if serial_number in seen_serials:
                    results['errors'].append({
                        'row': row_idx,
                        'storeCode': store_code,
                        'error': f'Duplicate serial number {serial_number} — skipped'
                    })
                    continue
                seen_serials.add(serial_number)

                inventory_item = {
                    'id': str(uuid.uuid4()),
                    'storeId': store_code,
                    'modelName': model_name,
                    'serialNumber': serial_number,
                    'uploadDate': today,
                    'createdAt': datetime.now(timezone.utc).isoformat()
                }

                results['success'].append(inventory_item)

            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeCode': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })

        # Bulk insert all valid items at once (much faster than individual inserts)
        if results['success']:
            await db.mobile_inventory.insert_many(results['success'], ordered=False)
            await generate_mobile_audit_tasks(today)

        # Slim down success list for response (don't return full docs)
        results['inserted'] = len(results['success'])
        results['success'] = [{'storeCode': s['storeId'], 'serialNumber': s['serialNumber']} for s in results['success'][:20]]

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


async def generate_mobile_audit_tasks(date: str) -> int:
    """Generate random mobile audit tasks for all stores with inventory.
    Prioritises serial numbers that haven't been audited yet so that
    over a period of days every phone gets checked before repeats happen."""
    stores_with_inventory = await db.mobile_inventory.distinct('storeId', {'uploadDate': date})

    for store_id in stores_with_inventory:
        # Skip if task already exists for today
        existing_task = await db.mobile_audit_tasks.find_one({
            'storeId': store_id,
            'date': date
        })
        if existing_task:
            continue

        # Today's inventory for this store
        inventory = await db.mobile_inventory.find(
            {'storeId': store_id, 'uploadDate': date},
            {'_id': 0}
        ).to_list(1000)

        if not inventory:
            continue

        # Collect all serial numbers previously assigned for this store
        past_audits = await db.mobile_audit_tasks.find(
            {'storeId': store_id, 'date': {'$ne': date}},
            {'_id': 0, 'assignedMobiles.serialNumber': 1}
        ).to_list(5000)

        previously_audited = set()
        for audit in past_audits:
            for m in audit.get('assignedMobiles', []):
                sn = m.get('serialNumber')
                if sn:
                    previously_audited.add(sn)

        # Split today's stock into unaudited vs already-audited
        unaudited = [m for m in inventory if m['serialNumber'] not in previously_audited]
        audited_in_stock = [m for m in inventory if m['serialNumber'] in previously_audited]

        # If every phone in today's stock has been audited before, reset
        if not unaudited:
            unaudited = inventory
            audited_in_stock = []

        # Pick up to 3: prefer unaudited, fill remainder from audited
        if len(unaudited) >= 3:
            selected_mobiles = random.sample(unaudited, 3)
        else:
            selected_mobiles = list(unaudited)
            remaining = 3 - len(selected_mobiles)
            if remaining > 0 and audited_in_stock:
                fill = random.sample(audited_in_stock, min(remaining, len(audited_in_stock)))
                selected_mobiles.extend(fill)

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
        # If AI verification is successful (verified), we don't store the image to save space
        # We only keep the verification metadata
        verification_status = verification_result.get('status', 'needs_review')
        store_image = verification_status != 'verified'  # Only store image if NOT verified

        submitted_image = {
            'mobileId': mobile_id,
            'imageUrl': image_url if store_image else None,  # Delete image if verified
            'imageDeletedAfterVerification': not store_image,  # Flag to indicate image was deleted
            'submittedAt': datetime.now(timezone.utc).isoformat(),
            'latitude': latitude,
            'longitude': longitude,
            'expectedSerial': expected_serial,
            'verification': verification_result,  # Store as 'verification' for consistency
            'verificationStatus': verification_status,
            'extractedSerial': verification_result.get('extracted_serial', '')
        }

        if not store_image:
            logger.info("AI verification successful - image deleted from storage, keeping metadata only")

        # Remove any existing submission for the same mobileId (prevents duplicates on retry)
        await db.mobile_audit_tasks.update_one(
            {'storeId': current_user.storeId, 'date': today},
            {'$pull': {'submittedImages': {'mobileId': mobile_id}}}
        )

        # Now push the new/updated submission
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
        submitted_mobile_ids = {img.get('mobileId') for img in updated_task.get('submittedImages', [])}
        submitted_count = len(submitted_mobile_ids)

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
                'modelName': assigned_mobile.get('model', 'Unknown'),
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

            # Immediate dual-tier Telegram alert (Tier-1 manager+head + Tier-2 admins+power users)
            try:
                from services import telegram_alerts
                await telegram_alerts.notify_mobile_audit_failed(
                    store_id=current_user.storeId,
                    model_name=assigned_mobile.get('modelName') or assigned_mobile.get('model', 'Unknown'),
                    expected_serial=expected_serial,
                    ai_message=verification_result.get('message', ''),
                    audit_date=today,
                )
            except Exception as tg_err:
                logger.error(f"Failed-audit Telegram alert error (non-fatal): {tg_err}")

        return {
            'success': True,
            'message': 'Audit photo submitted successfully' + (' - image deleted after successful verification' if not store_image else ''),
            'verification': verification_result,
            'imageDeleted': not store_image,  # Inform frontend that image was deleted after verification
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



# ==================== FAILED AUDIT RESOLUTIONS ====================

@router.get('/head/failed-audits')
async def get_head_failed_audits(current_user: User = Depends(get_current_user)):
    """Get all pending failed audit resolutions for retail head's assigned stores.
    These persist until resolved, regardless of date."""
    require_head(current_user)

    # Get all unresolved failed audits for this retail head's stores
    query = {
        'storeId': {'$in': current_user.assignedStores or []},
        'status': {'$in': ['pending', 'resolution_submitted']}  # Not yet approved
    }

    failed_audits = await db.failed_audit_resolutions.find(query, {'_id': 0}).sort('createdAt', -1).to_list(500)

    return {
        'failedAudits': failed_audits,
        'totalPending': len([a for a in failed_audits if a.get('status') == 'pending']),
        'totalAwaitingReview': len([a for a in failed_audits if a.get('status') == 'resolution_submitted'])
    }


@router.get('/head/failed-audits/stats')
async def get_head_failed_audit_stats(current_user: User = Depends(get_current_user)):
    """Get statistics for failed audits across all assigned stores."""
    require_head(current_user)

    store_ids = current_user.assignedStores or []

    # Count by status
    pending_count = await db.failed_audit_resolutions.count_documents({
        'storeId': {'$in': store_ids},
        'status': 'pending'
    })

    awaiting_review = await db.failed_audit_resolutions.count_documents({
        'storeId': {'$in': store_ids},
        'status': 'resolution_submitted'
    })

    resolved_count = await db.failed_audit_resolutions.count_documents({
        'storeId': {'$in': store_ids},
        'status': 'approved'
    })

    # Get stores with pending issues
    pipeline = [
        {'$match': {'storeId': {'$in': store_ids}, 'status': {'$in': ['pending', 'resolution_submitted']}}},
        {'$group': {'_id': '$storeId', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}}
    ]
    stores_with_issues = await db.failed_audit_resolutions.aggregate(pipeline).to_list(100)

    return {
        'pending': pending_count,
        'awaitingReview': awaiting_review,
        'resolved': resolved_count,
        'totalUnresolved': pending_count + awaiting_review,
        'storesWithIssues': len(stores_with_issues)
    }


@router.post('/head/failed-audits/review')
async def review_failed_audit(
    resolution_id: str,
    action: str,  # approve, reject, request_resubmit
    note: str = None,
    current_user: User = Depends(get_current_user)
):
    """Retail Head reviews a failed audit resolution.
    Can approve directly from 'pending' status if AI misread the serial number.
    """
    require_head(current_user)

    # Find the resolution
    resolution = await db.failed_audit_resolutions.find_one(
        {'id': resolution_id},
        {'_id': 0}
    )

    if not resolution:
        raise HTTPException(status_code=404, detail='Resolution not found')

    # Verify store is assigned to this head
    if resolution.get('storeId') not in (current_user.assignedStores or []):
        raise HTTPException(status_code=403, detail='Not authorized to review this resolution')

    # Validate action
    if action not in ['approve', 'reject', 'request_resubmit']:
        raise HTTPException(status_code=400, detail='Invalid action. Must be: approve, reject, or request_resubmit')

    # Update based on action
    update_data = {
        'reviewedBy': current_user.id,
        'reviewedAt': datetime.now(timezone.utc).isoformat(),
        'reviewNote': note,
        'updatedAt': datetime.now(timezone.utc).isoformat()
    }

    current_status = resolution.get('status', '')

    if action == 'approve':
        update_data['status'] = 'approved'

        # Track if this was a direct approval (from pending status without resolution image)
        if current_status == 'pending' and not resolution.get('resolutionImageUrl'):
            update_data['directApprovalByRM'] = True
            update_data['approvalType'] = 'direct_rm_verification'
            logger.info(f"Direct RM approval for resolution {resolution_id} - AI misread correction")
        else:
            update_data['approvalType'] = 'resolution_reviewed'

        # Also update the original audit task submission status
        await db.mobile_audit_tasks.update_one(
            {
                'storeId': resolution.get('storeId'),
                'date': resolution.get('auditDate'),
                'submittedImages.mobileId': resolution.get('mobileId')
            },
            {
                '$set': {
                    'submittedImages.$.verification.status': 'verified',
                    'submittedImages.$.verification.manuallyApproved': True,
                    'submittedImages.$.verification.approvedBy': current_user.id,
                    'submittedImages.$.verification.approvedAt': datetime.now(timezone.utc).isoformat(),
                    'submittedImages.$.verification.approvalType': update_data.get('approvalType', 'manual')
                }
            }
        )
    elif action == 'reject':
        update_data['status'] = 'rejected'
    else:  # request_resubmit
        update_data['status'] = 'pending'
        update_data['resolutionImageUrl'] = None
        update_data['resolutionSubmittedAt'] = None

    await db.failed_audit_resolutions.update_one(
        {'id': resolution_id},
        {'$set': update_data}
    )

    return {
        'success': True,
        'message': f'Resolution {action}d successfully',
        'newStatus': update_data.get('status', 'updated'),
        'approvalType': update_data.get('approvalType') if action == 'approve' else None
    }


@router.get('/manager/pending-resolutions')
async def get_manager_pending_resolutions(current_user: User = Depends(get_current_user)):
    """Get pending failed audit resolutions for the manager's store."""
    require_manager(current_user)

    # Get resolutions for this manager's store (including those awaiting review)
    resolutions = await db.failed_audit_resolutions.find(
        {
            'storeId': current_user.storeId,
            'status': {'$in': ['pending', 'rejected', 'resolution_submitted']}
        },
        {'_id': 0}
    ).sort('createdAt', -1).to_list(100)

    return {
        'resolutions': resolutions,
        'count': len(resolutions)
    }


class ResolutionSubmission(BaseModel):
    """Model for resolution submission request body."""
    resolution_id: str
    image_url: str
    note: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@router.post('/manager/submit-resolution')
async def submit_resolution(
    submission: ResolutionSubmission,
    current_user: User = Depends(get_current_user)
):
    """Manager submits a new photo for failed audit resolution."""
    require_manager(current_user)

    # Find the resolution
    resolution = await db.failed_audit_resolutions.find_one(
        {'id': submission.resolution_id},
        {'_id': 0}
    )

    if not resolution:
        raise HTTPException(status_code=404, detail='Resolution not found')

    # Verify it belongs to manager's store
    if resolution.get('storeId') != current_user.storeId:
        raise HTTPException(status_code=403, detail='Not authorized to submit for this resolution')

    # Verify status allows submission
    if resolution.get('status') not in ['pending', 'rejected']:
        raise HTTPException(status_code=400, detail='Resolution is not in a state that allows submission')

    # Geo-fencing check
    store = await db.stores.find_one({'storeId': current_user.storeId}, {'_id': 0})
    if store and store.get('latitude') and store.get('longitude') and submission.latitude and submission.longitude:
        distance = calculate_distance_meters(
            submission.latitude, submission.longitude,
            store['latitude'], store['longitude']
        )
        if distance > GEOFENCE_RADIUS_METERS:
            raise HTTPException(
                status_code=400,
                detail=f'You must be within {GEOFENCE_RADIUS_METERS} meters of the store to submit. Current distance: {round(distance)} meters'
            )

    # Run AI verification on the new image
    expected_serial = resolution.get('expectedSerial', '')
    logger.info(f"Running AI verification for resolution {submission.resolution_id}, expected serial: {expected_serial}")
    verification_result = await verify_serial_number_in_image(submission.image_url, expected_serial)
    logger.info(f"AI verification result: {verification_result.get('status')}")

    # Update the resolution
    update_data = {
        'resolutionImageUrl': submission.image_url,
        'resolutionSubmittedAt': datetime.now(timezone.utc).isoformat(),
        'resolutionNote': submission.note,
        'resolutionLatitude': submission.latitude,
        'resolutionLongitude': submission.longitude,
        'resolutionVerification': verification_result,
        'status': 'resolution_submitted',
        'updatedAt': datetime.now(timezone.utc).isoformat()
    }

    # If AI verification passes, auto-mark for easy approval
    if verification_result.get('status') == 'verified':
        update_data['aiVerifiedOnResubmit'] = True

    await db.failed_audit_resolutions.update_one(
        {'id': submission.resolution_id},
        {'$set': update_data}
    )

    return {
        'success': True,
        'message': 'Resolution photo submitted successfully',
        'verification': verification_result,
        'autoVerified': verification_result.get('status') == 'verified'
    }
