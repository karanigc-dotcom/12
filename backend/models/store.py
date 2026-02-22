"""Store models."""
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime, timezone
import uuid


class Store(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeId: str
    name: str
    retailHeadId: str
    retailHeadName: str
    retailHeadMobileId: Optional[str] = None
    retailHeadMobileName: Optional[str] = None
    marketingHeadId: Optional[str] = None
    marketingHeadName: Optional[str] = None
    accountsHeadId: Optional[str] = None
    accountsHeadName: Optional[str] = None
    storeManagerMobileId: Optional[str] = None
    storeManagerMobileName: Optional[str] = None
    storeAccountsId: Optional[str] = None
    storeAccountsName: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StoreCreate(BaseModel):
    storeId: str
    name: str
    retailHeadId: str
    retailHeadMobileId: Optional[str] = None
    marketingHeadId: Optional[str] = None
    accountsHeadId: Optional[str] = None
    storeManagerMobileId: Optional[str] = None
    storeAccountsId: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
