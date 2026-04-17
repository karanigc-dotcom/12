"""Authentication routes."""
from fastapi import APIRouter, Depends, Response, Request, HTTPException
from collections import defaultdict
from datetime import datetime, timezone

from core.security import User, verify_password, create_token, get_current_user, COOKIE_NAME, COOKIE_MAX_AGE
from core.database import db
from models.user import LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])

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
