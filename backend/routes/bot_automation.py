"""Bot automation routes — Phase 3 will fill in the Playwright DM bot.
This file exists in Phase 1 so the router is wired and `/api/bot/automation/*`
returns 503 until the bot is implemented, instead of 404 (which would make
the frontend hard to wire up incrementally)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from core.security import User, get_current_user, require_admin

router = APIRouter(prefix='/bot/automation', tags=['bot-automation'])


@router.get('/status')
async def get_status(current_user: User = Depends(get_current_user)):
    """Placeholder until Phase 3 ships the Playwright bot."""
    require_admin(current_user)
    return {
        'running': False,
        'phase': 'not_yet_implemented',
        'message': 'DM Automation bot ships in Phase 3 of the InstaReply migration',
    }


@router.post('/start')
async def start(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    raise HTTPException(503, 'DM Automation bot not yet implemented (Phase 3 pending)')


@router.post('/stop')
async def stop(current_user: User = Depends(get_current_user)):
    require_admin(current_user)
    raise HTTPException(503, 'DM Automation bot not yet implemented (Phase 3 pending)')
