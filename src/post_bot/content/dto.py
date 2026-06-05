"""内容管理 DTO 模型."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import AliasChoices, BaseModel, Field, ConfigDict


class MaterialCreate(BaseModel):
    """创建素材请求."""
    type: str
    file_path: str
    file_name: str
    mime_type: str = ""
    file_size: int = 0
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class MaterialOut(BaseModel):
    """素材输出."""
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    content_id: Optional[int]
    type: str
    file_path: str
    file_name: str
    mime_type: str
    file_size: int
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[float] = None
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        validation_alias="extra_data",
    )
    created_at: datetime


class PlatformAdaptation(BaseModel):
    """平台适配内容."""
    title: Optional[str] = None
    content: Optional[str] = None
    summary: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)
    mentions: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ContentCreate(BaseModel):
    """创建内容请求."""
    title: str
    content: str
    summary: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    materials: List[MaterialCreate] = Field(default_factory=list)
    platform_adaptations: Dict[str, PlatformAdaptation] = Field(default_factory=dict)


class ContentUpdate(BaseModel):
    """更新内容请求."""
    title: Optional[str] = None
    content: Optional[str] = None
    summary: Optional[str] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    platform_adaptations: Optional[Dict[str, PlatformAdaptation]] = None


class ContentOut(BaseModel):
    """内容输出."""
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    title: str
    content: str
    summary: Optional[str] = None
    status: str
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        validation_alias="extra_data",
    )
    platform_adaptations: Dict[str, Any] = Field(default_factory=dict)
    materials: List[MaterialOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime] = None
