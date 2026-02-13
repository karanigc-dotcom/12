"""Authentication routes."""
from fastapi import APIRouter, Depends

from models.user import User, LoginRequest, LoginResponse
from core.database import db
from core.security import verify_password, create_token, get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post('/login', response_model=LoginResponse)
async def login(request: LoginRequest):
    """Authenticate user and return JWT token."""
    user = await db.users.find_one({'email': request.email}, {'_id': 0})
    if not user or not verify_password(request.password, user['password']):
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail='Invalid credentials')
    
    token = create_token(user['id'], user['role'])
    user_obj = User(**{k: v for k, v in user.items() if k != 'password'})
    return LoginResponse(token=token, user=user_obj)


@router.get('/me', response_model=User)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current authenticated user."""
    return current_user
