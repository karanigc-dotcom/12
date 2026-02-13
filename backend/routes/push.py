"""Push notification routes."""
from fastapi import APIRouter, Depends
from datetime import datetime, timezone

from models.user import User
from core.database import db
from core.security import get_current_user
from core.config import VAPID_PUBLIC_KEY

router = APIRouter(prefix="/push", tags=["Push Notifications"])


@router.get('/vapid-public-key')
async def get_vapid_public_key():
    """Get VAPID public key for push subscriptions."""
    return {'publicKey': VAPID_PUBLIC_KEY}


@router.post('/subscribe')
async def subscribe_push(subscription_data: dict, current_user: User = Depends(get_current_user)):
    """Subscribe to push notifications."""
    await db.push_subscriptions.update_one(
        {'userId': current_user.id},
        {
            '$set': {
                'userId': current_user.id,
                'subscription': subscription_data.get('subscription'),
                'createdAt': datetime.now(timezone.utc).isoformat()
            }
        },
        upsert=True
    )
    return {'success': True}


@router.post('/unsubscribe')
async def unsubscribe_push(current_user: User = Depends(get_current_user)):
    """Unsubscribe from push notifications."""
    await db.push_subscriptions.delete_one({'userId': current_user.id})
    return {'success': True}
