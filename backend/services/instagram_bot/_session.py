"""Cookie + session persistence — moved out of the monolithic file.

`save_cookies` / `load_session` are public-API (called from route
handlers). `materialise_session_file` is internal — used by the sender
to give Playwright a storage_state path.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from typing import Optional

from core.database import db


async def save_cookies(cookies: list) -> dict:
    """Persist IG cookies to MongoDB. Returns metadata (NOT the cookies)."""
    cookie_map = {c.get('name'): c for c in cookies if c.get('name')}
    has_session = bool(cookie_map.get('sessionid', {}).get('value'))
    user_id = cookie_map.get('ds_user_id', {}).get('value', '')
    await db.ig_config.update_one(
        {'_id': 'session'},
        {'$set': {
            '_id': 'session',
            'cookies': cookies,
            'igUserId': user_id,
            'hasSessionId': has_session,
            'updatedAt': datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    return {'hasSessionId': has_session, 'igUserId': user_id, 'cookieCount': len(cookies)}


async def load_session() -> Optional[dict]:
    doc = await db.ig_config.find_one({'_id': 'session'}, {'_id': 0})
    if not doc or not doc.get('cookies'):
        return None
    return doc


def materialise_session_file(session_doc: dict) -> str:
    """Write Playwright-compatible storage_state JSON to a tmp file, return
    the path. Playwright doesn't accept dicts directly here."""
    storage = {
        'cookies': [
            {
                'name': c['name'], 'value': c['value'],
                'domain': c.get('domain', '.instagram.com'),
                'path': c.get('path', '/'),
                'expires': int(c.get('expirationDate', -1)) if c.get('expirationDate') else -1,
                'httpOnly': bool(c.get('httpOnly', False)),
                'secure': bool(c.get('secure', True)),
                'sameSite': (c.get('sameSite') or 'Lax').capitalize().replace('No_restriction', 'None'),
            }
            for c in (session_doc.get('cookies') or [])
        ],
        'origins': [],
    }
    fd, path = tempfile.mkstemp(suffix='.json', prefix='ig_session_')
    with os.fdopen(fd, 'w') as f:
        json.dump(storage, f)
    return path
