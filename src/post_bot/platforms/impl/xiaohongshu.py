"""小红书适配器 - Stub 实现."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..registry import register_adapter
from .stub_base import StubPlatformAdapter


@register_adapter("xiaohongshu")
class XiaohongshuAdapter(StubPlatformAdapter):
    """小红书平台适配器.

    小红书特点：
    - 标题（最多 20 字）+ 正文（最多 1000 字）
    - 图片/视频为主，图文笔记
    - 话题标签使用 #话题 格式
    - @用户
    - 最多 18 张图
    """

    PLATFORM_NAME = "xiaohongshu"
    DISPLAY_NAME = "小红书"
    MAX_CONTENT_LENGTH = 1000
    MAX_TITLE_LENGTH = 20
    MAX_TAGS = 15
    MAX_MEDIA_COUNT = 18
    SUPPORTED_MEDIA_TYPES = ["image", "video"]
    FEATURES = ["hashtags", "mentions", "images", "videos", "notes"]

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
            adapted_title = platform_specific.get("title") or title
            adapted_content_text = platform_specific.get("content") or content
            extra_hashtags = platform_specific.get("hashtags", [])
            hashtags.extend(extra_hashtags)
            mentions = platform_specific.get("mentions", [])
        else:
            adapted_title = title[: info.max_title_length] if title else title
            adapted_content_text = content
            mentions = []

        max_content = info.max_content_length
        hashtag_text = " ".join(hashtags)
        mention_text = " ".join([f"@{m}" for m in mentions])
        total_extra = len(hashtag_text) + len(mention_text) + 4

        available = max_content - total_extra
        if len(adapted_content_text) > available:
            adapted_content_text = adapted_content_text[:available] + "..."

        parts = [adapted_content_text]
        if hashtag_text:
            parts.append(hashtag_text)
        if mention_text:
            parts.append(mention_text)

        final_content = "\n\n".join(p for p in parts if p)

        return PlatformContent(
            title=adapted_title,
            content=final_content.strip(),
            summary=None,
            tags=adapted_tags,
            hashtags=hashtags,
            mentions=mentions,
            media_files=adapted_media,
            metadata=platform_specific or {},
        )
