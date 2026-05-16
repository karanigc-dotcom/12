"""Admin bulk operations - upload users, stores, coordinates."""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from datetime import datetime, timezone
from typing import Optional
import io
import uuid
import openpyxl

from core.security import User, hash_password, get_current_user, require_admin
from core.database import db
from core.config import MAX_PAGE_SIZE
from routes.excel_helpers import (
    create_styled_workbook, set_column_widths, auto_column_widths,
    workbook_to_response, HEADER_FILL, HEADER_FONT, NOTE_FILL, GREEN_FILL,
)

router = APIRouter(prefix="/admin", tags=["Admin Bulk Operations"])


def _parse_header_columns(ws) -> dict[str, int]:
    """Parse header row and return column mapping.
    Maps common header variations to standard field names."""
    headers = [str(c.value or '').strip().lower() for c in ws[1]]
    col_map: dict[str, int] = {}
    header_patterns = {
        'email': lambda h: 'login' in h or 'email' in h,
        'password': lambda h: 'password' in h or 'pwd' in h,
        'role': lambda h: 'role' in h,
        'storeId': lambda h: 'store' in h and ('id' in h or 'code' in h),
        'mobile': lambda h: 'mobile' in h or 'phone' in h or 'whatsapp' in h or 'contact' in h,
    }
    for i, h in enumerate(headers):
        for field, matcher in header_patterns.items():
            if field not in col_map and matcher(h):
                col_map[field] = i
    return col_map


def _get_cell(row: tuple, col_map: dict[str, int], key: str, default: str = '') -> str:
    """Safely extract a cell value from a row using the column mapping."""
    idx = col_map.get(key)
    if idx is not None and idx < len(row) and row[idx] is not None:
        val = str(row[idx]).strip()
        if val in ('None', 'nan', '#REF!', '#N/A'):
            return default
        return val
    return default


def _validate_user_row(email: str, password: str, role: str, store_id: str, valid_roles: set, manager_roles: set, existing_emails: set, row_idx: int) -> dict | str | None:
    """Validate a single user row. Returns error string or None."""
    if not email or not password:
        return {'row': row_idx, 'email': email or 'N/A', 'error': 'Login ID and Password required'}
    if role not in valid_roles:
        return {'row': row_idx, 'email': email, 'error': f'Invalid role: {role}. Valid: {", ".join(sorted(valid_roles))}'}
    if role in manager_roles and not store_id:
        return {'row': row_idx, 'email': email, 'error': f'{role} requires StoreId'}
    if email in existing_emails:
        return 'skip'
    return None


def _normalize_mobile(raw: str) -> Optional[str]:
    """Strip spaces, dashes, +91 prefix from a mobile number. Returns a clean
    10-digit Indian mobile, or None if obviously invalid."""
    if not raw:
        return None
    digits = ''.join(c for c in str(raw) if c.isdigit())
    if len(digits) == 12 and digits.startswith('91'):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith('0'):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in '6789':
        return None
    return digits


def _build_user_doc(email: str, password: str, role: str, store_id: str, store_names: dict, manager_roles: set, mobile: str = '') -> dict:
    """Build a user document for insertion."""
    return {
        'id': str(uuid.uuid4()),
        'email': email,
        'password': hash_password(password),
        'role': role,
        'mobile': _normalize_mobile(mobile) or None,
        'storeId': store_id if role in manager_roles else None,
        'storeName': store_names.get(store_id, '') if store_id else None,
        'assignedStores': [],
        'assignedRetailHeads': [],
        'createdAt': datetime.now(timezone.utc).isoformat(),
    }


