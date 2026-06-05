"""Post Bot CLI 主入口."""
from __future__ import annotations

import logging
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import click
from dateutil import parser as date_parser

from .. import __version__
from ..analytics.service import AnalyticsService
from ..auth.token_service import TokenService
from ..config import get_config, reload_config
from ..config.loader import ConfigLoader
from ..content.dto import ContentCreate, ContentUpdate, PlatformAdaptation
from ..content.service import ContentService
from ..models.database import init_db, reset_db
from ..platforms import get_global_registry
from ..publisher.orchestrator import PublishOrchestrator
from ..scheduler.runner import SchedulerRunner
from ..scheduler.schedule_service import ScheduleService
from ..validator.service import ContentValidator
from .output import (
    console,
    print_error,
    print_info,
    print_kv,
    print_platform_status,
    print_success,
    print_table,
    print_warning,
)


def _setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


@click.group(help="Post Bot - 多平台内容定时发布与分发机器人")
@click.version_option(version=__version__, prog_name="post-bot")
@click.option("--config", "-c", "config_path", type=click.Path(path_type=Path), help="配置文件路径")
@click.option("--log-level", default="INFO", help="日志级别 (DEBUG/INFO/WARNING/ERROR)")
@click.pass_context
def cli(ctx: click.Context, config_path: Optional[Path], log_level: str) -> None:
    _setup_logging(log_level)
    if config_path:
        ctx.obj = {"config": reload_config(config_path)}
    else:
        ctx.obj = {"config": get_config(config_path)}


# ============== init ==============

@cli.command(help="初始化 Post Bot 环境（创建配置、数据库）")
@click.option("--force", "-f", is_flag=True, help="覆盖已有配置")
def init(force: bool) -> None:
    config = get_config()
    example_config = Path("post_bot.example.yaml")
    target_config = Path("post_bot.yaml")

    if example_config.exists() and (not target_config.exists() or force):
        shutil.copy(example_config, target_config)
        print_success(f"已创建配置文件: {target_config}")
    elif target_config.exists() and not force:
        print_warning(f"配置文件已存在: {target_config}（使用 --force 覆盖）")

    config.ensure_directories()
    init_db()
    print_success(f"数据目录: {config.data_dir.resolve()}")
    print_success(f"数据库: {config.database.url}")
    print_success("初始化完成！")


# ============== add ==============

@cli.command(help="添加内容草稿")
@click.option("--title", "-t", required=True, help="内容标题")
@click.option("--content", "-b", required=True, help="内容正文")
@click.option("--summary", "-s", default=None, help="内容摘要")
@click.option("--tag", multiple=True, help="标签（可重复）")
@click.option("--platform", multiple=True, help="目标平台（可重复）")
@click.option("--from-file", "-f", "file_path", type=click.Path(exists=True, path_type=Path), help="从文件读取内容")
def add(title: str, content: str, summary: Optional[str], tag: tuple, platform: tuple, file_path: Optional[Path]) -> None:
    if file_path:
        content = file_path.read_text(encoding="utf-8")

    service = ContentService()
    adaptations = {}
    for p in platform:
        adaptations[p] = PlatformAdaptation()

    data = ContentCreate(
        title=title,
        content=content,
        summary=summary,
        tags=list(tag),
        platform_adaptations=adaptations,
    )
    result = service.create_content(data)
    print_success(f"已创建内容草稿 ID={result.id}")
    print_kv("内容信息", {
        "标题": result.title,
        "状态": result.status,
        "标签": ", ".join(result.tags) if result.tags else "-",
        "字数": len(result.content),
        "创建时间": result.created_at.strftime("%Y-%m-%d %H:%M:%S"),
    })


# ============== list ==============

@cli.command(name="list", help="列出内容")
@click.option("--status", "-s", default=None, help="按状态过滤 (draft/ready/scheduled/published/archived)")
@click.option("--keyword", "-k", default=None, help="关键词搜索")
@click.option("--limit", "-n", default=20, help="显示数量")
def list_contents(status: Optional[str], keyword: Optional[str], limit: int) -> None:
    service = ContentService()
    contents = service.list_contents(status=status, keyword=keyword, limit=limit)
    if not contents:
        print_info("没有内容")
        return

    rows = []
    for c in contents:
        preview = c.content[:50].replace("\n", " ")
        if len(c.content) > 50:
            preview += "..."
        rows.append([
            str(c.id),
            c.status,
            c.title,
            preview,
            c.updated_at.strftime("%Y-%m-%d %H:%M"),
        ])
    print_table("内容列表", ["ID", "状态", "标题", "预览", "更新时间"], rows)


