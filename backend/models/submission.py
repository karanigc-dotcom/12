"""Submission models."""
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
from datetime import datetime, timezone
import uuid


class DailySubmission(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    storeManagerId: str
    storeManagerName: str
    storeId: str
    storeName: str
    taskTemplateId: str
    taskTitle: str
    taskDescription: str
    date: str
    images: List[str] = []
    textResponse: Optional[str] = None
    textPrompt: Optional[str] = None
    status: str = 'pending'
    rating: Optional[int] = None
    comments: Optional[str] = None
    reviewedBy: Optional[str] = None
    reviewedAt: Optional[datetime] = None
    submittedAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SubmissionCreate(BaseModel):
    taskTemplateId: str
    images: List[str] = []
    textResponse: Optional[str] = None
    latitude: float
    longitude: float


class ReviewSubmission(BaseModel):
    submissionId: str
    status: str
    rating: int
    comments: Optional[str] = None