@router.post('/bulk-upload-users')
async def bulk_upload_users(
    file: UploadFile = File(...),
    mode: str = 'create',
    current_user: User = Depends(get_current_user),
):
    """Bulk upload users — supports all 11 roles. Header-aware.

    Modes:
      - `create` (default): insert new users; skip rows whose email already exists
      - `update`: for each row whose email matches an existing user, set any
        provided columns (mobile, role, storeId). Rows whose email is NOT
        found are reported as errors. Use this to backfill mobile numbers
        without touching anything else.
    """
    require_admin(current_user)

    VALID_ROLES = {'admin', 'power_user', 'crm', 'head', 'head_mobile', 'head_marketing', 'head_accounts',
                   'manager', 'manager_mobile', 'manager_accounts', 'promoter_incharge', 'promoter', 'vp_insta'}
    MANAGER_ROLES = {'manager', 'manager_mobile', 'manager_accounts'}

    if mode not in ('create', 'update'):
        raise HTTPException(status_code=400, detail="mode must be 'create' or 'update'")

    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')

    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
        results: dict = {'created': 0, 'updated': 0, 'skipped': 0, 'errors': [], 'total': 0, 'mode': mode}

        col_map = _parse_header_columns(ws)

        # Map email -> existing user doc (for update mode + dupe-skip in create mode)
        existing_users_list = await db.users.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
        existing_users = {u['email'].lower(): u for u in existing_users_list if u.get('email')}
        store_names = {s['storeId']: s.get('name', '') for s in await db.stores.find({}, {'_id': 0, 'storeId': 1, 'name': 1}).to_list(5000)}

        from pymongo import InsertOne, UpdateOne
        ops = []

        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            results['total'] += 1
            if mode == 'create':
                op = await _process_user_row(row, row_idx, col_map, VALID_ROLES, MANAGER_ROLES, set(existing_users.keys()), store_names, results)
                if op:
                    ops.append(InsertOne(op))
            else:  # update
                op = await _process_user_update_row(row, row_idx, col_map, VALID_ROLES, existing_users, results)
                if op:
                    ops.append(op)

        if ops:
            await db.users.bulk_write(ops, ordered=False)

        return results

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process file: {str(e)}')


async def _process_user_row(
    row: tuple, row_idx: int, col_map: dict,
    valid_roles: set, manager_roles: set,
    existing_emails: set, store_names: dict, results: dict
) -> dict | None:
    """Process a single row from bulk upload. Returns user doc or None."""
    try:
        email = _get_cell(row, col_map, 'email')
        password = _get_cell(row, col_map, 'password')
        role = _get_cell(row, col_map, 'role', 'manager').lower()
        store_id = _get_cell(row, col_map, 'storeId')

        validation = _validate_user_row(email, password, role, store_id, valid_roles, manager_roles, existing_emails, row_idx)
        if validation == 'skip':
            results['skipped'] += 1
            return None
        if validation is not None:
            results['errors'].append(validation)
            return None

        user_doc = _build_user_doc(email, password, role, store_id, store_names, manager_roles)
        existing_emails.add(email)
        results['created'] += 1

        # Link specialized managers to their store
        if store_id and role == 'manager_mobile':
            await db.stores.update_one({'storeId': store_id}, {'$set': {'storeManagerMobileId': user_doc['id'], 'storeManagerMobileName': email}})
        elif store_id and role == 'manager_accounts':
            await db.stores.update_one({'storeId': store_id}, {'$set': {'storeAccountsId': user_doc['id'], 'storeAccountsName': email}})

        return user_doc

    except Exception as e:
        results['errors'].append({'row': row_idx, 'email': _get_cell(row, col_map, 'email', 'N/A'), 'error': str(e)})
        return None


async def _process_user_update_row(
    row: tuple, row_idx: int, col_map: dict,
    valid_roles: set, existing_users: dict, results: dict,
):
    """Update mode — match by email, set only the columns present in the
    sheet. Skips users whose email isn't in the system. Never inserts.

    Use case: filling in mobile numbers across 50+ existing managers
    without re-uploading everyone's role + storeId."""
    from pymongo import UpdateOne
    try:
        email = (_get_cell(row, col_map, 'email') or '').strip().lower()
        if not email:
            results['errors'].append({'row': row_idx, 'email': 'N/A', 'error': 'Email is required'})
            return None
        target = existing_users.get(email)
        if not target:
            results['errors'].append({'row': row_idx, 'email': email, 'error': 'User not found — update mode skips creation'})
            return None

        update_fields: dict = {}

        mobile_raw = _get_cell(row, col_map, 'mobile')
        if mobile_raw:
            normalized = _normalize_mobile(mobile_raw)
            if not normalized:
                results['errors'].append({'row': row_idx, 'email': email, 'error': f'Invalid mobile number: {mobile_raw}'})
                return None
            update_fields['mobile'] = normalized

        role = _get_cell(row, col_map, 'role')
        if role:
            role = role.lower()
            if role not in valid_roles:
                results['errors'].append({'row': row_idx, 'email': email, 'error': f'Invalid role: {role}'})
                return None
            update_fields['role'] = role

        store_id = _get_cell(row, col_map, 'storeId')
        if store_id:
            update_fields['storeId'] = store_id

        password = _get_cell(row, col_map, 'password')
        if password:
            update_fields['password'] = hash_password(password)

        if not update_fields:
            results['skipped'] += 1
            return None  # No updatable columns in this row — silent skip

        results['updated'] += 1
        return UpdateOne({'email': target['email']}, {'$set': update_fields})

    except Exception as e:
        results['errors'].append({'row': row_idx, 'email': _get_cell(row, col_map, 'email', 'N/A'), 'error': str(e)})
        return None




