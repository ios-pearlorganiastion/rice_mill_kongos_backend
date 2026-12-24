from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FcmTokenUpdateRequest(BaseModel):
    fcm_token: str = Field(min_length=10, max_length=512)
    device_type: str = Field(default="web", max_length=30)


class FcmTokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    fcm_token: str
    device_type: str
    is_active: bool
    last_used_at: Optional[datetime] = None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    recipient_user_id: int
    target_role: Optional[str] = None
    title: str
    body: str
    notification_type: str
    data_json: Optional[str] = None
    is_read: bool
    read_at: Optional[datetime] = None
    fcm_sent: bool
    created_at: datetime


class NotificationListOut(BaseModel):
    total: int
    unread_count: int
    items: list[NotificationOut]


class TestPushRequest(BaseModel):
    user_id: Optional[int] = None
    roles: Optional[list[str]] = None
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=1000)
    notification_type: str = "TEST"
    data: Optional[dict[str, str]] = None
