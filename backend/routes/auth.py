"""Authentication routes."""
from fastapi import APIRouter, Depends, Response, Request, HTTPException
from collections import defaultdict
from datetime import datetime, timezone

from core.security import User, verify_password, create_token, get_current_user, COOKIE_NAME, COOKIE_MAX_AGE
from core.database import db
from core.config import GEOFENCE_RADIUS_METERS
from services.geo import calculate_distance_meters
from models.user import LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Manager-style roles that are subject to login-time geo-fencing
MANAGER_ROLES_FOR_GEO = {'manager', 'manager_mobile', 'manager_accounts'}

# ─── In-memory rate limiter ───
_login_attempts: dict[str, list[float]] = defaultdict(list)
MAX_ATTEMPTS = 10
WINDOW_SECONDS = 300  # 5-minute window


def _check_rate_limit(key: str) -> None:
    """Block if more than MAX_ATTEMPTS in the last WINDOW_SECONDS."""
    now = datetime.now(timezone.utc).timestamp()
    cutoff = now - WINDOW_SECONDS
    _login_attempts[key] = [t for t in _login_attempts[key] if t > cutoff]
    if len(_login_attempts[key]) >= MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail='Too many login attempts. Try again in a few minutes.')
    _login_attempts[key].append(now)


@router.post('/login', response_model=LoginResponse)
async def login(request: LoginRequest, response: Response, req: Request):
    """Authenticate user and return JWT token + set httpOnly cookie."""
    client_ip = req.client.host if req.client else 'unknown'
    rate_key = f"{client_ip}:{request.email}"
    _check_rate_limit(rate_key)

    user = await db.users.find_one({'email': request.email}, {'_id': 0})
    if not user or not verify_password(request.password, user['password']):
        raise HTTPException(status_code=401, detail='Invalid credentials')

    # ─── Manager geo-fence at login ───
    # Managers may only log in when they are within GEOFENCE_RADIUS_METERS of
    # their assigned store (if the store has coordinates). Other roles are
    # exempt — they can log in from anywhere.
    if user.get('role') in MANAGER_ROLES_FOR_GEO and user.get('storeId'):
        store = await db.stores.find_one({'storeId': user['storeId']}, {'_id': 0, 'latitude': 1, 'longitude': 1})
        if store and store.get('latitude') is not None and store.get('longitude') is not None:
            if request.latitude is None or request.longitude is None:
                raise HTTPException(
                    status_code=400,
                    detail='Location access is required to log in as a store manager. Please enable location and retry.'
                )
            distance = calculate_distance_meters(
                request.latitude, request.longitude,
                store['latitude'], store['longitude'],
            )
            if distance > GEOFENCE_RADIUS_METERS:
                raise HTTPException(
                    status_code=403,
                    detail=f'You must be within {GEOFENCE_RADIUS_METERS}m of your store to log in. You are ~{round(distance)}m away.'
                )

    # Clear attempts on success
    _login_attempts.pop(rate_key, None)

    token = create_token(
        user['id'], user['role'],
        email=user.get('email', ''),
        store_id=user.get('storeId'),
        assigned_stores=user.get('assignedStores', []),
        assigned_heads=user.get('assignedRetailHeads', []),
    )
    user_obj = User(**{k: v for k, v in user.items() if k != 'password'})

    # Set httpOnly cookie for secure token storage
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=COOKIE_MAX_AGE,
        path="/api",
    )

    return LoginResponse(token=token, user=user_obj)


@router.post('/logout')
async def logout(response: Response):
    """Clear auth cookie."""
    response.delete_cookie(key=COOKIE_NAME, path="/api")
    return {"message": "Logged out"}


@router.get('/me', response_model=User)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current authenticated user."""
    return current_user
