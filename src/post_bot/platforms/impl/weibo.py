"""微博适配器 - Stub 实现."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..registry import register_adapter
from .stub_base import StubPlatformAdapter


@register_adapter("weibo")
class WeiboAdapter(StubPlatformAdapter):
    """微博平台适配器.

    微博特点：
    - 正文最多 2000 字（长微博模式），普通模式 140 字
    - 支持话题 #话题# 格式
    - 最多 9 张图
    - @用户提及
    """

    PLATFORM_NAME = "weibo"
    DISPLAY_NAME = "微博"
    MAX_CONTENT_LENGTH = 2000
    MAX_TITLE_LENGTH = 0
    MAX_TAGS = 10
    MAX_MEDIA_COUNT = 9
    SUPPORTED_MEDIA_TYPES = ["image", "video"]
    FEATURES = ["topics", "mentions", "images", "videos"]

    def adapt_content(
        self,
        title: str,
        content: str,
        summary: Optional[str] = None,
        tags: Optional[list] = None,
        media_files: Optional[list] = None,
        platform_specific: Optional[Dict[str, Any]] = None,
    ):
        info = self.get_platform_info()
        tags = tags or []
        media_files = media_files or []

        adapted_tags = tags[: info.max_tags]
        adapted_media = media_files[: info.max_media_count]

        hashtags = [f"#{tag}#" for tag in adapted_tags]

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

        return self._platform_content_class()(
            title=None,
            content=final_content.strip(),
            summary=None,
            tags=adapted_tags,
            hashtags=hashtags,
            mentions=mentions,
            media_files=adapted_media,
            metadata=platform_specific or {},
        )

    def _platform_content_class(self):
        from ..models import PlatformContent
        return PlatformContent