# ============== show ==============

@cli.command(help="查看内容详情")
@click.argument("content_id", type=int)
def show(content_id: int) -> None:
    service = ContentService()
    content = service.get_content(content_id)
    if content is None:
        print_error(f"内容不存在: {content_id}")
        sys.exit(1)

    print_kv("内容详情", {
        "ID": content.id,
        "标题": content.title,
        "状态": content.status,
        "摘要": content.summary or "-",
        "标签": ", ".join(content.tags) if content.tags else "-",
        "素材数": len(content.materials),
        "创建时间": content.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "更新时间": content.updated_at.strftime("%Y-%m-%d %H:%M:%S"),
        "发布时间": content.published_at.strftime("%Y-%m-%d %H:%M:%S") if content.published_at else "-",
    })

    console.print("\n[bold]正文:[/bold]")
    console.print(content.content)

    if content.platform_adaptations:
        console.print("\n[bold]平台适配:[/bold]")
        for platform, adaptation in content.platform_adaptations.items():
            console.print(f"  [cyan]{platform}[/cyan]: {adaptation}")


# ============== edit ==============

@cli.command(help="编辑内容")
@click.argument("content_id", type=int)
@click.option("--title", "-t", default=None, help="新标题")
@click.option("--content", "-b", default=None, help="新正文")
@click.option("--status", "-s", default=None, help="新状态")
def edit(content_id: int, title: Optional[str], content: Optional[str], status: Optional[str]) -> None:
    service = ContentService()
    update = ContentUpdate(title=title, content=content, status=status)
    result = service.update_content(content_id, update)
    if result is None:
        print_error(f"内容不存在: {content_id}")
        sys.exit(1)
    print_success(f"已更新内容 ID={content_id}")


# ============== delete ==============

@cli.command(help="删除内容")
@click.argument("content_id", type=int)
@click.option("--yes", "-y", is_flag=True, help="跳过确认")
def delete(content_id: int, yes: bool) -> None:
    if not yes:
        if not click.confirm(f"确定删除内容 {content_id} 吗？"):
            return
    service = ContentService()
    if service.delete_content(content_id):
        print_success(f"已删除内容 ID={content_id}")
    else:
        print_error(f"内容不存在: {content_id}")


# ============== validate ==============

@cli.command(help="校验内容")
@click.argument("content_id", type=int)
@click.option("--platform", "-p", multiple=True, help="目标平台（可重复）")
def validate(content_id: int, platform: tuple) -> None:
    service = ContentService()
    validator = ContentValidator()
    content = service.get_content(content_id)
    if content is None:
        print_error(f"内容不存在: {content_id}")
        sys.exit(1)

    platforms = list(platform) or get_global_registry().list_platforms()
    all_valid = True

    for pf in platforms:
        result = validator.validate_content(
            content=content.content,
            title=content.title,
            platform=pf,
            media_files=[{"path": m.file_path, "type": m.type} for m in content.materials],
        )
        console.print(f"\n[bold]平台: [cyan]{pf}[/cyan][/bold]")
        if result.is_valid:
            print_success("校验通过")
        else:
            all_valid = False
            for issue in result.issues:
                level_icon = {"error": "✗", "warning": "⚠", "info": "ℹ"}.get(issue.level, "•")
                level_color = {"error": "red", "warning": "yellow", "info": "blue"}.get(issue.level, "white")
                console.print(f"  [{level_color}]{level_icon}[/{level_color}] [{level_color}]{issue.level}[/{level_color}] {issue.message}")

    sys.exit(0 if all_valid else 1)


# ============== schedule ==============

