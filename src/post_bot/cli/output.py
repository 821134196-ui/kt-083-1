"""CLI 输出工具 - 使用 Rich 美化终端输出（兼容 Windows GBK 编码）."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()


def print_info(msg: str) -> None:
    console.print(f"[blue][i][/blue] {msg}")


def print_success(msg: str) -> None:
    console.print(f"[green]+[/green] {msg}")


def print_warning(msg: str) -> None:
    console.print(f"[yellow]![/yellow] {msg}")


def print_error(msg: str) -> None:
    console.print(f"[red]x[/red] {msg}")


def print_table(
    title: str,
    headers: List[str],
    rows: List[List[Any]],
    caption: Optional[str] = None,
) -> None:
    table = Table(title=title, caption=caption, show_lines=False)
    for h in headers:
        table.add_column(h, style="cyan", no_wrap=False)
    for row in rows:
        table.add_row(*[str(c) for c in row])
    console.print(table)


def print_kv(title: str, data: Dict[str, Any]) -> None:
    lines = []
    for k, v in data.items():
        lines.append(f"[bold]{k}[/bold]: {v}")
    content = "\n".join(lines)
    console.print(Panel(Text.from_markup(content), title=title, border_style="blue"))


def print_platform_status(statuses: List[Dict[str, Any]]) -> None:
    if not statuses:
        print_info("暂无平台发布数据")
        return

    rows = []
    for s in statuses:
        status_style = {
            "success": "[green]成功[/green]",
            "failed": "[red]失败[/red]",
            "pending": "[yellow]待发布[/yellow]",
            "publishing": "[blue]发布中[/blue]",
            "retrying": "[magenta]重试中[/magenta]",
            "skipped": "[dim]跳过[/dim]",
        }.get(s.get("status", ""), s.get("status", ""))
        rows.append([
            s.get("platform", ""),
            status_style,
            str(s.get("retry_count", 0)),
            s.get("platform_content_id") or "-",
            s.get("error_message") or "-",
        ])

    print_table(
        "平台发布状态",
        ["平台", "状态", "重试次数", "平台内容ID", "错误信息"],
        rows,
    )
