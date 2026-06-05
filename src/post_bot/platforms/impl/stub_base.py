"""Stub 平台适配器基类 - 提供默认实现，便于快速开发."""
from __future__ import annotations

import hashlib
import random
import time
from typing import Any, Dict, List, Optional

from ..base import BasePlatformAdapter
from ..models import AnalyticsData, PlatformContent, PlatformInfo, PublishResult


class StubPlatformAdapter(BasePlatformAdapter):
    """Stub 适配器基类.

    提供默认的 mock 实现，用于开发和测试。
    子类可以覆盖 get_platform_info 和 adapt_content 来自定义行为。
    """

    PLATFORM_NAME: str = "stub"
    DISPLAY_NAME: str = "Stub Platform"
    MAX_CONTENT_LENGTH: int = 2000
    MAX_TITLE_LENGTH: int = 200
    MAX_TAGS: int = 10
    MAX_MEDIA_COUNT: int = 9
    SUPPORTED_MEDIA_TYPES: List[str] = ["image", "video"]
    FEATURES: List[str] = ["stub", "mock"]

    def get_platform_info(self) -> PlatformInfo:
        return PlatformInfo(
            name=self.PLATFORM_NAME,
            display_name=self.DISPLAY_NAME,
            max_content_length=self.MAX_CONTENT_LENGTH,
            max_title_length=self.MAX_TITLE_LENGTH,
            max_tags=self.MAX_TAGS,
            max_media_count=self.MAX_MEDIA_COUNT,
            supported_media_types=self.SUPPORTED_MEDIA_TYPES,
            features=self.FEATURES,
        )

    def adapt_content(
        self,
        title: str,
        content: str,
        summary: Optional[str] = None,
        tags: Optional[list] = None,
        media_files: Optional[list] = None,
        platform_specific: Optional[Dict[str, Any]] = None,
    ) -> PlatformContent:
        info = self.get_platform_info()
        tags = tags or []
        media_files = media_files or []

        adapted_tags = tags[: info.max_tags]
        adapted_media = media_files[: info.max_media_count]

        hashtags = [f"#{tag}#" for tag in adapted_tags]

        if platform_specific:
            adapted_title = platform_specific.get("title") or title
            adapted_content_text = platform_specific.get("content") or content
            adapted_summary = platform_specific.get("summary") or summary
            extra_hashtags = platform_specific.get("hashtags", [])
            hashtags.extend(extra_hashtags)
        else:
            adapted_title = title[: info.max_title_length] if title else title
            adapted_content_text = content
            adapted_summary = summary

        max_content = info.max_content_length
        hashtag_text = " ".join(hashtags)
        available = max_content - len(hashtag_text) - 2
        if len(adapted_content_text) > available:
            adapted_content_text = adapted_content_text[:available] + "..."

        final_content = adapted_content_text
        if hashtag_text:
            final_content = f"{adapted_content_text}\n\n{hashtag_text}"

        return PlatformContent(
            title=adapted_title,
            content=final_content.strip(),
            summary=adapted_summary,
            tags=adapted_tags,
            hashtags=hashtags,
            media_files=adapted_media,
            metadata=platform_specific or {},
        )

    def validate_content(self, adapted_content: PlatformContent) -> tuple[bool, list[str]]:
        errors = []
        info = self.get_platform_info()

        if len(adapted_content.content) > info.max_content_length:
            errors.append(
                f"内容长度 {len(adapted_content.content)} 超过限制 {info.max_content_length}"
            )

        if adapted_content.title and len(adapted_content.title) > info.max_title_length:
            errors.append(
                f"标题长度 {len(adapted_content.title)} 超过限制 {info.max_title_length}"
            )

        if len(adapted_content.tags) > info.max_tags:
            errors.append(
                f"标签数量 {len(adapted_content.tags)} 超过限制 {info.max_tags}"
            )

        if len(adapted_content.media_files) > info.max_media_count:
            errors.append(
                f"媒体数量 {len(adapted_content.media_files)} 超过限制 {info.max_media_count}"
            )

        return (len(errors) == 0, errors)

    def publish(
        self,
        adapted_content: PlatformContent,
        token: str,
        account_id: Optional[str] = None,
    ) -> PublishResult:
        if random.random() < 0.1:
            return PublishResult.rate_limit(retry_after_seconds=random.randint(30, 120))

        if random.random() < 0.05:
            return PublishResult.fail(
                error_code="STUB_ERROR",
                error_message="Simulated publish failure",
            )

        content_hash = hashlib.md5(
            (adapted_content.content + str(time.time())).encode()
        ).hexdigest()

        platform_id = f"{self.PLATFORM_NAME}_{content_hash[:16]}"
        platform_url = f"https://{self.PLATFORM_NAME}.example.com/status/{platform_id}"

        time.sleep(random.uniform(0.1, 0.5))

        return PublishResult.ok(
            platform_content_id=platform_id,
            platform_url=platform_url,
            response_data={"stub": True, "account_id": account_id},
        )

    def fetch_analytics(
        self,
        platform_content_id: str,
        token: str,
        account_id: Optional[str] = None,
    ) -> Optional[AnalyticsData]:
        return AnalyticsData(
            platform_content_id=platform_content_id,
            views=random.randint(100, 10000),
            likes=random.randint(10, 1000),
            comments=random.randint(0, 200),
            shares=random.randint(0, 100),
            collects=random.randint(0, 500),
            engagement_rate=random.uniform(0.01, 0.15),
            extra_metrics={"stub": True},
        )