STORE_ROLE_MAPPING = [
    (3, 'retailHeadMobile', 'head_mobile'),
    (4, 'marketingHead', 'head_marketing'),
    (5, 'accountsHead', 'head_accounts'),
    (6, 'storeManagerMobile', 'manager_mobile'),
    (7, 'storeAccounts', 'manager_accounts'),
]


async def _resolve_store_roles(row: tuple, results: dict, row_idx: int, store_id: str) -> dict:
    """Resolve optional head/manager users by email from row columns."""
    resolved = {}
    for col_idx, field, role in STORE_ROLE_MAPPING:
        email = str(row[col_idx]).strip() if len(row) > col_idx and row[col_idx] else None
        if not email:
            continue
        u = await db.users.find_one({'email': email, 'role': role}, {'_id': 0})
        if u:
            resolved[f'{field}Id'] = u['id']
            resolved[f'{field}Name'] = u['email']
        else:
            results['errors'].append({
                'row': row_idx, 'storeId': store_id,
                'error': f'{field} with email {email} (role={role}) not found — skipping this field'
            })
    return resolved


async def _process_store_row(
    row: tuple, row_idx: int, results: dict
) -> None:
    """Process a single store row from bulk upload."""
    store_id = str(row[0]).strip() if row[0] else None
    name = str(row[1]).strip() if row[1] else None
    retail_head_email = str(row[2]).strip() if row[2] else None
    latitude = float(row[8]) if len(row) > 8 and row[8] else None
    longitude = float(row[9]) if len(row) > 9 and row[9] else None

    if not store_id or not name or not retail_head_email:
        results['errors'].append({'row': row_idx, 'storeId': store_id or 'N/A', 'error': 'StoreId, Name, and RetailHeadEmail are required'})
        return

    retail_head = await db.users.find_one({'email': retail_head_email, 'role': 'head'}, {'_id': 0})
    if not retail_head:
        results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': f'Retail head with email {retail_head_email} not found'})
        return

    existing = await db.stores.find_one({'storeId': store_id})
    if existing:
        results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': 'Store already exists'})
        return

    resolved = await _resolve_store_roles(row, results, row_idx, store_id)

    store_dict = {
        'id': str(uuid.uuid4()), 'storeId': store_id, 'name': name,
        'retailHeadId': retail_head['id'], 'retailHeadName': retail_head['email'],
        **{k: resolved.get(k) for k in ['retailHeadMobileId', 'retailHeadMobileName',
            'marketingHeadId', 'marketingHeadName', 'accountsHeadId', 'accountsHeadName',
            'storeManagerMobileId', 'storeManagerMobileName', 'storeAccountsId', 'storeAccountsName']},
        'latitude': latitude, 'longitude': longitude,
        'createdAt': datetime.now(timezone.utc).isoformat()
    }

    await db.stores.insert_one(store_dict)

    for uid in [retail_head['id'], resolved.get('retailHeadMobileId'), resolved.get('marketingHeadId'), resolved.get('accountsHeadId')]:
        if uid:
            await db.users.update_one({'id': uid}, {'$addToSet': {'assignedStores': store_id}})
    for uid in [resolved.get('storeManagerMobileId'), resolved.get('storeAccountsId')]:
        if uid:
            await db.users.update_one({'id': uid}, {'$set': {'storeId': store_id}})

    results['success'].append({'row': row_idx, 'storeId': store_id, 'name': name})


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
        results = {'success': [], 'errors': [], 'total': 0}

        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            results['total'] += 1
            try:
                await _process_store_row(row, row_idx, results)
            except Exception as e:
                results['errors'].append({'row': row_idx, 'storeId': str(row[0]) if row[0] else 'N/A', 'error': str(e)})

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


