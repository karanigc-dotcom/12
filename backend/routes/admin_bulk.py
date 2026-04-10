"""Admin bulk operations - upload users, stores, coordinates."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone
import io
import uuid
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
import openpyxl

from core.security import User, hash_password, get_current_user
from core.database import db
from core.config import MAX_PAGE_SIZE

router = APIRouter(prefix="/admin", tags=["Admin Bulk Operations"])


def require_admin(current_user: User):
    """Verify user is admin."""
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail='Admin access required')


@router.post('/bulk-upload-users')
async def bulk_upload_users(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk upload users — supports all 11 roles. Header-aware."""
    require_admin(current_user)

    VALID_ROLES = {'admin', 'power_user', 'head', 'head_mobile', 'head_marketing', 'head_accounts',
                   'manager', 'manager_mobile', 'manager_accounts', 'promoter_incharge', 'promoter'}
    MANAGER_ROLES = {'manager', 'manager_mobile', 'manager_accounts'}

    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')

    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
        results = {'created': 0, 'skipped': 0, 'errors': [], 'total': 0}

        # Header-aware column mapping
        headers = [str(c.value or '').strip().lower() for c in ws[1]]
        col_map = {}
        for i, h in enumerate(headers):
            if 'login' in h or 'email' in h:
                col_map['email'] = i
            elif 'password' in h or 'pwd' in h:
                col_map['password'] = i
            elif 'role' in h:
                col_map['role'] = i
            elif 'store' in h and ('id' in h or 'code' in h):
                col_map['storeId'] = i

        def get(row, key, default=''):
            idx = col_map.get(key)
            if idx is not None and idx < len(row) and row[idx] is not None:
                val = str(row[idx]).strip()
                if val in ('None', 'nan', '#REF!', '#N/A'):
                    return default
                return val
            return default

        # Pre-load existing emails for fast dupe check
        existing_emails = {u['email'] for u in await db.users.find({}, {'_id': 0, 'email': 1}).to_list(10000)}
        store_names = {s['storeId']: s.get('name', '') for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(5000)}

        from pymongo import InsertOne
        user_ops = []

        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            results['total'] += 1
            try:
                email = get(row, 'email')
                password = get(row, 'password')
                role = get(row, 'role', 'manager').lower()
                store_id = get(row, 'storeId')

                if not email or not password:
                    results['errors'].append({'row': row_idx, 'email': email or 'N/A', 'error': 'Login ID and Password required'})
                    continue

                if role not in VALID_ROLES:
                    results['errors'].append({'row': row_idx, 'email': email, 'error': f'Invalid role: {role}. Valid: {", ".join(sorted(VALID_ROLES))}'})
                    continue

                if role in MANAGER_ROLES and not store_id:
                    results['errors'].append({'row': row_idx, 'email': email, 'error': f'{role} requires StoreId'})
                    continue

                if email in existing_emails:
                    results['skipped'] += 1
                    continue

                user_doc = {
                    'id': str(uuid.uuid4()),
                    'email': email,
                    'password': hash_password(password),
                    'role': role,
                    'storeId': store_id if role in MANAGER_ROLES else None,
                    'storeName': store_names.get(store_id, '') if store_id else None,
                    'assignedStores': [],
                    'assignedRetailHeads': [],
                    'createdAt': datetime.now(timezone.utc).isoformat(),
                }
                user_ops.append(InsertOne(user_doc))
                existing_emails.add(email)
                results['created'] += 1

                # Link specialized managers to their store
                if store_id and role == 'manager_mobile':
                    await db.stores.update_one({'storeId': store_id}, {'$set': {'storeManagerMobileId': user_doc['id'], 'storeManagerMobileName': email}})
                elif store_id and role == 'manager_accounts':
                    await db.stores.update_one({'storeId': store_id}, {'$set': {'storeAccountsId': user_doc['id'], 'storeAccountsName': email}})

            except Exception as e:
                results['errors'].append({'row': row_idx, 'email': get(row, 'email', 'N/A'), 'error': str(e)})

        if user_ops:
            await db.users.bulk_write(user_ops, ordered=False)

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process file: {str(e)}')


