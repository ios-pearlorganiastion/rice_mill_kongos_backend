from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class TopicBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Topic name (e.g. HRMS, Attendance)")
    slug: Optional[str] = Field(None, max_length=100, description="Slug identifier (auto-generated if omitted)")
    route: Optional[str] = Field(None, max_length=255, description="URL route (e.g. hrms, hrms/attendance; auto-generated if omitted)")
    order_index: int = Field(0, description="Order index for sorting")
    is_active: bool = Field(True, description="Active status")


class TopicCreate(TopicBase):
    parent_id: Optional[int] = Field(None, description="Parent topic ID for sub-topics. Leave null for main topic.")


class SubtopicCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Subtopic name (e.g. Attendance)")
    slug: Optional[str] = Field(None, max_length=100, description="Slug identifier (auto-generated if omitted)")
    route: Optional[str] = Field(None, max_length=255, description="Custom route if needed (auto-generated as parent/slug if omitted)")
    order_index: int = Field(0, description="Order index for sorting")
    is_active: bool = Field(True, description="Active status")


class TopicUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    slug: Optional[str] = Field(None, max_length=100)
    route: Optional[str] = Field(None, max_length=255)
    order_index: Optional[int] = Field(None)
    is_active: Optional[bool] = Field(None)
    parent_id: Optional[int] = Field(None)


class TopicOut(BaseModel):
    id: int
    name: str
    slug: str
    route: str
    order_index: int
    is_active: bool
    parent_id: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class TopicTreeOut(TopicOut):
    sub_topics: List["TopicTreeOut"] = []


class TopicDetailOut(TopicOut):
    parent: Optional[TopicOut] = None
    sub_topics: List[TopicOut] = []
    breadcrumbs: List[str] = []


class TopicDropdownOption(BaseModel):
    id: int
    name: str
    route: str
    is_active: bool
    parent_id: Optional[int] = None
    parent_name: Optional[str] = None
    label: str


class TopicToggleStatusOut(BaseModel):
    id: int
    name: str
    route: str
    is_active: bool
    message: str


TopicTreeOut.model_rebuild()
