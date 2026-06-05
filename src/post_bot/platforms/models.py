"""平台适配器数据模型."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PlatformContent(BaseModel):
    """适配后的平台内容."""
    title: Optional[str] = None
    content: str
    summary: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)
    mentions: List[str] = Field(default_factory=list)
    media_files: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PublishResult(BaseModel):
    """发布结果."""
    success: bool
    platform_content_id: Optional[str] = None
    platform_url: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    response_data: Dict[str, Any] = Field(default_factory=dict)
    published_at: Optional[datetime] = None

    @classmethod
    def ok(
        cls,
        platform_content_id: str,
        platform_url: Optional[str] = None,
        response_data: Optional[Dict[str, Any]] = None,
    ) -> "PublishResult":
        return cls(
            success=True,
            platform_content_id=platform_content_id,
            platform_url=platform_url,
            response_data=response_data or {},
            published_at=datetime.now(),
        )

    @classmethod
    def fail(
        cls,
        error_code: str,
        error_message: str,
        response_data: Optional[Dict[str, Any]] = None,
    ) -> "PublishResult":
        return cls(
            success=False,
            error_code=error_code,
            error_message=error_message,
            response_data=response_data or {},
        )

    @classmethod
    def rate_limit(cls, retry_after_seconds: int = 60) -> "PublishResult":
        return cls(
            success=False,
            error_code="RATE_LIMITED",
            error_message=f"Rate limited, retry after {retry_after_seconds}s",
            response_data={"retry_after": retry_after_seconds},
        )


class AnalyticsData(BaseModel):
    """平台数据分析结果."""
    platform_content_id: str
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    collects: int = 0
    engagement_rate: float = 0.0
    extra_metrics: Dict[str, Any] = Field(default_factory=dict)
    fetched_at: datetime = Field(default_factory=datetime.now)


class PlatformInfo(BaseModel):
    """平台元信息."""
    name: str
    display_name: str
    max_content_length: int
    max_title_length: int
    max_tags: int
    max_media_count: int
    supported_media_types: List[str]
    features: List[str] = Field(default_factory=list)
