"""Instagram DM Automation routes — controls the live Playwright bot.

All endpoints under `/api/bot/automation/*` require admin role (the Bot ·
Instagram page is `adminOnly` for the same reason — only the platform owner
should be starting the headless browser worker).
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core.database import db
from core.security import User, get_current_user, require_admin
from services import instagram_bot as bot

router = APIRouter(prefix='/bot/automation', tags=['bot-automation'])


# ─── Schemas ──────────────────────────────────────────────────────────────

class CookieImport(BaseModel):
    """Frontend posts the raw Cookie Editor JSON array here. We store it
    server-side in MongoDB and never echo it back."""
    cookies: list


class SettingsInput(BaseModel):
    startHour: int = 10
    startMinute: int = 0
    endHour: int = 21
    endMinute: int = 0
    maxRepliesPerHour: int = 15
    pollMin: int = 90
    pollMax: int = 180


# ─── Cookie + session management ─────────────────────────────────────────

@router.post('/cookies')
async def import_cookies(payload: CookieImport, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    if not payload.cookies or not isinstance(payload.cookies, list):
        raise HTTPException(400, 'Expected a JSON array of cookie objects')
    if not any(c.get('name') == 'sessionid' and c.get('value') for c in payload.cookies):
        raise HTTPException(400, 'Cookie set must include a non-empty sessionid')
    meta = await bot.save_cookies(payload.cookies)
    return {'saved': True, **meta}


@router.get('/session')
async def session_status(current_user: User = Depends(get_current_user)):
    """Returns whether a session exists and which IG user it belongs to.
    Never returns the cookies themselves."""
    require_admin(current_user)
    doc = await db.ig_config.find_one(
        {'_id': 'session'},
        {'_id': 0, 'hasSessionId': 1, 'igUserId': 1, 'updatedAt': 1, 'cookies': 1},
    )
    if not doc:
        return {'exists': False}
    return {
        'exists': True,
        'igUserId': doc.get('igUserId'),
        'hasSessionId': doc.get('hasSessionId', False),
        'updatedAt': doc.get('updatedAt'),
        'cookieCount': len(doc.get('cookies') or []),
    }


@router.delete('/session')
async def delete_session(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.ig_config.delete_one({'_id': 'session'})
    return {'exists': False}


# ─── Bot lifecycle ────────────────────────────────────────────────────────

@router.post('/start')
async def start(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    session = await db.ig_config.find_one({'_id': 'session'}, {'_id': 0, 'hasSessionId': 1})
    if not session or not session.get('hasSessionId'):
        raise HTTPException(400, 'Import Instagram cookies first')
    result = await bot.start_bot()
    if 'error' in result:
        raise HTTPException(409, result['error'])
    return result


@router.post('/stop')
async def stop(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await bot.stop_bot()


@router.get('/status')
async def status(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await bot.get_status()


@router.post('/install-browser')
async def install_browser(current_user: User = Depends(get_current_user)):
    """Manually trigger `playwright install chromium`. Useful when the
    automatic install on bot start failed and the admin wants to retry
    without restarting the worker. Returns the install output so the admin
    can see what went wrong (missing system libs, network, disk quota)."""
    require_admin(current_user)
    from services.instagram_bot import MessageSender
    ok, output = await MessageSender._ensure_chromium_installed()
    return {'ok': ok, 'output': output[-3000:]}


@router.get('/install-log')
async def install_log(current_user: User = Depends(get_current_user)):
    """Last 10 chromium-install attempts (return codes + tail of output)."""
    require_admin(current_user)
    docs = await db.ig_install_log.find({}, {'_id': 0}).sort('createdAt', -1).limit(10).to_list(10)
    return docs


# ─── Activity feed + thread reply log + screenshot review ───────────────

@router.get('/activity')
async def activity_feed(limit: int = 50, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    docs = await db.ig_activity.find({}, {'_id': 0}).sort('ts', -1).limit(min(limit, 200)).to_list(200)
    return docs


@router.get('/thread-replies')
async def thread_replies(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    docs = await db.ig_thread_replies.find({}, {'_id': 0}).sort('lastTs', -1).limit(50).to_list(50)
    return docs


@router.get('/screenshots')
async def list_screenshots(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    docs = await db.ig_screenshots.find({}, {'_id': 0}).sort('createdAt', -1).limit(30).to_list(30)
    return docs


@router.get('/screenshots/{shot_id}')
async def serve_screenshot(shot_id: str, current_user: User = Depends(get_current_user)):
    """Serve the actual PNG so the admin can debug send failures."""
    require_admin(current_user)
    doc = await db.ig_screenshots.find_one({'id': shot_id}, {'_id': 0, 'path': 1})
    if not doc or not os.path.exists(doc.get('path', '')):
        raise HTTPException(404, 'Screenshot not found')
    return FileResponse(doc['path'], media_type='image/png')


# ─── Settings ─────────────────────────────────────────────────────────────

@router.get('/settings')
async def get_bot_settings(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    return await bot.get_settings()


@router.put('/settings')
async def update_bot_settings(payload: SettingsInput, current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    await db.ig_config.update_one(
        {'_id': 'bot_settings'},
        {'$set': payload.model_dump()},
        upsert=True,
    )
    return await bot.get_settings()