@router.post('/bulk-upload-stores')
async def bulk_upload_stores(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk upload stores from Excel file."""
    require_admin(current_user)
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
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
                store_id = str(row[0]).strip() if row[0] else None
                name = str(row[1]).strip() if row[1] else None
                retail_head_email = str(row[2]).strip() if row[2] else None
                rh_mobile_email = str(row[3]).strip() if len(row) > 3 and row[3] else None
                marketing_head_email = str(row[4]).strip() if len(row) > 4 and row[4] else None
                accounts_head_email = str(row[5]).strip() if len(row) > 5 and row[5] else None
                sm_mobile_email = str(row[6]).strip() if len(row) > 6 and row[6] else None
                sm_accounts_email = str(row[7]).strip() if len(row) > 7 and row[7] else None
                latitude = float(row[8]) if len(row) > 8 and row[8] else None
                longitude = float(row[9]) if len(row) > 9 and row[9] else None
                
                if not store_id or not name or not retail_head_email:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id or 'N/A',
                        'error': 'StoreId, Name, and RetailHeadEmail are required'
                    })
                    continue
                
                retail_head = await db.users.find_one({'email': retail_head_email, 'role': 'head'}, {'_id': 0})
                if not retail_head:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Retail head with email {retail_head_email} not found'
                    })
                    continue
                
                existing = await db.stores.find_one({'storeId': store_id})
                if existing:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': 'Store already exists'
                    })
                    continue

                # Resolve optional heads/managers by email
                optional_roles = {
                    'retailHeadMobile': (rh_mobile_email, 'head_mobile'),
                    'marketingHead': (marketing_head_email, 'head_marketing'),
                    'accountsHead': (accounts_head_email, 'head_accounts'),
                    'storeManagerMobile': (sm_mobile_email, 'manager_mobile'),
                    'storeAccounts': (sm_accounts_email, 'manager_accounts'),
                }
                resolved = {}
                for field, (email, role) in optional_roles.items():
                    if email:
                        u = await db.users.find_one({'email': email, 'role': role}, {'_id': 0})
                        if u:
                            resolved[f'{field}Id'] = u['id']
                            resolved[f'{field}Name'] = u['email']
                        else:
                            results['errors'].append({
                                'row': row_idx,
                                'storeId': store_id,
                                'error': f'{field} with email {email} (role={role}) not found — skipping this field'
                            })

                store_dict = {
                    'id': str(uuid.uuid4()),
                    'storeId': store_id,
                    'name': name,
                    'retailHeadId': retail_head['id'],
                    'retailHeadName': retail_head['email'],
                    'retailHeadMobileId': resolved.get('retailHeadMobileId'),
                    'retailHeadMobileName': resolved.get('retailHeadMobileName'),
                    'marketingHeadId': resolved.get('marketingHeadId'),
                    'marketingHeadName': resolved.get('marketingHeadName'),
                    'accountsHeadId': resolved.get('accountsHeadId'),
                    'accountsHeadName': resolved.get('accountsHeadName'),
                    'storeManagerMobileId': resolved.get('storeManagerMobileId'),
                    'storeManagerMobileName': resolved.get('storeManagerMobileName'),
                    'storeAccountsId': resolved.get('storeAccountsId'),
                    'storeAccountsName': resolved.get('storeAccountsName'),
                    'latitude': latitude,
                    'longitude': longitude,
                    'createdAt': datetime.now(timezone.utc).isoformat()
                }
                
                await db.stores.insert_one(store_dict)
                
                # Add store to all assigned heads
                for uid in [retail_head['id'], resolved.get('retailHeadMobileId'), resolved.get('marketingHeadId'), resolved.get('accountsHeadId')]:
                    if uid:
                        await db.users.update_one({'id': uid}, {'$addToSet': {'assignedStores': store_id}})
                # Set storeId for manager types
                for uid in [resolved.get('storeManagerMobileId'), resolved.get('storeAccountsId')]:
                    if uid:
                        await db.users.update_one({'id': uid}, {'$set': {'storeId': store_id}})
                
                results['success'].append({
                    'row': row_idx,
                    'storeId': store_id,
                    'name': name
                })
                
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeId': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


@router.post('/bulk-update-coordinates')
async def bulk_update_coordinates(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk update store coordinates from Excel file."""
    require_admin(current_user)
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')
    
    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        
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
                store_id = str(row[0]).strip() if row[0] else None
                latitude = float(row[1]) if row[1] else None
                longitude = float(row[2]) if row[2] else None
                
                if not store_id:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': 'N/A',
                        'error': 'StoreId is required'
                    })
                    continue
                
                if latitude is None or longitude is None:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': 'Both Latitude and Longitude are required'
                    })
                    continue
                
                if not (-90 <= latitude <= 90):
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Invalid latitude: {latitude}. Must be between -90 and 90'
                    })
                    continue
                
                if not (-180 <= longitude <= 180):
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Invalid longitude: {longitude}. Must be between -180 and 180'
                    })
                    continue
                
                result = await db.stores.update_one(
                    {'storeId': store_id},
                    {'$set': {'latitude': latitude, 'longitude': longitude}}
                )
                
                if result.matched_count == 0:
                    results['errors'].append({
                        'row': row_idx,
                        'storeId': store_id,
                        'error': f'Store with ID {store_id} not found'
                    })
                    continue
                
                results['success'].append({
                    'row': row_idx,
                    'storeId': store_id,
                    'latitude': latitude,
                    'longitude': longitude
                })
                
            except ValueError as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeId': str(row[0]) if row[0] else 'N/A',
                    'error': f'Invalid number format: {str(e)}'
                })
            except Exception as e:
                results['errors'].append({
                    'row': row_idx,
                    'storeId': str(row[0]) if row[0] else 'N/A',
                    'error': str(e)
                })
        
        return results
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


