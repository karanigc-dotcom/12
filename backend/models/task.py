"""Task models."""
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime, timezone
import uuid

# All head role types
HEAD_ROLES = ['head', 'head_mobile', 'head_marketing', 'head_accounts']

# Map head role to store field name
HEAD_ROLE_TO_STORE_FIELD = {
    'head': 'retailHeadId',
    'head_mobile': 'retailHeadMobileId',
    'head_marketing': 'marketingHeadId',
    'head_accounts': 'accountsHeadId',
}

HEAD_ROLE_LABELS = {
    'head': 'Retail Head',
    'head_mobile': 'Retail Head Mobile',
    'head_marketing': 'Marketing Head',
    'head_accounts': 'Accounts Head',
}


class TaskTemplate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    requiresImages: bool
    maxImages: int = 3
    requiresText: bool = False
    textPrompt: Optional[str] = None
    assignedManagerType: str = 'manager'  # manager | manager_mobile | manager_accounts
    reviewerHeadType: str = 'head'  # head | head_mobile | head_marketing | head_accounts
    hasDeadline: bool = False
    deadlineTime: Optional[str] = None
    hasStartTime: bool = False
    startTime: Optional[str] = None
    # Frequency:
    #   - 'daily' (default) → shows every day
    #   - 'weekly'          → shows only on the days listed in weeklyDays
    #                         (weeklyDays is a list of ints, 0=Mon … 6=Sun)
    #   - 'one_time'        → shows until every eligible store has submitted; then hidden
    #                         from manager dashboards but kept for admin records
    frequency: str = 'daily'
    weeklyDays: list[int] = Field(default_factory=list)
    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TaskTemplateCreate(BaseModel):
    title: str
    description: str
    requiresImages: bool
    maxImages: int = 3
    requiresText: bool = False
    textPrompt: Optional[str] = None
    assignedManagerType: str = 'manager'
    reviewerHeadType: str = 'head'
    hasDeadline: bool = False
    deadlineTime: Optional[str] = None
    hasStartTime: bool = False
    startTime: Optional[str] = None
    frequency: str = 'daily'
    weeklyDays: list[int] = Field(default_factory=list)
