"""调度器运行时 - 轮询排期、触发发布、处理重试."""
from __future__ import annotations

import logging
import signal
import threading
import time
from datetime import datetime
from typing import Optional

from ..config import get_config
from ..publisher.orchestrator import PublishOrchestrator
from .schedule_service import ScheduleService

logger = logging.getLogger(__name__)


class SchedulerRunner:
    """调度器运行时.

    主循环职责:
    1. 轮询到期的排期任务，创建发布任务并执行
    2. 检查到期的重试任务，重新触发发布
    3. 控制并发数，避免过载
    4. 优雅停止
    """

    def __init__(self) -> None:
        self._config = get_config()
        self._schedule_service = ScheduleService()
        self._orchestrator = PublishOrchestrator()
        self._running = False
        self._stop_event = threading.Event()
        self._active_tasks: set[int] = set()
        self._lock = threading.Lock()

    def start(self, run_once: bool = False) -> None:
        """启动调度器.

        Args:
            run_once: 只执行一次轮询（用于测试/调试）
        """
        if self._running:
            logger.warning("调度器已在运行")
            return

        self._running = True
        self._stop_event.clear()
        logger.info(
            "调度器启动 | 轮询间隔=%ss | 最大并发=%s",
            self._config.scheduler.poll_interval_seconds,
            self._config.scheduler.max_concurrent_publishes,
        )

        def _signal_handler(signum, frame):
            logger.info("收到停止信号，正在优雅关闭...")
            self.stop()

        try:
            signal.signal(signal.SIGINT, _signal_handler)
            signal.signal(signal.SIGTERM, _signal_handler)
        except (ValueError, OSError):
            pass

        try:
            while self._running:
                try:
                    self._run_once()
                except Exception:
                    logger.exception("调度器轮询异常")

                if run_once:
                    break

                self._stop_event.wait(self._config.scheduler.poll_interval_seconds)
        finally:
            self._running = False
            logger.info("调度器已停止")

    def stop(self) -> None:
        """优雅停止调度器."""
        self._running = False
        self._stop_event.set()

    def _run_once(self) -> None:
        """执行一次轮询."""
        self._process_due_schedules()
        self._process_due_retries()

    def _process_due_schedules(self) -> None:
        """处理所有到期的排期."""
        schedules = self._schedule_service.get_due_schedules()
        if not schedules:
            return

        logger.info("发现 %s 个到期排期", len(schedules))

        for schedule in schedules:
            if self._stop_event.is_set():
                break
            if len(self._active_tasks) >= self._config.scheduler.max_concurrent_publishes:
                logger.debug("已达到最大并发数，等待下一轮")
                break

            try:
                platforms = schedule.platforms or []
                if not platforms:
                    logger.warning("排期 %s 没有指定平台，跳过", schedule.id)
                    self._schedule_service.mark_executed(schedule.id)
                    continue

                task = self._orchestrator.create_publish_task(
                    content_id=schedule.content_id,
                    platforms=list(platforms),
                    scheduled_at=datetime.now(),
                    schedule_id=schedule.id,
                )

                if task is None:
                    logger.error("创建发布任务失败: schedule_id=%s", schedule.id)
                    continue

                self._schedule_service.mark_executed(schedule.id)

                with self._lock:
                    self._active_tasks.add(task.id)

                self._spawn_publish(task.id)

            except Exception:
                logger.exception("处理排期异常: schedule_id=%s", schedule.id)

    def _process_due_retries(self) -> None:
        """处理所有到期的重试任务."""
        retry_task_ids = self._orchestrator.get_due_retry_tasks()
        if not retry_task_ids:
            return

        logger.info("发现 %s 个到期重试任务", len(retry_task_ids))

        for task_id in retry_task_ids:
            if self._stop_event.is_set():
                break
            if len(self._active_tasks) >= self._config.scheduler.max_concurrent_publishes:
                break
            if task_id in self._active_tasks:
                continue

            with self._lock:
                self._active_tasks.add(task_id)

            self._spawn_publish(task_id)

    def _spawn_publish(self, task_id: int) -> None:
        """在新线程中执行发布任务."""

        def _worker():
            try:
                logger.info("开始执行发布任务: %s", task_id)
                self._orchestrator.execute_publish_task(task_id)
                status = self._orchestrator.get_publish_status(task_id)
                if status:
                    logger.info(
                        "发布任务完成: task_id=%s status=%s",
                        task_id,
                        status["status"],
                    )
            except Exception:
                logger.exception("发布任务异常: task_id=%s", task_id)
            finally:
                with self._lock:
                    self._active_tasks.discard(task_id)

        thread = threading.Thread(target=_worker, daemon=True, name=f"publish-{task_id}")
        thread.start()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def active_task_count(self) -> int:
        with self._lock:
            return len(self._active_tasks)
