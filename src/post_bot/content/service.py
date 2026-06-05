"""内容管理服务 - 草稿、内容库、素材管理."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from sqlalchemy.orm import Session

from ..config import get_config
from ..models.database import get_session
from ..models.entities import Content, Material
from ..models.enums import ContentStatus, MaterialType
from .dto import (
    ContentCreate,
    ContentOut,
    ContentUpdate,
    MaterialCreate,
    MaterialOut,
    PlatformAdaptation,
)


class ContentService:
    """内容管理服务."""

    def __init__(self, db_session: Optional[Session] = None) -> None:
        self._external_session = db_session is not None
        self._session = db_session

    @property
    def session(self) -> Session:
        if self._session is None or not self._session.is_active:
            if self._external_session:
                raise RuntimeError("外部会话已失效")
            self._session = next(iter([get_session()])) if False else None
        return self._session if self._session is not None else self._get_fresh_session()

    def _get_fresh_session(self) -> Session:
        from contextlib import contextmanager
        ctx = get_session()
        session = ctx.__enter__()
        return session

    def create_content(self, data: ContentCreate) -> ContentOut:
        """创建内容草稿."""
        with get_session() as session:
            content = Content(
                title=data.title,
                content=data.content,
                summary=data.summary,
                status=ContentStatus.DRAFT,
                tags=data.tags,
                extra_data=data.metadata,
                platform_adaptations={
                    k: v.model_dump() for k, v in data.platform_adaptations.items()
                },
            )
            session.add(content)
            session.flush()

            for mat_data in data.materials:
                material = Material(
                    content_id=content.id,
                    type=MaterialType(mat_data.type),
                    file_path=mat_data.file_path,
                    file_name=mat_data.file_name,
                    mime_type=mat_data.mime_type,
                    file_size=mat_data.file_size,
                    width=mat_data.width,
                    height=mat_data.height,
                    duration=mat_data.duration,
                    extra_data=mat_data.metadata,
                )
                session.add(material)

            session.refresh(content)
            return ContentOut.model_validate(content)

    def get_content(self, content_id: int) -> Optional[ContentOut]:
        """根据 ID 获取内容."""
        with get_session() as session:
            content = session.get(Content, content_id)
            if content is None:
                return None
            return ContentOut.model_validate(content)

    def list_contents(
        self,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[ContentOut]:
        """列出内容."""
        with get_session() as session:
            query = session.query(Content)
            if status:
                query = query.filter(Content.status == ContentStatus(status))
            if keyword:
                like = f"%{keyword}%"
                query = query.filter(
                    (Content.title.like(like)) | (Content.content.like(like))
                )
            query = query.order_by(Content.updated_at.desc()).offset(offset).limit(limit)
            return [ContentOut.model_validate(c) for c in query.all()]

    def update_content(self, content_id: int, data: ContentUpdate) -> Optional[ContentOut]:
        """更新内容."""
        with get_session() as session:
            content = session.get(Content, content_id)
            if content is None:
                return None

            if data.title is not None:
                content.title = data.title
            if data.content is not None:
                content.content = data.content
            if data.summary is not None:
                content.summary = data.summary
            if data.tags is not None:
                content.tags = data.tags
            if data.metadata is not None:
                content.extra_data = data.metadata
            if data.status is not None:
                content.status = ContentStatus(data.status)
            if data.platform_adaptations is not None:
                content.platform_adaptations = {
                    k: v.model_dump() for k, v in data.platform_adaptations.items()
                }

            session.flush()
            session.refresh(content)
            return ContentOut.model_validate(content)

    def delete_content(self, content_id: int) -> bool:
        """删除内容."""
        with get_session() as session:
            content = session.get(Content, content_id)
            if content is None:
                return False
            session.delete(content)
            return True

    def add_material(self, content_id: int, data: MaterialCreate) -> Optional[MaterialOut]:
        """为内容添加素材."""
        with get_session() as session:
            content = session.get(Content, content_id)
            if content is None:
                return None
            material = Material(
                content_id=content_id,
                type=MaterialType(data.type),
                file_path=data.file_path,
                file_name=data.file_name,
                mime_type=data.mime_type,
                file_size=data.file_size,
                width=data.width,
                height=data.height,
                duration=data.duration,
                extra_data=data.metadata,
            )
            session.add(material)
            session.flush()
            session.refresh(material)
            return MaterialOut.model_validate(material)

    def remove_material(self, material_id: int) -> bool:
        """删除素材."""
        with get_session() as session:
            material = session.get(Material, material_id)
            if material is None:
                return False
            session.delete(material)
            return True

    def set_platform_adaptation(
        self, content_id: int, platform: str, adaptation: PlatformAdaptation
    ) -> Optional[ContentOut]:
        """设置特定平台的内容适配."""
        with get_session() as session:
            content = session.get(Content, content_id)
            if content is None:
                return None
            adaptations = dict(content.platform_adaptations or {})
            adaptations[platform] = adaptation.model_dump()
            content.platform_adaptations = adaptations
            session.refresh(content)
            return ContentOut.model_validate(content)

    def mark_ready(self, content_id: int) -> Optional[ContentOut]:
        """标记内容为就绪状态."""
        return self.update_content(
            content_id, ContentUpdate(status=ContentStatus.READY.value)
        )

    def mark_archived(self, content_id: int) -> Optional[ContentOut]:
        """归档内容."""
        return self.update_content(
            content_id, ContentUpdate(status=ContentStatus.ARCHIVED.value)
        )

    def store_uploaded_file(
        self, file_name: str, file_bytes: bytes, sub_dir: str = "uploads"
    ) -> Path:
        """存储上传的文件到数据目录."""
        config = get_config()
        import uuid
        ext = Path(file_name).suffix
        unique_name = f"{uuid.uuid4().hex}{ext}"
        target_dir = config.data_dir / sub_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / unique_name
        target_path.write_bytes(file_bytes)
        return target_path