def _validate_coordinate_row(row: tuple, row_idx: int) -> tuple[str | None, float | None, float | None, dict | None]:
    """Validate a single coordinate row. Returns (store_id, lat, lng, error_or_None)."""
    store_id = str(row[0]).strip() if row[0] else None
    if not store_id:
        return None, None, None, {'row': row_idx, 'storeId': 'N/A', 'error': 'StoreId is required'}
    try:
        latitude = float(row[1]) if row[1] else None
        longitude = float(row[2]) if row[2] else None
    except (ValueError, TypeError) as e:
        return store_id, None, None, {'row': row_idx, 'storeId': store_id, 'error': f'Invalid number format: {str(e)}'}

    if latitude is None or longitude is None:
        return store_id, None, None, {'row': row_idx, 'storeId': store_id, 'error': 'Both Latitude and Longitude are required'}
    if not (-90 <= latitude <= 90):
        return store_id, latitude, longitude, {'row': row_idx, 'storeId': store_id, 'error': f'Invalid latitude: {latitude}. Must be between -90 and 90'}
    if not (-180 <= longitude <= 180):
        return store_id, latitude, longitude, {'row': row_idx, 'storeId': store_id, 'error': f'Invalid longitude: {longitude}. Must be between -180 and 180'}
    return store_id, latitude, longitude, None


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
        results = {'success': [], 'errors': [], 'total': 0}

        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            results['total'] += 1
            try:
                store_id, latitude, longitude, error = _validate_coordinate_row(row, row_idx)
                if error:
                    results['errors'].append(error)
                    continue

                result = await db.stores.update_one(
                    {'storeId': store_id},
                    {'$set': {'latitude': latitude, 'longitude': longitude}}
                )
                if result.matched_count == 0:
                    results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': f'Store with ID {store_id} not found'})
                    continue
                results['success'].append({'row': row_idx, 'storeId': store_id, 'latitude': latitude, 'longitude': longitude})
            except Exception as e:
                results['errors'].append({'row': row_idx, 'storeId': str(row[0]) if row[0] else 'N/A', 'error': str(e)})

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


@router.get('/export-stores-for-coordinates')
async def export_stores_for_coordinates(current_user: User = Depends(get_current_user)):
    """Export stores template for adding coordinates."""
    require_admin(current_user)

    stores = await db.stores.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    headers = ['StoreId', 'Latitude', 'Longitude', 'StoreName (Reference)']
    wb, ws = create_styled_workbook('Store Coordinates', headers)

    for store in stores:
        ws.append([
            store.get('storeId', ''),
            store.get('latitude', ''),
            store.get('longitude', ''),
            store.get('name', '')
        ])

    set_column_widths(ws, {'A': 15, 'B': 15, 'C': 15, 'D': 25})

    return workbook_to_response(wb, 'stores_coordinates.xlsx')


def _validate_maps_link_row(row: tuple, row_idx: int) -> tuple[str | None, str | None, dict | None]:
    """Validate a single Maps-link row. Returns (store_id, maps_link, error_or_None)."""
    store_id = str(row[0]).strip() if row[0] else None
    if not store_id:
        return None, None, {'row': row_idx, 'storeId': 'N/A', 'error': 'StoreId is required'}
    maps_link = str(row[1]).strip() if len(row) > 1 and row[1] else ''
    if not maps_link:
        return store_id, None, {'row': row_idx, 'storeId': store_id, 'error': 'MapsLink is empty — use the Clear button if you want to remove it'}
    # Accept any common Google Maps share variant — full URLs only.
    low = maps_link.lower()
    if not (low.startswith('http://') or low.startswith('https://')):
        return store_id, maps_link, {'row': row_idx, 'storeId': store_id, 'error': 'MapsLink must be a full URL starting with https://'}
    valid_hosts = ('maps.google.', 'maps.app.goo.gl', 'goo.gl/maps', 'g.co/kgs', 'google.com/maps', 'www.google.com/maps')
    if not any(h in low for h in valid_hosts):
        return store_id, maps_link, {'row': row_idx, 'storeId': store_id, 'error': 'MapsLink must be a Google Maps URL (maps.app.goo.gl / goo.gl/maps / google.com/maps)'}
    return store_id, maps_link, None


