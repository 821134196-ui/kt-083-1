"""数据分析服务 - 数据回流、效果对比、最佳时段分析."""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..auth.token_service import TokenService
from ..config import get_config
from ..models.database import get_session
from ..models.entities import ContentAnalytics, PlatformPublishTask, PublishTask
from ..models.enums import PlatformPublishStatus
from ..platforms.registry import get_global_registry

logger = logging.getLogger(__name__)


class AnalyticsService:
    """数据分析服务."""

    def __init__(self) -> None:
        self._config = get_config()
        self._registry = get_global_registry()
        self._token_service = TokenService()

    def fetch_analytics_for_task(self, publish_task_id: int) -> int:
        """为发布任务抓取所有成功发布平台的数据.

        Returns:
            成功抓取的平台数量
        """
        count = 0
        with get_session() as session:
            task = session.get(PublishTask, publish_task_id)
            if task is None:
                return 0

            for pf_task in task.platform_tasks:
                if (
                    pf_task.status != PlatformPublishStatus.SUCCESS
                    or not pf_task.platform_content_id
                ):
                    continue

                data = self._fetch_single_platform(pf_task)
                if data:
                    count += 1
                    analytics = ContentAnalytics(
                        publish_task_id=publish_task_id,
                        platform=pf_task.platform,
                        platform_content_id=pf_task.platform_content_id,
                        views=data.views,
                        likes=data.likes,
                        comments=data.comments,
                        shares=data.shares,
                        collects=data.collects,
                        engagement_rate=data.engagement_rate,
                        extra_metrics=data.extra_metrics,
                    )
                    session.add(analytics)

        logger.info("抓取发布任务 %s 的 %s 个平台数据", publish_task_id, count)
        return count

    def _fetch_single_platform(
        self, pf_task: PlatformPublishTask
    ) -> Optional[Any]:
        """从单个平台抓取数据."""
        adapter = self._registry.get(pf_task.platform)
        if adapter is None:
            return None

        account_id = self._get_account_id(pf_task.platform)
        if not account_id:
            return None

        token = self._token_service.get_access_token(pf_task.platform, account_id)
        if token is None:
            return None

        try:
            return adapter.fetch_analytics(
                platform_content_id=pf_task.platform_content_id,
                token=token,
                account_id=account_id,
            )
        except Exception:
            logger.exception(
                "抓取平台数据失败: platform=%s content_id=%s",
                pf_task.platform,
                pf_task.platform_content_id,
            )
            return None

    def _get_account_id(self, platform: str) -> Optional[str]:
        tokens = self._token_service.list_tokens(platform=platform)
        active = [t for t in tokens if t["status"] == "active"]
        return active[0]["account_id"] if active else None

    def fetch_pending_analytics(self, max_tasks: int = 50) -> int:
        """批量抓取待分析的发布数据.

        抓取最近 N 天内成功发布但还没有最新数据的内容。
        """
        retention = timedelta(days=self._config.analytics.data_retention_days)
        cutoff = datetime.now() - retention
        total = 0

        with get_session() as session:
            tasks = (
                session.query(PublishTask)
                .filter(
                    PublishTask.completed_at >= cutoff,
                    PublishTask.completed_at.isnot(None),
                )
                .order_by(PublishTask.completed_at.desc())
                .limit(max_tasks)
                .all()
            )

        for task in tasks:
            total += self.fetch_analytics_for_task(task.id)

        return total

    def get_content_report(
        self,
        publish_task_id: int,
    ) -> Optional[Dict[str, Any]]:
        """获取单个发布任务的数据报告."""
        with get_session() as session:
            task = session.get(PublishTask, publish_task_id)
            if task is None:
                return None

            latest_data = {}
            for analytics in task.analytics:
                key = analytics.platform
                if key not in latest_data or analytics.fetched_at > latest_data[key].fetched_at:
                    latest_data[key] = analytics

            platforms_report = []
            total_views = 0
            total_likes = 0
            total_comments = 0
            total_shares = 0

            for platform, data in latest_data.items():
                platforms_report.append({
                    "platform": platform,
                    "platform_content_id": data.platform_content_id,
                    "views": data.views,
                    "likes": data.likes,
                    "comments": data.comments,
                    "shares": data.shares,
                    "collects": data.collects,
                    "engagement_rate": round(data.engagement_rate * 100, 2),
                    "fetched_at": data.fetched_at,
                })
                total_views += data.views
                total_likes += data.likes
                total_comments += data.comments
                total_shares += data.shares

            return {
                "publish_task_id": task.id,
                "content_id": task.content_id,
                "status": task.status.value,
                "completed_at": task.completed_at,
                "total_views": total_views,
                "total_likes": total_likes,
                "total_comments": total_comments,
                "total_shares": total_shares,
                "platforms": platforms_report,
            }

    def get_platform_comparison(
        self,
        days: int = 7,
    ) -> Dict[str, Any]:
        """平台效果对比报告."""
        cutoff = datetime.now() - timedelta(days=days)

        with get_session() as session:
            analytics_list = (
                session.query(ContentAnalytics)
                .filter(ContentAnalytics.created_at >= cutoff)
                .all()
            )

        platform_stats = defaultdict(lambda: {
            "posts": 0,
            "total_views": 0,
            "total_likes": 0,
            "total_comments": 0,
            "total_shares": 0,
            "avg_engagement": 0.0,
            "engagement_sum": 0.0,
        })

        for data in analytics_list:
            stats = platform_stats[data.platform]
            stats["posts"] += 1
            stats["total_views"] += data.views
            stats["total_likes"] += data.likes
            stats["total_comments"] += data.comments
            stats["total_shares"] += data.shares
            stats["engagement_sum"] += data.engagement_rate

        result = {}
        for platform, stats in platform_stats.items():
            posts = max(1, stats["posts"])
            result[platform] = {
                "posts": stats["posts"],
                "total_views": stats["total_views"],
                "avg_views": stats["total_views"] // posts,
                "total_likes": stats["total_likes"],
                "avg_likes": stats["total_likes"] // posts,
                "total_comments": stats["total_comments"],
                "avg_comments": stats["total_comments"] // posts,
                "total_shares": stats["total_shares"],
                "avg_engagement_rate": round(stats["engagement_sum"] / posts * 100, 2),
            }

        return {"period_days": days, "platforms": result}

    def get_best_time_analysis(
        self,
        days: int = 30,
    ) -> Dict[str, Any]:
        """最佳发布时段分析.

        按小时统计各平台的平均互动率，找出最佳时段。
        """
        cutoff = datetime.now() - timedelta(days=days)

        with get_session() as session:
            query = (
                session.query(
                    ContentAnalytics,
                    PlatformPublishTask,
                    PublishTask,
                )
                .join(
                    PlatformPublishTask,
                    ContentAnalytics.platform_content_id
                    == PlatformPublishTask.platform_content_id,
                )
                .join(
                    PublishTask,
                    PlatformPublishTask.publish_task_id == PublishTask.id,
                )
                .filter(PublishTask.completed_at >= cutoff)
                .all()
            )

        hour_stats = defaultdict(lambda: defaultdict(lambda: {
            "count": 0,
            "engagement_sum": 0.0,
            "views_sum": 0,
        }))

        for analytics, pf_task, pub_task in query:
            if not pub_task.completed_at:
                continue
            hour = pub_task.completed_at.hour
            platform = analytics.platform
            stats = hour_stats[platform][hour]
            stats["count"] += 1
            stats["engagement_sum"] += analytics.engagement_rate
            stats["views_sum"] += analytics.views

        result = {}
        for platform, hours in hour_stats.items():
            best_hours = []
            for hour, stats in hours.items():
                count = max(1, stats["count"])
                best_hours.append({
                    "hour": hour,
                    "posts": stats["count"],
                    "avg_engagement_rate": round(stats["engagement_sum"] / count * 100, 2),
                    "avg_views": stats["views_sum"] // count,
                })
            best_hours.sort(key=lambda x: x["avg_engagement_rate"], reverse=True)
            result[platform] = {
                "best_hours": best_hours[:5],
                "total_posts_analyzed": sum(h["posts"] for h in best_hours),
            }

        return {"analysis_period_days": days, "platforms": result}

    def cleanup_old_data(self) -> int:
        """清理过期的分析数据.

        Returns:
            删除的记录数
        """
        retention = timedelta(days=self._config.analytics.data_retention_days)
        cutoff = datetime.now() - retention
        count = 0

        with get_session() as session:
            old_records = (
                session.query(ContentAnalytics)
                .filter(ContentAnalytics.created_at < cutoff)
                .all()
            )
            count = len(old_records)
            for record in old_records:
                session.delete(record)

        if count:
            logger.info("清理了 %s 条过期分析数据", count)
        return count