@router.get('/export-stores-for-coordinates')
async def export_stores_for_coordinates(current_user: User = Depends(get_current_user)):
    """Export stores template for adding coordinates."""
    require_admin(current_user)
    
    stores = await db.stores.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
    
    wb = Workbook()
    ws = wb.active
    ws.title = 'Store Coordinates'
    
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    headers = ['StoreId', 'Latitude', 'Longitude', 'StoreName (Reference)']
    ws.append(headers)
    
    for store in stores:
        ws.append([
            store.get('storeId', ''),
            store.get('latitude', ''),
            store.get('longitude', ''),
            store.get('name', '')
        ])
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 25
    
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename=stores_coordinates.xlsx'}
    )


@router.get('/download-template/{template_type}')
async def download_template(template_type: str, current_user: User = Depends(get_current_user)):
    """Download template for bulk upload."""
    require_admin(current_user)
    
    wb = Workbook()
    ws = wb.active
    
    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    
    if template_type == 'users':
        ws.title = 'Users Template'
        headers = ['Login ID / Email', 'Password', 'Role', 'StoreId (for managers)', 'Notes']
        ws.append(headers)
        ws.append(['admin2@vp.com', 'pass123', 'admin', '', 'Admin — full access'])
        ws.append(['power1@vp.com', 'pass123', 'power_user', '', 'Power User — read-only admin view'])
        ws.append(['head1@vp.com', 'pass123', 'head', '', 'Retail Head — stores assigned separately'])
        ws.append(['headmobile1@vp.com', 'pass123', 'head_mobile', '', 'Retail Head Mobile'])
        ws.append(['headmktg1@vp.com', 'pass123', 'head_marketing', '', 'Marketing Head'])
        ws.append(['headacc1@vp.com', 'pass123', 'head_accounts', '', 'Accounts Head'])
        ws.append(['mgr1@vp.com', 'pass123', 'manager', 'STR001', 'Store Manager — needs StoreId'])
        ws.append(['mgrmob1@vp.com', 'pass123', 'manager_mobile', 'STR001', 'SM Mobile — needs StoreId'])
        ws.append(['mgracc1@vp.com', 'pass123', 'manager_accounts', 'STR001', 'SM Accounts — needs StoreId'])
        ws.append(['incharge1@vp.com', 'pass123', 'promoter_incharge', '', 'Promoter Incharge'])
        nf = PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid')
        nr = ws.max_row + 2
        ws.cell(row=nr, column=1, value='VALID ROLES: admin, power_user, head, head_mobile, head_marketing, head_accounts, manager, manager_mobile, manager_accounts, promoter_incharge. StoreId required for manager roles only. Use promoter module for promoter accounts.')
        ws.merge_cells(start_row=nr, start_column=1, end_row=nr, end_column=5)
        ws.cell(row=nr, column=1).fill = nf
        
    elif template_type == 'stores':
        ws.title = 'Stores Template'
        headers = ['StoreId', 'Name', 'RetailHeadEmail', 'RH Mobile Email', 'Marketing Head Email', 'Accounts Head Email', 'SM Mobile Email', 'SM Accounts Email', 'Latitude', 'Longitude']
        ws.append(headers)
        ws.append(['STR001', 'Downtown Store', 'head@retailflow.com', '', '', '', '', '', 26.8467, 80.9462])
        ws.append(['STR002', 'Uptown Store', 'head@retailflow.com', 'rhmobile@store.com', 'marketing@store.com', 'accounts@store.com', 'smmobile@store.com', 'smaccounts@store.com', 26.85, 80.95])
        # Add a note row
        note_fill = PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid')
        note_row = ws.max_row + 2
        ws.cell(row=note_row, column=1, value='NOTE: Only StoreId, Name, and RetailHeadEmail are required. All other columns are optional. Use email addresses of already-created users.')
        ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=10)
        ws.cell(row=note_row, column=1).fill = note_fill
    
    elif template_type == 'sales':
        ws.title = 'Sales Template'
        headers = ['BillNo', 'BillDate', 'StoreId', 'PromoterId', 'SKU', 'Category', 'Brand', 'Quantity', 'SalesValue', 'MOP1', 'MOP3', 'BillStatus']
        ws.append(headers)
        ws.append(['INV001', '2026-03-01', 'STR001', 'promoter-id', 'BAT-100AH', 'Battery', 'Exide', 5, 25000, 5500, 5200, 'Active'])
        ws.append(['INV002', '2026-03-01', 'STR001', 'promoter-id', 'UPS-500VA', 'UPS', 'Luminous', 3, 15000, 5200, 4900, 'Active'])

    elif template_type == 'brands':
        ws.title = 'Brands'
        headers = ['Brand Name', 'Category (Retail/Mobile/Finance)']
        ws.append(headers)
        ws.append(['Samsung', 'Mobile'])
        ws.append(['Exide', 'Retail'])
        ws.append(['Bajaj Finance', 'Finance'])

    elif template_type == 'promoters':
        ws.title = 'Promoters'
        headers = ['Name', 'Login ID', 'Password', 'Mobile', 'Brand', 'StoreId', 'Category (Retail/Mobile/Finance)', 'Weekly Off Day', 'Joining Date']
        ws.append(headers)
        ws.append(['John Doe', 'john_samsung', 'pass123', '9876543210', 'Samsung', 'STR001', 'Mobile', 'Sunday', '2026-01-15'])

    elif template_type == 'incentive-rules':
        ws.title = 'Incentive Rules'
        headers = ['Name', 'Type (per_unit/slab)', 'Rate Mode (flat/percent)', 'Category', 'Brand', 'SKU',
                   'Rate/Amount', 'Price Condition (none/at_mop1/mop1_less_pct/at_mop3/mop3_less_pct)',
                   'Price Threshold %', 'Valid From', 'Valid To', 'Active (yes/no)']
        ws.append(headers)
        ws.append(['Battery Per Unit', 'per_unit', 'flat', 'Battery', '', '', 250, 'none', '', '2026-01-01', '2027-12-31', 'yes'])
        ws.append(['SKU Bonus', 'per_unit', 'percent', '', 'Samsung', 'SAM-S24-256', 2.5, 'mop1_less_pct', 5, '2026-01-01', '2027-12-31', 'yes'])
        note_row = ws.max_row + 2
        nf = PatternFill(start_color='FFFBEB', end_color='FFFBEB', fill_type='solid')
        ws.cell(row=note_row, column=1, value='For slab rules: upload one row per slab with same Name. Slabs auto-group by Name. Rate/Amount = slab amount or %. Use "slab" type and put minQty in Rate/Amount column as "minQty:amount" format e.g., "100:15000"')
        ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=12)
        ws.cell(row=note_row, column=1).fill = nf

    else:
        raise HTTPException(status_code=400, detail='Invalid template type')
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    
    for column in ws.columns:
        max_length = 0
        column_letter = column[0].column_letter
        for cell in column:
            if cell.value:
                max_length = max(max_length, len(str(cell.value)))
        ws.column_dimensions[column_letter].width = max_length + 2
    
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    filename = f'{template_type}_template.xlsx'
    
    return StreamingResponse(
        excel_file,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@router.get('/export-stores-full')
async def export_stores_full(current_user: User = Depends(get_current_user)):
    """Export all stores with current assignments (emails) for bulk update."""
    require_admin(current_user)

    stores = await db.stores.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Stores'

    header_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)
    note_fill = PatternFill(start_color='ECFDF5', end_color='ECFDF5', fill_type='solid')

    headers = ['StoreId', 'Name', 'RetailHeadEmail', 'RH Mobile Email', 'Marketing Head Email',
               'Accounts Head Email', 'SM Mobile Email', 'SM Accounts Email', 'Latitude', 'Longitude']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal='center')

    for store in stores:
        ws.append([
            store.get('storeId', ''),
            store.get('name', ''),
            store.get('retailHeadName', ''),
            store.get('retailHeadMobileName', '') or '',
            store.get('marketingHeadName', '') or '',
            store.get('accountsHeadName', '') or '',
            store.get('storeManagerMobileName', '') or '',
            store.get('storeAccountsName', '') or '',
            store.get('latitude', ''),
            store.get('longitude', ''),
        ])

    # Highlight empty cells that can be filled
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=4, max_col=8):
        for cell in row:
            if not cell.value:
                cell.fill = note_fill  # Light green = fill me

    for col_letter in ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']:
        ws.column_dimensions[col_letter].width = 25

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename=stores_current_data_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'}
    )


