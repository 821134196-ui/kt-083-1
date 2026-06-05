"""数据模型定义 - ORM 实体."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .enums import (
    ContentStatus,
    MaterialType,
    PlatformPublishStatus,
    PublishStatus,
    ScheduleType,
    TokenStatus,
)


class Content(Base):
    """内容实体."""

    __tablename__ = "contents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[ContentStatus] = mapped_column(
        Enum(ContentStatus), default=ContentStatus.DRAFT, index=True
    )
    tags: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    extra_data: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    platform_adaptations: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    materials: Mapped[List["Material"]] = relationship(
        back_populates="content", cascade="all, delete-orphan"
    )
    schedules: Mapped[List["Schedule"]] = relationship(back_populates="content")
    publish_tasks: Mapped[List["PublishTask"]] = relationship(back_populates="content")


class Material(Base):
    """素材实体."""

    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    content_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("contents.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[MaterialType] = mapped_column(Enum(MaterialType), index=True)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[Optional[int]] = mapped_column(Integer)
    height: Mapped[Optional[int]] = mapped_column(Integer)
    duration: Mapped[Optional[float]] = mapped_column(Float)
    extra_data: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    content: Mapped[Optional[Content]] = relationship(back_populates="materials")


class PlatformToken(Base):
    """平台访问令牌."""

    __tablename__ = "platform_tokens"
    __table_args__ = (
        UniqueConstraint("platform", "account_id", name="uq_platform_account"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    account_name: Mapped[Optional[str]] = mapped_column(String(255))
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_encrypted: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[TokenStatus] = mapped_column(
        Enum(TokenStatus), default=TokenStatus.ACTIVE, index=True
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    scopes: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    extra_data: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )
    last_refreshed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class Schedule(Base):
    """排期任务."""

    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    content_id: Mapped[int] = mapped_column(
        ForeignKey("contents.id", ondelete="CASCADE"), index=True
    )
    schedule_type: Mapped[ScheduleType] = mapped_column(
        Enum(ScheduleType), default=ScheduleType.ONCE, index=True
    )
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    cron_expression: Mapped[Optional[str]] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    extra_data: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)

    content: Mapped[Content] = relationship(back_populates="schedules")
    publish_tasks: Mapped[List["PublishTask"]] = relationship(back_populates="schedule")


class PublishTask(Base):
    """发布任务（一次具体的发布执行）."""

    __tablename__ = "publish_tasks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    content_id: Mapped[int] = mapped_column(
        ForeignKey("contents.id", ondelete="CASCADE"), index=True
    )
    schedule_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("schedules.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[PublishStatus] = mapped_column(
        Enum(PublishStatus), default=PublishStatus.PENDING, index=True
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    extra_data: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )

    content: Mapped[Content] = relationship(back_populates="publish_tasks")
    schedule: Mapped[Optional[Schedule]] = relationship(back_populates="publish_tasks")
    platform_tasks: Mapped[List["PlatformPublishTask"]] = relationship(
        back_populates="publish_task", cascade="all, delete-orphan"
    )
    analytics: Mapped[List["ContentAnalytics"]] = relationship(
        back_populates="publish_task", cascade="all, delete-orphan"
    )


class PlatformPublishTask(Base):
    """单个平台的发布任务."""

    __tablename__ = "platform_publish_tasks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    publish_task_id: Mapped[int] = mapped_column(
        ForeignKey("publish_tasks.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[PlatformPublishStatus] = mapped_column(
        Enum(PlatformPublishStatus), default=PlatformPublishStatus.PENDING, index=True
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    platform_content_id: Mapped[Optional[str]] = mapped_column(String(255))
    platform_url: Mapped[Optional[str]] = mapped_column(String(1024))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    error_code: Mapped[Optional[str]] = mapped_column(String(100))
    response_data: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    adapted_content: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )

    publish_task: Mapped[PublishTask] = relationship(back_populates="platform_tasks")


class ContentAnalytics(Base):
    """发布后的数据分析."""

    __tablename__ = "content_analytics"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    publish_task_id: Mapped[int] = mapped_column(
        ForeignKey("publish_tasks.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    platform_content_id: Mapped[str] = mapped_column(String(255), index=True)
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    collects: Mapped[int] = mapped_column(Integer, default=0)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0)
    extra_metrics: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=func.now(), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    publish_task: Mapped[PublishTask] = relationship(back_populates="analytics")


class SensitiveWord(Base):
    """敏感词库."""

    __tablename__ = "sensitive_words"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    word: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(100), default="general")
    severity: Mapped[int] = mapped_column(Integer, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class ValidationRule(Base):
    """平台校验规则."""

    __tablename__ = "validation_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    rule_type: Mapped[str] = mapped_column(String(100), nullable=False)
    rule_config: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[Optional[str]] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )


all_models = [
    Content,
    Material,
    PlatformToken,
    Schedule,
    PublishTask,
    PlatformPublishTask,
    ContentAnalytics,
    SensitiveWord,
    ValidationRule,
]
