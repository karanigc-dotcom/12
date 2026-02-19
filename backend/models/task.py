"""Task models."""
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime, timezone
import uuid


class TaskTemplate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    requiresImages: bool
    maxImages: int = 3
    requiresText: bool = False
    textPrompt: Optional[str] = None
    hasDeadline: bool = False
    deadlineTime: Optional[str] = None
    hasStartTime: bool = False
    startTime: Optional[str] = None
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TaskTemplateCreate(BaseModel):
    title: str
    description: str
    requiresImages: bool
    maxImages: int = 3
    requiresText: bool = False
    textPrompt: Optional[str] = None
    hasDeadline: bool = False
    deadlineTime: Optional[str] = None
    hasStartTime: bool = False
    startTime: Optional[str] = None