@cli.command(help="排期发布内容")
@click.argument("content_id", type=int)
@click.option("--platform", "-p", multiple=True, required=True, help="目标平台（可重复）")
@click.option("--time", "-t", "publish_time", required=True, help="发布时间 (如: '2026-06-06 09:00' 或 'now')")
@click.option("--type", "schedule_type", default="once", help="排期类型 (once/daily/weekly/monthly)")
@click.option("--priority", default=0, help="优先级（数字越大越优先）")
def schedule(content_id: int, platform: tuple, publish_time: str, schedule_type: str, priority: int) -> None:
    service = ContentService()
    if service.get_content(content_id) is None:
        print_error(f"内容不存在: {content_id}")
        sys.exit(1)

    if publish_time.lower() == "now":
        scheduled_at = datetime.now()
    else:
        try:
            scheduled_at = date_parser.parse(publish_time)
        except (ValueError, OverflowError):
            print_error(f"无法解析时间: {publish_time}")
            sys.exit(1)

    registry = get_global_registry()
    invalid_platforms = [p for p in platform if not registry.has(p)]
    if invalid_platforms:
        print_error(f"未注册的平台: {', '.join(invalid_platforms)}")
        print_info(f"已注册平台: {', '.join(registry.list_platforms())}")
        sys.exit(1)

    schedule_svc = ScheduleService()
    result = schedule_svc.create_schedule(
        content_id=content_id,
        platforms=list(platform),
        scheduled_at=scheduled_at,
        schedule_type=schedule_type,
        priority=priority,
    )
    print_success(f"已创建排期 ID={result.id}")
    print_kv("排期信息", {
        "内容ID": result.content_id,
        "类型": result.schedule_type.value,
        "平台": ", ".join(result.platforms),
        "发布时间": result.scheduled_at.strftime("%Y-%m-%d %H:%M:%S"),
        "优先级": result.priority,
    })


# ============== schedules ==============

@cli.command(name="schedules", help="列出排期")
@click.option("--all", "-a", "show_all", is_flag=True, help="显示所有（包括已过期）")
def list_schedules(show_all: bool) -> None:
    service = ScheduleService()
    schedules = service.list_schedules(active_only=not show_all)
    if not schedules:
        print_info("没有排期")
        return

    rows = []
    for s in schedules:
        rows.append([
            str(s["id"]),
            str(s["content_id"]),
            s["schedule_type"],
            ", ".join(s["platforms"]),
            s["scheduled_at"].strftime("%Y-%m-%d %H:%M"),
            s["next_run_at"].strftime("%Y-%m-%d %H:%M") if s["next_run_at"] else "-",
            "✓" if s["is_active"] else "✗",
        ])
    print_table("排期列表", ["ID", "内容ID", "类型", "平台", "首次", "下次运行", "活跃"], rows)


# ============== run ==============

@cli.command(help="启动发布机器人")
@click.option("--once", is_flag=True, help="只执行一次轮询后退出")
def run(once: bool) -> None:
    config = get_config()
    init_db()
    print_info(f"Post Bot v{__version__} 启动中...")
    print_info(f"数据库: {config.database.url}")

    registry = get_global_registry()
    print_info(f"已注册平台: {', '.join(registry.list_platforms())}")

    runner = SchedulerRunner()
    try:
        runner.start(run_once=once)
    except KeyboardInterrupt:
        print_info("\n收到中断信号，正在关闭...")
        runner.stop()


# ============== publish ==============

@cli.command(help="立即发布内容（不经过排期）")
@click.argument("content_id", type=int)
@click.option("--platform", "-p", multiple=True, required=True, help="目标平台")
def publish(content_id: int, platform: tuple) -> None:
    registry = get_global_registry()
    invalid = [p for p in platform if not registry.has(p)]
    if invalid:
        print_error(f"未注册的平台: {', '.join(invalid)}")
        sys.exit(1)

    orchestrator = PublishOrchestrator()
    task = orchestrator.create_publish_task(
        content_id=content_id,
        platforms=list(platform),
        scheduled_at=datetime.now(),
    )
    if task is None:
        print_error("创建发布任务失败")
        sys.exit(1)

    print_info(f"开始发布任务 ID={task.id}...")
    orchestrator.execute_publish_task(task.id)
    status = orchestrator.get_publish_status(task.id)
    if status:
        print_kv("发布结果", {
            "任务ID": status["id"],
            "总状态": status["status"],
            "开始时间": status["started_at"].strftime("%H:%M:%S") if status["started_at"] else "-",
            "完成时间": status["completed_at"].strftime("%H:%M:%S") if status["completed_at"] else "-",
        })
        print_platform_status(status["platforms"])


# ============== retry ==============

