"""Mobile audit models."""
from pydantic import BaseModel, Field, ConfigDict
from typing import List
from datetime import datetime, timezone
import uuid


class MobileInventoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeId: str
    modelName: str
    serialNumber: str
    uploadDate: str  # YYYY-MM-DD
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MobileAuditTask(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeId: str
    date: str  # YYYY-MM-DD
    assignedMobiles: List[dict]  # [{id, modelName, serialNumber}]
    submittedImages: List[dict] = []  # [{mobileId, imageUrl, submittedAt}]
    status: str = 'pending'  # pending, partial, completed
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
