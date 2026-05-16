"""Security utilities - password hashing, JWT, authentication."""
from datetime import datetime, timezone, timedelta
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import jwt
import bcrypt
import uuid

from .config import JWT_SECRET, JWT_ALGORITHM
from .database import db

security = HTTPBearer(auto_error=False)

COOKIE_NAME = "vp_token"
COOKIE_MAX_AGE = 30 * 24 * 60 * 60  # 30 days in seconds


class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    role: str
    mobile: Optional[str] = None  # Indian mobile (10 digits, may include +91)
    storeId: Optional[str] = None
    storeName: Optional[str] = None
    assignedStores: Optional[List[str]] = []
    assignedRetailHeads: Optional[List[str]] = []
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_token(user_id: str, role: str, email: str = '',
                 store_id: str = None,
                 assigned_stores: list = None, assigned_heads: list = None) -> str:
    """Create JWT with embedded claims to avoid DB lookups on every request."""
    payload = {
        'user_id': user_id,
        'role': role,
        'email': email,
        'store_id': store_id,
        'assigned_stores': assigned_stores or [],
        'assigned_heads': assigned_heads or [],
        'exp': datetime.now(timezone.utc) + timedelta(days=30)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _decode_token(token: str) -> dict:
    """Decode and validate a JWT token, raising HTTPException on failure."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail='Token expired')
    except Exception:
        raise HTTPException(status_code=401, detail='Invalid token')


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Get current user from JWT claims (fast path) or DB fallback.

    JWT contains embedded role/storeId/assignedStores — no DB hit needed
    for 99% of requests. Only falls back to DB if claims are missing.
    """
    token = None

    # 1. Try httpOnly cookie first
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        token = cookie_token

    # 2. Fallback to Authorization header
    if not token and credentials:
        token = credentials.credentials

    if not token:
        raise HTTPException(status_code=401, detail='Not authenticated')

    payload = _decode_token(token)

    # Fast path: build User from JWT claims if all fields present
    if 'role' in payload and 'user_id' in payload:
        try:
            return User(
                id=payload['user_id'],
                email=payload.get('email', ''),
                role=payload['role'],
                storeId=payload.get('store_id'),
                assignedStores=payload.get('assigned_stores', []),
                assignedRetailHeads=payload.get('assigned_heads', []),
            )
        except Exception:
            pass  # Fall through to DB lookup

    # Slow path: DB lookup for legacy tokens or missing claims
    user = await db.users.find_one({'id': payload['user_id']}, {'_id': 0, 'password': 0})
    if not user:
        raise HTTPException(status_code=401, detail='User not found')
    return User(**user)


# ─── Centralized role guards ───

ADMIN_ROLES = {'admin'}
HEAD_ROLES = {'head', 'head_mobile', 'head_marketing', 'head_accounts'}
MANAGER_ROLES = {'manager', 'manager_mobile', 'manager_accounts'}
BOT_ROLES = {'admin', 'vp_insta'}  # InstaReply DM-Automation module access


def require_admin(user: User) -> None:
    """Verify user is admin. Raises 403 if not."""
    if user.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail='Admin access required')


def require_head(user: User) -> None:
    """Verify user is any head type. Raises 403 if not."""
    if user.role not in HEAD_ROLES:
        raise HTTPException(status_code=403, detail='Head access required')


def require_manager(user: User) -> None:
    """Verify user is any manager type. Raises 403 if not."""
    if user.role not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail='Manager access required')


def require_head_or_incharge(user: User) -> None:
    """Verify user is head or promoter incharge. Raises 403 if not."""
    if user.role not in HEAD_ROLES and user.role != 'promoter_incharge':
        raise HTTPException(status_code=403, detail='Access required')


def require_promoter_incharge(user: User) -> None:
    """Verify user is promoter incharge. Raises 403 if not."""
    if user.role != 'promoter_incharge':
        raise HTTPException(status_code=403, detail='Promoter Incharge access required')


def require_po_manager(user: User) -> None:
    """Verify user is po_manager or admin. Raises 403 if not."""
    if user.role not in {'po_manager', 'admin'}:
        raise HTTPException(status_code=403, detail='PO Manager access required')



def require_bot_access(user: User) -> None:
    """Verify user can access the Instagram DM Automation module.
    Allowed roles: admin, vp_insta. Raises 403 otherwise."""
    if user.role not in BOT_ROLES:
        raise HTTPException(status_code=403, detail='Bot access required (admin or vp_insta only)')
