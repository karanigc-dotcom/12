"""Push notification models."""
from pydantic import BaseModel


class PushSubscription(BaseModel):
    endpoint: str
    keys: dict


class PushSubscriptionCreate(BaseModel):
    subscription: dict
    userId: str