@cli.command(help="补发失败的平台发布")
@click.argument("task_id", type=int)
def retry(task_id: int) -> None:
    orchestrator = PublishOrchestrator()
    count = orchestrator.retry_failed_platforms(task_id)
    if count > 0:
        print_success(f"已触发 {count} 个平台的补发")
        status = orchestrator.get_publish_status(task_id)
        if status:
            print_platform_status(status["platforms"])
    else:
        print_info("没有需要补发的平台")


# ============== status ==============

@cli.command(help="查看发布状态")
@click.argument("task_id", type=int, required=False)
def status(task_id: Optional[int]) -> None:
    orchestrator = PublishOrchestrator()
    schedule_svc = ScheduleService()

    if task_id:
        s = orchestrator.get_publish_status(task_id)
        if s is None:
            print_error(f"发布任务不存在: {task_id}")
            sys.exit(1)
        print_kv("发布任务", {
            "ID": s["id"],
            "内容ID": s["content_id"],
            "状态": s["status"],
            "重试": s["retry_count"],
            "排期时间": s["scheduled_at"].strftime("%Y-%m-%d %H:%M:%S"),
            "开始时间": s["started_at"].strftime("%H:%M:%S") if s["started_at"] else "-",
            "完成时间": s["completed_at"].strftime("%H:%M:%S") if s["completed_at"] else "-",
            "错误": s["error_message"] or "-",
        })
        print_platform_status(s["platforms"])
    else:
        queue = schedule_svc.get_upcoming_queue(hours=24)
        if queue:
            rows = [[
                str(q["task_id"]),
                str(q["content_id"]),
                q["scheduled_at"].strftime("%Y-%m-%d %H:%M"),
                q["status"],
            ] for q in queue]
            print_table("未来24小时发布队列", ["任务ID", "内容ID", "排期时间", "状态"], rows)
        else:
            print_info("未来24小时内没有待发布的任务")


# ============== report ==============

@cli.command(help="数据报告")
@click.option("--task", "task_id", type=int, default=None, help="指定发布任务ID")
@click.option("--platforms", "show_platforms", is_flag=True, help="显示平台对比")
@click.option("--best-time", "show_best_time", is_flag=True, help="显示最佳时段分析")
@click.option("--days", default=7, help="分析天数（默认7天）")
def report(task_id: Optional[int], show_platforms: bool, show_best_time: bool, days: int) -> None:
    analytics = AnalyticsService()

    if task_id:
        data = analytics.get_content_report(task_id)
        if data is None:
            print_error(f"发布任务不存在: {task_id}")
            sys.exit(1)

        print_kv("发布报告", {
            "任务ID": data["publish_task_id"],
            "内容ID": data["content_id"],
            "状态": data["status"],
            "发布时间": data["completed_at"].strftime("%Y-%m-%d %H:%M:%S") if data["completed_at"] else "-",
            "总阅读": data["total_views"],
            "总点赞": data["total_likes"],
            "总评论": data["total_comments"],
            "总分享": data["total_shares"],
        })

        if data["platforms"]:
            rows = []
            for p in data["platforms"]:
                rows.append([
                    p["platform"],
                    str(p["views"]),
                    str(p["likes"]),
                    str(p["comments"]),
                    str(p["shares"]),
                    f"{p['engagement_rate']}%",
                ])
            print_table("各平台数据", ["平台", "阅读", "点赞", "评论", "分享", "互动率"], rows)
        return

    if show_platforms:
        data = analytics.get_platform_comparison(days=days)
        platforms_data = data.get("platforms", {})
        if not platforms_data:
            print_info(f"最近 {days} 天没有数据")
            return

        rows = []
        for pf, stats in platforms_data.items():
            rows.append([
                pf,
                str(stats["posts"]),
                str(stats["total_views"]),
                str(stats["avg_views"]),
                str(stats["avg_likes"]),
                f"{stats['avg_engagement_rate']}%",
            ])
        print_table(f"平台对比（近 {days} 天）", [
            "平台", "发布数", "总阅读", "平均阅读", "平均点赞", "平均互动率",
        ], rows)
        return

    if show_best_time:
        data = analytics.get_best_time_analysis(days=days)
        for pf, info in data.get("platforms", {}).items():
            console.print(f"\n[bold]{pf}[/bold] （样本 {info['total_posts_analyzed']} 篇）")
            rows = []
            for h in info["best_hours"]:
                rows.append([
                    f"{h['hour']:02d}:00",
                    str(h["posts"]),
                    f"{h['avg_engagement_rate']}%",
                    str(h["avg_views"]),
                ])
            print_table("最佳发布时段", ["时段", "样本数", "平均互动率", "平均阅读"], rows)
        return

    print_info("请指定报告类型: --task / --platforms / --best-time")


