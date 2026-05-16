"""User models."""
from pydantic import BaseModel
from typing import List, Optional, Any


class UserCreate(BaseModel):
    email: str
    password: str
    role: str
    mobile: Optional[str] = None
    storeId: Optional[str] = None
    storeName: Optional[str] = None
    assignedStores: Optional[List[str]] = []
    assignedRetailHeads: Optional[List[str]] = []


class LoginRequest(BaseModel):
    email: str
    password: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class LoginResponse(BaseModel):
    token: str
    user: Any  # Will be User type at runtime
