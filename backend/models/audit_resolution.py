"""Audit Resolution models for tracking failed mobile audits."""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
import uuid


class FailedAuditResolution(BaseModel):
    """Tracks failed mobile audits that need resolution by Retail Head."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    # Original audit info
    auditTaskId: str
    auditDate: str  # Original date of audit
    storeId: str
    storeName: str
    mobileId: str
    modelName: str
    expectedSerial: str
    
    # Original submission info
    originalImageUrl: str
    originalSubmittedAt: str
    foundSerials: List[str] = []  # What AI found in the image
    aiConfidence: float = 0
    aiMessage: str = ""
    
    # Manager info
    managerId: str
    managerEmail: str
    
    # Retail Head info
    retailHeadId: str
    retailHeadEmail: str = ""
    
    # Resolution status
    status: str = "pending"  # pending, resolution_submitted, approved, rejected
    
    # Resolution submission (when manager submits new photo)
    resolutionImageUrl: Optional[str] = None
    resolutionSubmittedAt: Optional[str] = None
    resolutionNote: Optional[str] = None
    
    # Retail Head review
    reviewedBy: Optional[str] = None
    reviewedAt: Optional[str] = None
    reviewNote: Optional[str] = None
    
    # Timestamps
    createdAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updatedAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ResolutionSubmit(BaseModel):
    """Model for manager submitting resolution photo."""
    resolutionId: str
    imageUrl: str
    note: Optional[str] = None


class ResolutionReview(BaseModel):
    """Model for Retail Head reviewing a resolution."""
    resolutionId: str
    action: str  # approve, reject, request_resubmit
    note: Optional[str] = None
