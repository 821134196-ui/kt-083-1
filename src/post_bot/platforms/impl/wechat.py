"""微信公众号适配器 - Stub 实现."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..registry import register_adapter
from .stub_base import StubPlatformAdapter


@register_adapter("wechat")
class WechatAdapter(StubPlatformAdapter):
    """微信公众号平台适配器.

    公众号特点：
    - 支持标题 + 正文 + 摘要结构
    - 正文字数限制较大（约 20000 字）
    - 封面图必填
    - 原创声明、赞赏等功能
    - 标签用于文章分类
    """

    PLATFORM_NAME = "wechat"
    DISPLAY_NAME = "微信公众号"
    MAX_CONTENT_LENGTH = 20000
    MAX_TITLE_LENGTH = 64
    MAX_TAGS = 3
    MAX_MEDIA_COUNT = 1
    SUPPORTED_MEDIA_TYPES = ["image"]
    FEATURES = ["articles", "cover_image", "tags", "rich_text"]

    def adapt_content(
        self,
        title: str,
        content: str,
        summary: Optional[str] = None,
        tags: Optional[list] = None,
        media_files: Optional[list] = None,
        platform_specific: Optional[Dict[str, Any]] = None,
    ):
        from ..models import PlatformContent

        info = self.get_platform_info()
        tags = tags or []
        media_files = media_files or []

        adapted_tags = tags[: info.max_tags]
        adapted_media = media_files[: info.max_media_count]

        if platform_specific:
            adapted_title = platform_specific.get("title") or title
            adapted_content_text = platform_specific.get("content") or content
            adapted_summary = platform_specific.get("summary") or summary
        else:
            adapted_title = title[: info.max_title_length] if title else title
            adapted_content_text = content[: info.max_content_length]
            adapted_summary = summary[:120] if summary else None

        return PlatformContent(
            title=adapted_title,
            content=adapted_content_text,
            summary=adapted_summary,
            tags=adapted_tags,
            hashtags=[],
            media_files=adapted_media,
            metadata=platform_specific or {},
        )
