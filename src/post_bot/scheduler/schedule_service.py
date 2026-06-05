"""排期管理服务 - 创建、管理定时/周期发布排期."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..config import get_config
from ..models.database import get_session
from ..models.entities import Schedule
from ..models.enums import ScheduleType

logger = logging.getLogger(__name__)


class ScheduleService:
    """排期管理服务."""

    def __init__(self) -> None:
        self._config = get_config()

    def create_schedule(
        self,
        content_id: int,
        platforms: List[str],
        scheduled_at: datetime,
        schedule_type: str = "once",
        cron_expression: Optional[str] = None,
        priority: int = 0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Schedule:
        """创建排期任务."""
        with get_session() as session:
            schedule = Schedule(
                content_id=content_id,
                schedule_type=ScheduleType(schedule_type),
                platforms=platforms,
                scheduled_at=scheduled_at,
                cron_expression=cron_expression,
                is_active=True,
                priority=priority,
                extra_data=metadata or {},
                next_run_at=scheduled_at,
            )
            session.add(schedule)
            session.flush()
            session.refresh(schedule)
            logger.info(
                "创建排期: id=%s content_id=%s platforms=%s scheduled_at=%s",
                schedule.id,
                content_id,
                platforms,
                scheduled_at,
            )
            return schedule

    def get_schedule(self, schedule_id: int) -> Optional[Schedule]:
        """获取排期."""
        with get_session() as session:
            return session.get(Schedule, schedule_id)

    def list_schedules(
        self,
        active_only: bool = True,
        content_id: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """列出排期."""
        with get_session() as session:
            query = session.query(Schedule)
            if active_only:
                query = query.filter(Schedule.is_active == True)
            if content_id:
                query = query.filter(Schedule.content_id == content_id)
            query = query.order_by(Schedule.next_run_at.asc().nullslast()).limit(limit)
            return [
                {
                    "id": s.id,
                    "content_id": s.content_id,
                    "schedule_type": s.schedule_type.value,
                    "platforms": s.platforms,
                    "scheduled_at": s.scheduled_at,
                    "cron_expression": s.cron_expression,
                    "is_active": s.is_active,
                    "priority": s.priority,
                    "last_run_at": s.last_run_at,
                    "next_run_at": s.next_run_at,
                    "created_at": s.created_at,
                }
                for s in query.all()
            ]

    def update_schedule(
        self,
        schedule_id: int,
        platforms: Optional[List[str]] = None,
        scheduled_at: Optional[datetime] = None,
        is_active: Optional[bool] = None,
        priority: Optional[int] = None,
    ) -> Optional[Schedule]:
        """更新排期."""
        with get_session() as session:
            schedule = session.get(Schedule, schedule_id)
            if schedule is None:
                return None
            if platforms is not None:
                schedule.platforms = platforms
            if scheduled_at is not None:
                schedule.scheduled_at = scheduled_at
                if schedule.schedule_type == ScheduleType.ONCE:
                    schedule.next_run_at = scheduled_at
            if is_active is not None:
                schedule.is_active = is_active
            if priority is not None:
                schedule.priority = priority
            session.refresh(schedule)
            return schedule

    def delete_schedule(self, schedule_id: int) -> bool:
        """删除排期."""
        with get_session() as session:
            schedule = session.get(Schedule, schedule_id)
            if schedule is None:
                return False
            session.delete(schedule)
            return True

    def get_due_schedules(self, now: Optional[datetime] = None) -> List[Schedule]:
        """获取所有到期应执行的排期."""
        now = now or datetime.now()
        with get_session() as session:
            schedules = (
                session.query(Schedule)
                .filter(
                    Schedule.is_active == True,
                    Schedule.next_run_at <= now,
                )
                .order_by(Schedule.priority.desc(), Schedule.next_run_at.asc())
                .all()
            )
            return list(schedules)

    def compute_next_run(self, schedule: Schedule) -> Optional[datetime]:
        """计算排期的下一次执行时间."""
        if schedule.schedule_type == ScheduleType.ONCE:
            return None

        now = datetime.now()

        if schedule.schedule_type == ScheduleType.DAILY:
            base = schedule.scheduled_at
            next_run = now.replace(
                hour=base.hour,
                minute=base.minute,
                second=base.second,
                microsecond=0,
            )
            if next_run <= now:
                next_run += timedelta(days=1)
            return next_run

        if schedule.schedule_type == ScheduleType.WEEKLY:
            base = schedule.scheduled_at
            weekday = base.weekday()
            days_ahead = weekday - now.weekday()
            if days_ahead <= 0:
                days_ahead += 7
            next_run = (now + timedelta(days=days_ahead)).replace(
                hour=base.hour,
                minute=base.minute,
                second=base.second,
                microsecond=0,
            )
            return next_run

        if schedule.schedule_type == ScheduleType.MONTHLY:
            base = schedule.scheduled_at
            year = now.year
            month = now.month
            try:
                next_run = datetime(
                    year, month, base.day, base.hour, base.minute, base.second
                )
            except ValueError:
                next_run = None
            if next_run is None or next_run <= now:
                month += 1
                if month > 12:
                    month = 1
                    year += 1
                try:
                    next_run = datetime(
                        year, month, base.day, base.hour, base.minute, base.second
                    )
                except ValueError:
                    next_run = datetime(year, month, 28, base.hour, base.minute, base.second)
            return next_run

        if schedule.schedule_type == ScheduleType.CRON and schedule.cron_expression:
            try:
                from croniter import croniter
                itr = croniter(schedule.cron_expression, now)
                return itr.get_next(datetime)
            except (ImportError, Exception):
                return None

        return None

    def mark_executed(self, schedule_id: int) -> None:
        """标记排期已执行，并计算下一次运行时间."""
        with get_session() as session:
            schedule = session.get(Schedule, schedule_id)
            if schedule is None:
                return

            schedule.last_run_at = datetime.now()

            if schedule.schedule_type == ScheduleType.ONCE:
                schedule.is_active = False
                schedule.next_run_at = None
            else:
                schedule.next_run_at = self.compute_next_run(schedule)
                if schedule.next_run_at is None:
                    schedule.is_active = False

    def suggest_best_times(
        self,
        platform: Optional[str] = None,
        date: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """建议最佳发布时间.

        基于:
        1. 配置中预设的最佳时段
        2. 历史数据分析（未来扩展）
        3. 平台特性
        """
        date = date or datetime.now()
        suggestions = []
        hours = self._config.scheduler.best_time_hours

        for hour in hours:
            suggested = date.replace(
                hour=hour, minute=0, second=0, microsecond=0
            )
            if suggested <= datetime.now():
                suggested += timedelta(days=1)
            suggestions.append(
                {
                    "time": suggested,
                    "hour": hour,
                    "platform": platform or "all",
                    "score": 100 - abs(hour - 12),
                    "reason": self._get_time_reason(hour, platform),
                }
            )

        suggestions.sort(key=lambda s: s["score"], reverse=True)
        return suggestions

    @staticmethod
    def _get_time_reason(hour: int, platform: Optional[str]) -> str:
        if 7 <= hour <= 9:
            return "早高峰通勤时段，用户活跃度高"
        if 11 <= hour <= 13:
            return "午休时段，用户集中刷手机"
        if 17 <= hour <= 19:
            return "晚高峰通勤时段"
        if 20 <= hour <= 22:
            return "晚间休闲时段，互动率最高"
        return "常规时段"

    def get_upcoming_queue(
        self, hours: int = 24, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """获取未来 N 小时内待发布的队列."""
        end_time = datetime.now() + timedelta(hours=hours)
        with get_session() as session:
            from ..models.entities import PublishTask
            from ..models.enums import PublishStatus

            tasks = (
                session.query(PublishTask)
                .filter(
                    PublishTask.status.in_(
                        [PublishStatus.PENDING, PublishStatus.SCHEDULED]
                    ),
                    PublishTask.scheduled_at <= end_time,
                )
                .order_by(PublishTask.scheduled_at.asc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "task_id": t.id,
                    "content_id": t.content_id,
                    "scheduled_at": t.scheduled_at,
                    "status": t.status.value,
                }
                for t in tasks
            ]