# ============== token ==============

@cli.group(help="令牌管理")
def token() -> None:
    pass


@token.command("add", help="添加平台令牌")
@click.option("--platform", "-p", required=True, help="平台名称")
@click.option("--account", "-a", required=True, help="账号ID")
@click.option("--access", required=True, help="Access Token")
@click.option("--refresh", default=None, help="Refresh Token")
@click.option("--name", default=None, help="账号名称")
@click.option("--expires-in", type=int, default=None, help="有效期（秒）")
def token_add(platform: str, account: str, access: str, refresh: Optional[str], name: Optional[str], expires_in: Optional[int]) -> None:
    from datetime import timedelta
    expires_at = None
    if expires_in:
        expires_at = datetime.now() + timedelta(seconds=expires_in)

    service = TokenService()
    service.store_token(
        platform=platform,
        account_id=account,
        access_token=access,
        refresh_token=refresh,
        expires_at=expires_at,
        account_name=name,
    )
    print_success(f"已添加令牌: {platform}/{account}")


@token.command("list", help="列出令牌")
@click.option("--platform", "-p", default=None, help="按平台过滤")
def token_list(platform: Optional[str]) -> None:
    service = TokenService()
    tokens = service.list_tokens(platform=platform)
    if not tokens:
        print_info("没有令牌")
        return

    rows = []
    for t in tokens:
        rows.append([
            str(t["id"]),
            t["platform"],
            t["account_name"] or t["account_id"],
            t["status"],
            t["expires_at"].strftime("%Y-%m-%d %H:%M") if t["expires_at"] else "-",
            t["last_refreshed_at"].strftime("%Y-%m-%d %H:%M") if t["last_refreshed_at"] else "-",
        ])
    print_table("令牌列表", ["ID", "平台", "账号", "状态", "过期时间", "刷新时间"], rows)


@token.command("revoke", help="吊销令牌")
@click.option("--platform", "-p", required=True, help="平台名称")
@click.option("--account", "-a", required=True, help="账号ID")
def token_revoke(platform: str, account: str) -> None:
    service = TokenService()
    if service.revoke_token(platform, account):
        print_success(f"已吊销令牌: {platform}/{account}")
    else:
        print_error("令牌不存在")


# ============== platforms ==============

@cli.command(name="platforms", help="列出已注册的平台")
def list_platforms() -> None:
    registry = get_global_registry()
    platforms = registry.list_platform_info()
    if not platforms:
        print_warning("没有已注册的平台")
        return

    rows = []
    for p in platforms:
        rows.append([
            p.name,
            p.display_name,
            str(p.max_content_length),
            str(p.max_title_length),
            str(p.max_tags),
            str(p.max_media_count),
            ", ".join(p.supported_media_types),
        ])
    print_table("已注册平台", [
        "标识", "名称", "正文字数", "标题字数", "标签数", "媒体数", "媒体类型",
    ], rows)


# ============== suggest ==============

@cli.command(help="建议最佳发布时间")
@click.option("--platform", "-p", default=None, help="指定平台")
def suggest(platform: Optional[str]) -> None:
    service = ScheduleService()
    suggestions = service.suggest_best_times(platform=platform)
    rows = []
    for s in suggestions:
        rows.append([
            s["time"].strftime("%Y-%m-%d %H:%M"),
            str(s["score"]),
            s["reason"],
        ])
    print_table(f"建议发布时间（{platform or '综合'}）", ["时间", "推荐度", "原因"], rows)


# ============== reset ==============

@cli.command(help="重置数据库（危险操作！）")
@click.option("--yes", "-y", is_flag=True, help="确认重置")
def reset(yes: bool) -> None:
    if not yes:
        print_warning("此操作将删除所有数据！")
        if not click.confirm("确定要重置数据库吗？"):
            return
    reset_db()
    print_success("数据库已重置")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
