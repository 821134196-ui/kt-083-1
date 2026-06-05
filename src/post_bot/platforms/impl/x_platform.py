"""X (Twitter) 适配器 - Stub 实现."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..registry import register_adapter
from .stub_base import StubPlatformAdapter


@register_adapter("x")
class XAdapter(StubPlatformAdapter):
    """X (原 Twitter) 平台适配器.

    X 特点：
    - 每条推文最多 280 字符（蓝V可更多）
    - 使用 #话题 格式
    - @用户提及
    - 最多 4 张图或 1 个视频
    - 支持转推、引用
    """

    PLATFORM_NAME = "x"
    DISPLAY_NAME = "X (Twitter)"
    MAX_CONTENT_LENGTH = 280
    MAX_TITLE_LENGTH = 0
    MAX_TAGS = 5
    MAX_MEDIA_COUNT = 4
    SUPPORTED_MEDIA_TYPES = ["image", "video", "gif"]
    FEATURES = ["hashtags", "mentions", "images", "videos", "threads"]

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

        hashtags = [f"#{tag}" for tag in adapted_tags]

        if platform_specific:
            adapted_content_text = platform_specific.get("content") or content
            extra_hashtags = platform_specific.get("hashtags", [])
            hashtags.extend(extra_hashtags)
            mentions = platform_specific.get("mentions", [])
        else:
            adapted_content_text = content
            mentions = []

        max_content = info.max_content_length
        hashtag_text = " ".join(hashtags)
        mention_text = " ".join([f"@{m}" for m in mentions])
        total_extra = len(hashtag_text) + len(mention_text) + 2

        available = max_content - total_extra
        if len(adapted_content_text) > available:
            adapted_content_text = adapted_content_text[:available] + "…"

        parts = [adapted_content_text]
        if mention_text:
            parts.append(mention_text)
        if hashtag_text:
            parts.append(hashtag_text)

        final_content = " ".join(p for p in parts if p)

        return PlatformContent(
            title=None,
            content=final_content.strip(),
            summary=None,
            tags=adapted_tags,
            hashtags=hashtags,
            mentions=mentions,
            media_files=adapted_media,
            metadata=platform_specific or {},
        )
