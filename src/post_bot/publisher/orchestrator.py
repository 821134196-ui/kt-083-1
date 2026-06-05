"""发布编排服务 - 协调内容适配、校验、发布、重试与状态跟踪."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..auth.token_service import TokenService
from ..config import get_config
from ..models.database import get_session
from ..models.entities import (
    Content,
    PlatformPublishTask,
    PublishTask,
)
from ..models.enums import (
    ContentStatus,
    PlatformPublishStatus,
    PublishStatus,
)
from ..platforms.models import PlatformContent, PublishResult
from ..platforms.registry import get_global_registry
from ..validator.service import ContentValidator
from .backoff import BackoffStrategy, get_rate_limiter

logger = logging.getLogger(__name__)


class PublishOrchestrator:
    """发布编排器.

    负责:
    - 将内容适配到各平台
    - 校验内容合法性
    - 调用平台适配器执行发布
    - 处理发布失败与重试退避
    - 跟踪发布状态与回执
    - 对失败平台进行补发
    """

    def __init__(self) -> None:
        self._registry = get_global_registry()
        self._token_service = TokenService()
        self._validator = ContentValidator()
        self._backoff = BackoffStrategy()
        self._config = get_config()

    def create_publish_task(
        self,
        content_id: int,
        platforms: List[str],
        scheduled_at: Optional[datetime] = None,
        schedule_id: Optional[int] = None,
    ) -> Optional[PublishTask]:
        """创建发布任务."""
        scheduled_at = scheduled_at or datetime.now()

        with get_session() as session:
            content = session.get(Content, content_id)
            if content is None:
                logger.error("内容不存在: %s", content_id)
                return None

            task = PublishTask(
                content_id=content_id,
                schedule_id=schedule_id,
                status=PublishStatus.PENDING,
                scheduled_at=scheduled_at,
                max_retries=self._config.retry.max_attempts,
            )
            session.add(task)
            session.flush()

            valid_platforms = [p for p in platforms if self._registry.has(p)]
            for platform in valid_platforms:
                pf_task = PlatformPublishTask(
                    publish_task_id=task.id,
                    platform=platform,
                    status=PlatformPublishStatus.PENDING,
                    max_retries=self._config.retry.max_attempts,
                )
                session.add(pf_task)

            if content.status == ContentStatus.DRAFT or content.status == ContentStatus.READY:
                content.status = ContentStatus.SCHEDULED

            session.refresh(task)
            return task

    def _get_account_id_for_platform(self, platform: str) -> Optional[str]:
        """获取平台的账号 ID（取第一个激活的令牌）."""
        tokens = self._token_service.list_tokens(platform=platform)
        active = [t for t in tokens if t["status"] == "active"]
        if active:
            return active[0]["account_id"]
        return None

    def _adapt_and_validate(
        self,
        content: Content,
        platform: str,
    ) -> tuple[Optional[PlatformContent], List[str]]:
        """适配并校验内容."""
        adapter = self._registry.get(platform)
        if adapter is None:
            return None, [f"平台 {platform} 未注册"]

        adaptations = content.platform_adaptations or {}
        platform_specific = adaptations.get(platform)

        media_files = [m.file_path for m in content.materials] if content.materials else []

        adapted = adapter.adapt_content(
            title=content.title,
            content=content.content,
            summary=content.summary,
            tags=content.tags or [],
            media_files=media_files,
            platform_specific=platform_specific,
        )

        is_valid, errors = adapter.validate_content(adapted)
        if not is_valid:
            return adapted, errors

        media_info = [
            {"path": m.file_path, "type": m.type.value}
            for m in (content.materials or [])
        ]
        validation = self._validator.validate_content(
            content=adapted.content,
            title=adapted.title,
            platform=platform,
            media_files=media_info,
        )
        if validation.has_errors:
            errors.extend([i.message for i in validation.errors])

        return adapted, errors

    def _publish_single_platform(
        self,
        pf_task_id: int,
        platform: str,
        adapted_content: PlatformContent,
        account_id: str,
    ) -> PublishResult:
        """在单个平台执行发布（带限频控制）."""
        rate_limiter = get_rate_limiter(platform)
        rate_limiter.acquire(tokens=1.0, blocking=True)

        adapter = self._registry.get_or_raise(platform)
        token = self._token_service.get_access_token(platform, account_id)
        if token is None:
            return PublishResult.fail(
                error_code="NO_TOKEN",
                error_message=f"平台 {platform} 账号 {account_id} 无有效令牌",
            )

        return adapter.publish(
            adapted_content=adapted_content,
            token=token,
            account_id=account_id,
        )

    def execute_publish_task(self, task_id: int) -> bool:
        """执行发布任务.

        并行发布到多个平台，处理单个平台失败与重试。
        """
        with get_session() as session:
            task = session.get(PublishTask, task_id)
            if task is None:
                logger.error("发布任务不存在: %s", task_id)
                return False

            if task.status not in (
                PublishStatus.PENDING,
                PublishStatus.SCHEDULED,
                PublishStatus.RETRYING,
            ):
                logger.warning("发布任务状态不允许执行: %s -> %s", task_id, task.status)
                return False

            content = session.get(Content, task.content_id)
            if content is None:
                logger.error("关联内容不存在: task_id=%s", task_id)
                task.status = PublishStatus.FAILED
                task.error_message = "关联内容不存在"
                return False

            task.status = PublishStatus.PUBLISHING
            task.started_at = datetime.now()

            platform_tasks_data = []
            for pf_task in task.platform_tasks:
                if pf_task.status not in (
                    PlatformPublishStatus.PENDING,
                    PlatformPublishStatus.RETRYING,
                    PlatformPublishStatus.FAILED,
                ):
                    continue

                account_id = self._get_account_id_for_platform(pf_task.platform)
                if not account_id:
                    pf_task.status = PlatformPublishStatus.FAILED
                    pf_task.error_message = f"平台 {pf_task.platform} 无有效账号"
                    pf_task.completed_at = datetime.now()
                    continue

                adapted, errors = self._adapt_and_validate(content, pf_task.platform)
                if adapted is None or errors:
                    pf_task.status = PlatformPublishStatus.FAILED
                    pf_task.error_message = "; ".join(errors) if errors else "内容适配失败"
                    pf_task.completed_at = datetime.now()
                    continue

                pf_task.adapted_content = adapted.model_dump()
                platform_tasks_data.append((pf_task.id, pf_task.platform, adapted, account_id))

        max_workers = min(
            self._config.scheduler.max_concurrent_publishes,
            max(1, len(platform_tasks_data)),
        )

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {}
            for pf_task_id, platform, adapted, account_id in platform_tasks_data:
                future = executor.submit(
                    self._publish_single_platform,
                    pf_task_id,
                    platform,
                    adapted,
                    account_id,
                )
                future_map[future] = (pf_task_id, platform)

            for future in as_completed(future_map):
                pf_task_id, platform = future_map[future]
                try:
                    result = future.result()
                    self._handle_publish_result(pf_task_id, platform, result, task_id)
                except Exception as e:
                    logger.exception("平台发布异常: %s", platform)
                    self._handle_publish_result(
                        pf_task_id,
                        platform,
                        PublishResult.fail(
                            error_code="EXCEPTION",
                            error_message=str(e),
                        ),
                        task_id,
                    )

        self._finalize_task_status(task_id)
        return True

    def _handle_publish_result(
        self,
        pf_task_id: int,
        platform: str,
        result: PublishResult,
        publish_task_id: int,
    ) -> None:
        """处理单个平台的发布结果."""
        with get_session() as session:
            pf_task = session.get(PlatformPublishTask, pf_task_id)
            if pf_task is None:
                return

            pf_task.completed_at = datetime.now()
            pf_task.response_data = result.response_data

            if result.success:
                pf_task.status = PlatformPublishStatus.SUCCESS
                pf_task.platform_content_id = result.platform_content_id
                pf_task.platform_url = result.platform_url
                logger.info(
                    "平台发布成功: task_id=%s platform=%s content_id=%s",
                    publish_task_id,
                    platform,
                    result.platform_content_id,
                )
            else:
                pf_task.error_code = result.error_code
                pf_task.error_message = result.error_message
                pf_task.retry_count += 1

                retry_after = None
                if result.response_data and "retry_after" in result.response_data:
                    retry_after = result.response_data["retry_after"]

                backoff = self._backoff.calculate(
                    attempt=pf_task.retry_count,
                    error_code=result.error_code,
                    retry_after_hint=retry_after,
                )

                if backoff.should_retry and pf_task.retry_count < pf_task.max_retries:
                    pf_task.status = PlatformPublishStatus.RETRYING
                    pf_task.next_retry_at = backoff.next_retry_at
                    logger.warning(
                        "平台发布失败，将重试: task_id=%s platform=%s attempt=%s delay=%.1fs error=%s",
                        publish_task_id,
                        platform,
                        pf_task.retry_count,
                        backoff.delay_seconds,
                        result.error_message,
                    )
                else:
                    pf_task.status = PlatformPublishStatus.FAILED
                    logger.error(
                        "平台发布最终失败: task_id=%s platform=%s attempts=%s error=%s",
                        publish_task_id,
                        platform,
                        pf_task.retry_count,
                        result.error_message,
                    )

    def _finalize_task_status(self, task_id: int) -> None:
        """根据各平台发布结果汇总发布任务状态."""
        with get_session() as session:
            task = session.get(PublishTask, task_id)
            if task is None:
                return

            statuses = [pf.status for pf in task.platform_tasks]

            if not statuses:
                task.status = PublishStatus.FAILED
                task.error_message = "没有可发布的平台"
            elif all(s == PlatformPublishStatus.SUCCESS for s in statuses):
                task.status = PublishStatus.SUCCESS
                task.completed_at = datetime.now()
            elif any(s == PlatformPublishStatus.RETRYING for s in statuses):
                task.status = PublishStatus.RETRYING
            elif all(
                s in (PlatformPublishStatus.SUCCESS, PlatformPublishStatus.FAILED)
                for s in statuses
            ):
                if any(s == PlatformPublishStatus.FAILED for s in statuses):
                    task.status = PublishStatus.PARTIAL
                else:
                    task.status = PublishStatus.FAILED
                task.completed_at = datetime.now()

            if task.status in (PublishStatus.SUCCESS, PublishStatus.PARTIAL):
                content = session.get(Content, task.content_id)
                if content:
                    content.status = ContentStatus.PUBLISHED
                    content.published_at = content.published_at or datetime.now()

    def retry_failed_platforms(self, task_id: int) -> int:
        """补发发布任务中失败的平台.

        Returns:
            触发补发的平台数量
        """
        count = 0
        with get_session() as session:
            task = session.get(PublishTask, task_id)
            if task is None:
                return 0

            for pf_task in task.platform_tasks:
                if pf_task.status in (
                    PlatformPublishStatus.FAILED,
                    PlatformPublishStatus.RETRYING,
                ):
                    pf_task.status = PlatformPublishStatus.PENDING
                    pf_task.retry_count = 0
                    pf_task.error_message = None
                    pf_task.error_code = None
                    pf_task.next_retry_at = None
                    count += 1

            if count > 0:
                task.status = PublishStatus.RETRYING

        if count > 0:
            self.execute_publish_task(task_id)

        return count

    def get_publish_status(self, task_id: int) -> Optional[Dict[str, Any]]:
        """获取发布任务状态."""
        with get_session() as session:
            task = session.get(PublishTask, task_id)
            if task is None:
                return None
            return {
                "id": task.id,
                "content_id": task.content_id,
                "status": task.status.value,
                "retry_count": task.retry_count,
                "scheduled_at": task.scheduled_at,
                "started_at": task.started_at,
                "completed_at": task.completed_at,
                "error_message": task.error_message,
                "platforms": [
                    {
                        "platform": pf.platform,
                        "status": pf.status.value,
                        "retry_count": pf.retry_count,
                        "platform_content_id": pf.platform_content_id,
                        "platform_url": pf.platform_url,
                        "error_message": pf.error_message,
                        "started_at": pf.started_at,
                        "completed_at": pf.completed_at,
                    }
                    for pf in task.platform_tasks
                ],
            }

    def get_due_retry_tasks(self) -> List[int]:
        """获取所有到了重试时间的平台任务 ID."""
        with get_session() as session:
            now = datetime.now()
            pf_tasks = (
                session.query(PlatformPublishTask)
                .filter(
                    PlatformPublishTask.status == PlatformPublishStatus.RETRYING,
                    PlatformPublishTask.next_retry_at <= now,
                )
                .all()
            )
            task_ids = list({pf.publish_task_id for pf in pf_tasks})
            for pf in pf_tasks:
                pf.status = PlatformPublishStatus.PENDING
            return task_ids
