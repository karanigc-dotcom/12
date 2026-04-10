"""Authentication routes."""
from fastapi import APIRouter, Depends, Response

from core.security import User, verify_password, create_token, get_current_user, COOKIE_NAME, COOKIE_MAX_AGE
from core.database import db
from models.user import LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post('/login', response_model=LoginResponse)
async def login(request: LoginRequest, response: Response):
    """Authenticate user and return JWT token + set httpOnly cookie."""
    user = await db.users.find_one({'email': request.email}, {'_id': 0})
    if not user or not verify_password(request.password, user['password']):
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail='Invalid credentials')

    token = create_token(user['id'], user['role'])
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