@router.post('/bulk-update-stores')
async def bulk_update_stores(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk update existing stores — fill in missing head/manager assignments."""
    require_admin(current_user)

    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')

    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active

        results = {'success': [], 'errors': [], 'total': 0}

        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            results['total'] += 1

            try:
                store_id = str(row[0]).strip() if row[0] else None
                if not store_id:
                    results['errors'].append({'row': row_idx, 'storeId': 'N/A', 'error': 'StoreId is required'})
                    continue

                existing = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
                if not existing:
                    results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': 'Store not found'})
                    continue

                update = {}
                name = str(row[1]).strip() if row[1] else None
                if name:
                    update['name'] = name

                # Resolve each role column by email
                role_cols = [
                    (2, 'retailHeadId', 'retailHeadName', 'head'),
                    (3, 'retailHeadMobileId', 'retailHeadMobileName', 'head_mobile'),
                    (4, 'marketingHeadId', 'marketingHeadName', 'head_marketing'),
                    (5, 'accountsHeadId', 'accountsHeadName', 'head_accounts'),
                    (6, 'storeManagerMobileId', 'storeManagerMobileName', 'manager_mobile'),
                    (7, 'storeAccountsId', 'storeAccountsName', 'manager_accounts'),
                ]

                for col_idx, id_field, name_field, role in role_cols:
                    email = str(row[col_idx]).strip() if len(row) > col_idx and row[col_idx] else None
                    if not email:
                        continue
                    u = await db.users.find_one({'email': email, 'role': role}, {'_id': 0})
                    if u:
                        old_id = existing.get(id_field)
                        update[id_field] = u['id']
                        update[name_field] = u['email']
                        # Update assignedStores for head types
                        if role.startswith('head'):
                            if old_id and old_id != u['id']:
                                await db.users.update_one({'id': old_id}, {'$pull': {'assignedStores': store_id}})
                            await db.users.update_one({'id': u['id']}, {'$addToSet': {'assignedStores': store_id}})
                        # Set storeId for manager types
                        if role.startswith('manager'):
                            await db.users.update_one({'id': u['id']}, {'$set': {'storeId': store_id}})
                    else:
                        results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': f'{role} with email {email} not found'})

                # Latitude/Longitude
                lat = float(row[8]) if len(row) > 8 and row[8] else None
                lon = float(row[9]) if len(row) > 9 and row[9] else None
                if lat is not None:
                    update['latitude'] = lat
                if lon is not None:
                    update['longitude'] = lon

                if update:
                    await db.stores.update_one({'storeId': store_id}, {'$set': update})
                    results['success'].append({'row': row_idx, 'storeId': store_id, 'fieldsUpdated': list(update.keys())})
                else:
                    results['success'].append({'row': row_idx, 'storeId': store_id, 'fieldsUpdated': []})

            except Exception as e:
                results['errors'].append({'row': row_idx, 'storeId': str(row[0]) if row[0] else 'N/A', 'error': str(e)})

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process file: {str(e)}')



@router.post('/bulk-upload-incentive-rules')
async def bulk_upload_incentive_rules(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk upload incentive rules. Per-unit rules: one row each. Slab rules: one row per slab, grouped by Name."""
    require_admin(current_user)
    contents = await file.read()
    wb_file = openpyxl.load_workbook(io.BytesIO(contents))
    ws = wb_file.active
    results = {'success': 0, 'errors': [], 'total': 0}

    # First pass: group slab rows by name
    slab_groups = {}  # name -> list of (minQty, amount)
    per_unit_rows = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            name = str(row[0]).strip() if row[0] else None
            rule_type = str(row[1]).strip().lower() if row[1] else 'per_unit'
            rate_mode = str(row[2]).strip().lower() if len(row) > 2 and row[2] else 'flat'
            category = str(row[3]).strip() if len(row) > 3 and row[3] else ''
            brand = str(row[4]).strip() if len(row) > 4 and row[4] else ''
            sku = str(row[5]).strip() if len(row) > 5 and row[5] else ''
            rate_val = str(row[6]).strip() if len(row) > 6 and row[6] else ''
            price_cond = str(row[7]).strip() if len(row) > 7 and row[7] else 'none'
            price_pct = float(row[8]) if len(row) > 8 and row[8] else None
            valid_from = str(row[9]).strip() if len(row) > 9 and row[9] else '2026-01-01'
            valid_to = str(row[10]).strip() if len(row) > 10 and row[10] else '2027-12-31'
            active = str(row[11]).strip().lower() if len(row) > 11 and row[11] else 'yes'

            if not name:
                results['errors'].append({'row': row_idx, 'error': 'Name required'})
                continue

            if rule_type == 'slab':
                # Parse slab: rate_val can be "minQty:amount" or just a number
                if ':' in rate_val:
                    parts = rate_val.split(':')
                    min_qty = int(float(parts[0]))
                    amount = float(parts[1])
                else:
                    min_qty = int(float(rate_val))
                    amount = 0
                if name not in slab_groups:
                    slab_groups[name] = {'category': category, 'brand': brand, 'sku': sku, 'rateType': rate_mode,
                                         'priceCond': price_cond, 'pricePct': price_pct, 'validFrom': valid_from,
                                         'validTo': valid_to, 'active': active, 'slabs': []}
                slab_groups[name]['slabs'].append({'minQty': min_qty, 'amount': amount})
            else:
                per_unit_rows.append({
                    'row': row_idx, 'name': name, 'rateType': rate_mode,
                    'category': category, 'brand': brand, 'sku': sku,
                    'rate': float(rate_val) if rate_val else 0,
                    'priceCond': price_cond, 'pricePct': price_pct,
                    'validFrom': valid_from, 'validTo': valid_to, 'active': active,
                })
        except Exception as e:
            results['errors'].append({'row': row_idx, 'error': str(e)})

    # Insert per-unit rules
    for r in per_unit_rows:
        try:
            await db.incentive_rules.insert_one({
                'id': str(uuid.uuid4()), 'name': r['name'], 'incentiveType': 'per_unit',
                'rateType': r['rateType'], 'category': r['category'], 'brand': r['brand'], 'sku': r['sku'],
                'rate': r['rate'], 'slabs': [],
                'priceCondition': r['priceCond'], 'priceThresholdPercent': r['pricePct'],
                'validFrom': r['validFrom'], 'validTo': r['validTo'],
                'active': r['active'] in ('yes', 'true', '1'),
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            results['success'] += 1
        except Exception as e:
            results['errors'].append({'row': r['row'], 'error': str(e)})

    # Insert slab rules (grouped)
    for name, grp in slab_groups.items():
        try:
            await db.incentive_rules.insert_one({
                'id': str(uuid.uuid4()), 'name': name, 'incentiveType': 'slab',
                'rateType': grp['rateType'], 'category': grp['category'], 'brand': grp['brand'], 'sku': grp['sku'],
                'rate': None, 'slabs': sorted(grp['slabs'], key=lambda s: s['minQty']),
                'priceCondition': grp['priceCond'], 'priceThresholdPercent': grp['pricePct'],
                'validFrom': grp['validFrom'], 'validTo': grp['validTo'],
                'active': grp['active'] in ('yes', 'true', '1'),
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            results['success'] += 1
        except Exception as e:
            results['errors'].append({'name': name, 'error': str(e)})

    return results


@router.get('/export-incentive-rules')
async def export_incentive_rules(current_user: User = Depends(get_current_user)):
    """Export all current incentive rules to Excel."""
    require_admin(current_user)
    rules = await db.incentive_rules.find({}, {'_id': 0}).sort('category', 1).to_list(500)

    wb = Workbook()
    ws = wb.active
    ws.title = 'Incentive Rules'
    hf = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    hfont = Font(color='FFFFFF', bold=True)
    headers = ['Name', 'Type', 'Rate Mode', 'Category', 'Brand', 'SKU', 'Rate/Slab (minQty:amount)', 'Price Condition', 'Price %', 'Valid From', 'Valid To', 'Active']
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.fill, c.font = hf, hfont

    for r in rules:
        if r['incentiveType'] == 'slab':
            for slab in r.get('slabs', []):
                ws.append([r['name'], 'slab', r.get('rateType', 'flat'), r.get('category', ''), r.get('brand', ''), r.get('sku', ''),
                           f"{slab['minQty']}:{slab['amount']}", r.get('priceCondition', 'none'), r.get('priceThresholdPercent', ''),
                           r.get('validFrom', ''), r.get('validTo', ''), 'yes' if r.get('active') else 'no'])
        else:
            ws.append([r['name'], 'per_unit', r.get('rateType', 'flat'), r.get('category', ''), r.get('brand', ''), r.get('sku', ''),
                       r.get('rate', 0), r.get('priceCondition', 'none'), r.get('priceThresholdPercent', ''),
                       r.get('validFrom', ''), r.get('validTo', ''), 'yes' if r.get('active') else 'no'])

    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename=incentive_rules_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx'})