@router.post('/bulk-update-maps-links')
async def bulk_update_maps_links(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk update store Google Maps share-links from Excel file.

    These links are what the Instagram bot shares with customers (so when
    they tap, they see the store photo + directions). Coordinates are kept
    separately for employee geofencing only — they are NOT used for the
    customer-facing chat URL.

    Excel columns: [StoreId, MapsLink, StoreName (reference, optional)]
    """
    require_admin(current_user)

    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail='Only Excel files are supported')

    try:
        contents = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(contents))
        ws = wb.active
        results: dict = {'success': [], 'errors': [], 'total': 0}

        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(row):
                continue
            results['total'] += 1
            try:
                store_id, maps_link, error = _validate_maps_link_row(row, row_idx)
                if error:
                    results['errors'].append(error)
                    continue
                result = await db.stores.update_one(
                    {'storeId': store_id},
                    {'$set': {'mapsLink': maps_link}},
                )
                if result.matched_count == 0:
                    results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': f'Store with ID {store_id} not found'})
                    continue
                results['success'].append({'row': row_idx, 'storeId': store_id, 'mapsLink': maps_link})
            except Exception as e:
                results['errors'].append({'row': row_idx, 'storeId': str(row[0]) if row[0] else 'N/A', 'error': str(e)})

        return results

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process Excel file: {str(e)}')


@router.get('/export-stores-for-maps-links')
async def export_stores_for_maps_links(current_user: User = Depends(get_current_user)):
    """Export stores template pre-filled with existing maps links (or blank
    rows for stores that haven't been mapped yet). Admin fills in the
    `MapsLink` column with each store's verified Google Maps share URL.

    How to get the link: open the store on Google Maps → tap Share → Copy
    Link. Paste it directly into the cell. The bot will use this URL
    verbatim in customer DMs (showing store photo + directions when tapped).

    NOTE: kept defensive — never trips on production stores that may have
    `name: None`, missing `storeId`, or unexpected `mapsLink` types. Any
    server-side failure here would surface to the admin as a generic
    "Failed to export" toast; this implementation logs the traceback to
    backend logs to make any future regression debuggable.
    """
    require_admin(current_user)
    import logging
    logger = logging.getLogger('admin_bulk')

    try:
        stores = await db.stores.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)
        # Sort in Python rather than at the DB layer so a single doc with a
        # non-string `name` (e.g. None) can't break the entire query in
        # exotic Motor / MongoDB cluster combos.
        stores.sort(key=lambda s: (s.get('name') or '').lower())

        headers = ['StoreId', 'MapsLink (paste full Google Maps URL)', 'StoreName (Reference)']
        wb, ws = create_styled_workbook('Store Maps Links', headers)
        for s in stores:
            ws.append([
                str(s.get('storeId') or ''),
                str(s.get('mapsLink') or ''),
                str(s.get('name') or ''),
            ])
        # Highlight stores still missing a link so admin can spot them at a glance.
        if ws.max_row >= 2:
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=2, max_col=2):
                for cell in row:
                    if not cell.value:
                        cell.fill = GREEN_FILL
        set_column_widths(ws, {'A': 14, 'B': 60, 'C': 30})
        return workbook_to_response(wb, f'stores_maps_links_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx')
    except Exception as e:
        logger.exception('export-stores-for-maps-links failed')
        raise HTTPException(status_code=500, detail=f'Failed to export stores: {type(e).__name__}: {e}')


TEMPLATE_CONFIGS = {
    'users': {
        'title': 'Users Template',
        'headers': ['Login ID / Email', 'Password', 'Role', 'StoreId (for managers)', 'Mobile (10-digit, optional)', 'Notes'],
        'rows': [
            ['admin2@vp.com', 'pass123', 'admin', '', '', 'Admin — full access'],
            ['power1@vp.com', 'pass123', 'power_user', '', '', 'Power User — read-only admin view'],
            ['head1@vp.com', 'pass123', 'head', '', '9876543210', 'Retail Head — stores assigned separately'],
            ['headmobile1@vp.com', 'pass123', 'head_mobile', '', '', 'Retail Head Mobile'],
            ['headmktg1@vp.com', 'pass123', 'head_marketing', '', '', 'Marketing Head'],
            ['headacc1@vp.com', 'pass123', 'head_accounts', '', '', 'Accounts Head'],
            ['mgr1@vp.com', 'pass123', 'manager', 'STR001', '9876543210', 'Store Manager — needs StoreId; mobile used by Instagram bot for WhatsApp link'],
            ['mgrmob1@vp.com', 'pass123', 'manager_mobile', 'STR001', '9876543210', 'SM Mobile — needs StoreId'],
            ['mgracc1@vp.com', 'pass123', 'manager_accounts', 'STR001', '', 'SM Accounts — needs StoreId'],
            ['incharge1@vp.com', 'pass123', 'promoter_incharge', '', '', 'Promoter Incharge'],
        ],
        'note': 'VALID ROLES: admin, power_user, head, head_mobile, head_marketing, head_accounts, manager, manager_mobile, manager_accounts, promoter_incharge. StoreId required for manager roles only. Mobile is optional but recommended for store managers (used by the Instagram bot to share WhatsApp contact with customers). +91 / spaces / dashes are auto-stripped.',
    },
    'stores': {
        'title': 'Stores Template',
        'headers': ['StoreId', 'Name', 'RetailHeadEmail', 'RH Mobile Email', 'Marketing Head Email', 'Accounts Head Email', 'SM Mobile Email', 'SM Accounts Email', 'Latitude', 'Longitude'],
        'rows': [
            ['STR001', 'Downtown Store', 'head@retailflow.com', '', '', '', '', '', 26.8467, 80.9462],
            ['STR002', 'Uptown Store', 'head@retailflow.com', 'rhmobile@store.com', 'marketing@store.com', 'accounts@store.com', 'smmobile@store.com', 'smaccounts@store.com', 26.85, 80.95],
        ],
        'note': 'NOTE: Only StoreId, Name, and RetailHeadEmail are required. All other columns are optional. Use email addresses of already-created users.',
    },
    'sales': {
        'title': 'Sales Template',
        'headers': ['BillNo', 'BillDate', 'StoreId', 'PromoterId', 'SKU', 'Category', 'Brand', 'Quantity', 'SalesValue', 'MOP1', 'MOP3', 'BillStatus'],
        'rows': [
            ['INV001', '2026-03-01', 'STR001', 'promoter-id', 'BAT-100AH', 'Battery', 'Exide', 5, 25000, 5500, 5200, 'Active'],
            ['INV002', '2026-03-01', 'STR001', 'promoter-id', 'UPS-500VA', 'UPS', 'Luminous', 3, 15000, 5200, 4900, 'Active'],
        ],
    },
    'brands': {
        'title': 'Brands',
        'headers': ['Brand Name', 'Category (Retail/Mobile/Finance)'],
        'rows': [['Samsung', 'Mobile'], ['Exide', 'Retail'], ['Bajaj Finance', 'Finance']],
    },
    'promoters': {
        'title': 'Promoters',
        'headers': ['Name', 'Login ID', 'Password', 'Mobile', 'Brand', 'StoreId', 'Category (Retail/Mobile/Finance)', 'Weekly Off Day', 'Joining Date'],
        'rows': [['John Doe', 'john_samsung', 'pass123', '9876543210', 'Samsung', 'STR001', 'Mobile', 'Sunday', '2026-01-15']],
    },
    'incentive-rules': {
        'title': 'Incentive Rules',
        'headers': ['Name', 'Type (per_unit/slab)', 'Rate Mode (flat/percent)', 'Category', 'Brand', 'SKU',
                    'Rate/Amount', 'Price Condition (none/at_mop1/mop1_less_pct/at_mop3/mop3_less_pct)',
                    'Price Threshold %', 'Valid From', 'Valid To', 'Active (yes/no)'],
        'rows': [
            ['Battery Per Unit', 'per_unit', 'flat', 'Battery', '', '', 250, 'none', '', '2026-01-01', '2027-12-31', 'yes'],
            ['SKU Bonus', 'per_unit', 'percent', '', 'Samsung', 'SAM-S24-256', 2.5, 'mop1_less_pct', 5, '2026-01-01', '2027-12-31', 'yes'],
        ],
        'note': 'For slab rules: upload one row per slab with same Name. Slabs auto-group by Name. Rate/Amount = slab amount or %. Use "slab" type and put minQty in Rate/Amount column as "minQty:amount" format e.g., "100:15000"',
    },
}


@router.get('/download-template/{template_type}')
async def download_template(template_type: str, current_user: User = Depends(get_current_user)):
    """Download template for bulk upload."""
    require_admin(current_user)

    from openpyxl import Workbook
    from openpyxl.styles import Alignment

    config = TEMPLATE_CONFIGS.get(template_type)
    if not config:
        raise HTTPException(status_code=400, detail='Invalid template type')

    wb = Workbook()
    ws = wb.active
    ws.title = config['title']
    ws.append(config['headers'])
    for row in config.get('rows', []):
        ws.append(row)

    if 'note' in config:
        nr = ws.max_row + 2
        ws.cell(row=nr, column=1, value=config['note'])
        ws.merge_cells(start_row=nr, start_column=1, end_row=nr, end_column=len(config['headers']))
        ws.cell(row=nr, column=1).fill = NOTE_FILL

    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center')

    auto_column_widths(ws)

    return workbook_to_response(wb, f'{template_type}_template.xlsx')


@router.get('/export-stores-full')
async def export_stores_full(current_user: User = Depends(get_current_user)):
    """Export all stores with current assignments (emails) for bulk update."""
    require_admin(current_user)

    stores = await db.stores.find({}, {'_id': 0}).to_list(MAX_PAGE_SIZE)

    headers = ['StoreId', 'Name', 'RetailHeadEmail', 'RH Mobile Email', 'Marketing Head Email',
               'Accounts Head Email', 'SM Mobile Email', 'SM Accounts Email', 'Latitude', 'Longitude']
    wb, ws = create_styled_workbook('Stores', headers)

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
                cell.fill = GREEN_FILL

    set_column_widths(ws, {c: 25 for c in 'ABCDEFGHIJ'})

    return workbook_to_response(wb, f'stores_current_data_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx')


STORE_UPDATE_ROLE_COLS = [
    (2, 'retailHeadId', 'retailHeadName', 'head'),
    (3, 'retailHeadMobileId', 'retailHeadMobileName', 'head_mobile'),
    (4, 'marketingHeadId', 'marketingHeadName', 'head_marketing'),
    (5, 'accountsHeadId', 'accountsHeadName', 'head_accounts'),
    (6, 'storeManagerMobileId', 'storeManagerMobileName', 'manager_mobile'),
    (7, 'storeAccountsId', 'storeAccountsName', 'manager_accounts'),
]


async def _resolve_update_roles(row: tuple, existing: dict, store_id: str, row_idx: int, results: dict) -> dict:
    """Resolve role assignments from row columns and apply side-effects."""
    update = {}
    for col_idx, id_field, name_field, role in STORE_UPDATE_ROLE_COLS:
        email = str(row[col_idx]).strip() if len(row) > col_idx and row[col_idx] else None
        if not email:
            continue
        u = await db.users.find_one({'email': email, 'role': role}, {'_id': 0})
        if not u:
            results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': f'{role} with email {email} not found'})
            continue
        old_id = existing.get(id_field)
        update[id_field] = u['id']
        update[name_field] = u['email']
        if role.startswith('head'):
            if old_id and old_id != u['id']:
                await db.users.update_one({'id': old_id}, {'$pull': {'assignedStores': store_id}})
            await db.users.update_one({'id': u['id']}, {'$addToSet': {'assignedStores': store_id}})
        if role.startswith('manager'):
            await db.users.update_one({'id': u['id']}, {'$set': {'storeId': store_id}})
    return update


def _parse_coordinates(row: tuple) -> tuple:
    """Extract lat/lon from row columns 8 and 9."""
    lat = float(row[8]) if len(row) > 8 and row[8] else None
    lon = float(row[9]) if len(row) > 9 and row[9] else None
    return lat, lon


async def _process_store_update_row(row: tuple, row_idx: int, results: dict) -> None:
    """Process a single row for bulk store update."""
    store_id = str(row[0]).strip() if row[0] else None
    if not store_id:
        results['errors'].append({'row': row_idx, 'storeId': 'N/A', 'error': 'StoreId is required'})
        return

    existing = await db.stores.find_one({'storeId': store_id}, {'_id': 0})
    if not existing:
        results['errors'].append({'row': row_idx, 'storeId': store_id, 'error': 'Store not found'})
        return

    update = {}
    name = str(row[1]).strip() if row[1] else None
    if name:
        update['name'] = name

    role_update = await _resolve_update_roles(row, existing, store_id, row_idx, results)
    update.update(role_update)

    lat, lon = _parse_coordinates(row)
    if lat is not None:
        update['latitude'] = lat
    if lon is not None:
        update['longitude'] = lon

    if update:
        await db.stores.update_one({'storeId': store_id}, {'$set': update})
        results['success'].append({'row': row_idx, 'storeId': store_id, 'fieldsUpdated': list(update.keys())})
    else:
        results['success'].append({'row': row_idx, 'storeId': store_id, 'fieldsUpdated': []})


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
                await _process_store_update_row(row, row_idx, results)
            except Exception as e:
                results['errors'].append({'row': row_idx, 'storeId': str(row[0]) if row[0] else 'N/A', 'error': str(e)})

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Failed to process file: {str(e)}')



@router.post('/bulk-upload-incentive-rules')
def _parse_incentive_row(row: tuple, row_idx: int) -> dict:
    """Parse a single incentive rule row from Excel."""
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

    return {
        'row': row_idx, 'name': name, 'ruleType': rule_type, 'rateMode': rate_mode,
        'category': category, 'brand': brand, 'sku': sku, 'rateVal': rate_val,
        'priceCond': price_cond, 'pricePct': price_pct,
        'validFrom': valid_from, 'validTo': valid_to, 'active': active,
    }


def _build_slab_entry(parsed: dict) -> tuple[int, float]:
    """Parse slab minQty:amount from rate value string."""
    rate_val = parsed['rateVal']
    if ':' in rate_val:
        parts = rate_val.split(':')
        return int(float(parts[0])), float(parts[1])
    return int(float(rate_val)), 0


async def _insert_per_unit_rules(per_unit_rows: list, results: dict) -> None:
    """Insert per-unit incentive rules into database."""
    for r in per_unit_rows:
        try:
            await db.incentive_rules.insert_one({
                'id': str(uuid.uuid4()), 'name': r['name'], 'incentiveType': 'per_unit',
                'rateType': r['rateMode'], 'category': r['category'], 'brand': r['brand'], 'sku': r['sku'],
                'rate': float(r['rateVal']) if r['rateVal'] else 0, 'slabs': [],
                'priceCondition': r['priceCond'], 'priceThresholdPercent': r['pricePct'],
                'validFrom': r['validFrom'], 'validTo': r['validTo'],
                'active': r['active'] in ('yes', 'true', '1'),
                'createdAt': datetime.now(timezone.utc).isoformat(),
            })
            results['success'] += 1
        except Exception as e:
            results['errors'].append({'row': r['row'], 'error': str(e)})


async def _insert_slab_rules(slab_groups: dict, results: dict) -> None:
    """Insert slab-grouped incentive rules into database."""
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


@router.post('/bulk-upload-incentive-rules')
async def bulk_upload_incentive_rules(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """Bulk upload incentive rules. Per-unit rules: one row each. Slab rules: one row per slab, grouped by Name."""
    require_admin(current_user)
    contents = await file.read()
    wb_file = openpyxl.load_workbook(io.BytesIO(contents))
    ws = wb_file.active
    results = {'success': 0, 'errors': [], 'total': 0}

    slab_groups = {}
    per_unit_rows = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not any(row):
            continue
        results['total'] += 1
        try:
            parsed = _parse_incentive_row(row, row_idx)
            if not parsed['name']:
                results['errors'].append({'row': row_idx, 'error': 'Name required'})
                continue

            if parsed['ruleType'] == 'slab':
                min_qty, amount = _build_slab_entry(parsed)
                if parsed['name'] not in slab_groups:
                    slab_groups[parsed['name']] = {
                        'category': parsed['category'], 'brand': parsed['brand'], 'sku': parsed['sku'],
                        'rateType': parsed['rateMode'], 'priceCond': parsed['priceCond'],
                        'pricePct': parsed['pricePct'], 'validFrom': parsed['validFrom'],
                        'validTo': parsed['validTo'], 'active': parsed['active'], 'slabs': [],
                    }
                slab_groups[parsed['name']]['slabs'].append({'minQty': min_qty, 'amount': amount})
            else:
                per_unit_rows.append(parsed)
        except Exception as e:
            results['errors'].append({'row': row_idx, 'error': str(e)})

    await _insert_per_unit_rules(per_unit_rows, results)
    await _insert_slab_rules(slab_groups, results)

    return results


@router.get('/export-incentive-rules')
async def export_incentive_rules(current_user: User = Depends(get_current_user)):
    """Export all current incentive rules to Excel."""
    require_admin(current_user)
    rules = await db.incentive_rules.find({}, {'_id': 0}).sort('category', 1).to_list(500)

    headers = ['Name', 'Type', 'Rate Mode', 'Category', 'Brand', 'SKU', 'Rate/Slab (minQty:amount)', 'Price Condition', 'Price %', 'Valid From', 'Valid To', 'Active']
    wb, ws = create_styled_workbook('Incentive Rules', headers)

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

    set_column_widths(ws, {c: 18 for c in 'ABCDEFGHIJKL'})

    return workbook_to_response(wb, f'incentive_rules_{datetime.now(timezone.utc).strftime("%Y%m%d")}.xlsx')
