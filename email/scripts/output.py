from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .core.message import fmt_date
from .models import ActionResult, ErrorPayload, FolderInfo, MessageDetail, MessageSummary

console = Console()
err_console = Console(stderr=True)


class OutputFormat(StrEnum):
    text = "text"
    json = "json"


def _dump(data: Any) -> str:
    if isinstance(data, BaseModel):
        return data.model_dump_json(by_alias=True, indent=2)
    if isinstance(data, list):
        return json.dumps(
            [
                item.model_dump(by_alias=True, mode="json") if isinstance(item, BaseModel) else item
                for item in data
            ],
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)


def render(data: Any, fmt: OutputFormat = OutputFormat.text, **context: Any) -> None:
    if fmt == OutputFormat.json:
        console.print(_dump(data))
        return

    if isinstance(data, list) and all(isinstance(item, MessageSummary) for item in data):
        render_summaries(data, **context)
    elif isinstance(data, MessageDetail):
        render_message(data)
    elif isinstance(data, list) and all(isinstance(item, FolderInfo) for item in data):
        render_folders(data, counts=bool(context.get("counts")))
    elif isinstance(data, ActionResult):
        render_action(data)
    else:
        console.print(data)


def render_error(message: str, fmt: OutputFormat = OutputFormat.text) -> None:
    if fmt == OutputFormat.json:
        err_console.print(ErrorPayload(error=message).model_dump_json(indent=2))
    else:
        err_console.print(f"[bold red]Error:[/] {message}")


def fmt_size(size: int | None) -> str:
    if not size:
        return "-"
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size // 1024} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def make_list_table(title: str) -> Table:
    table = Table(title=title, box=box.ROUNDED, show_header=True, header_style="bold cyan")
    table.add_column("UID", justify="right", width=7, style="dim")
    table.add_column("", width=2)
    table.add_column("From", min_width=20, max_width=28, no_wrap=True)
    table.add_column("Subject", min_width=30, no_wrap=True)
    table.add_column("Date", width=16, style="dim", no_wrap=True)
    table.add_column("Size", justify="right", width=7, style="dim")
    return table


def render_summaries(rows: list[MessageSummary], **context: Any) -> None:
    folder = context.get("folder", "INBOX")
    total = context.get("total")
    unread = bool(context.get("unread"))
    offset = int(context.get("offset", 0))
    title = context.get("title")
    if not title:
        count = total if total is not None else len(rows)
        title = f"{folder} ({count} message{'s' if count != 1 else ''}"
        if unread:
            title += ", unread only"
        if rows:
            title += f") showing {offset + 1}-{offset + len(rows)}"
        else:
            title += ")"

    if not rows:
        console.print(f"\n[yellow]No messages in {folder}.[/]\n")
        return

    table = make_list_table(title)
    for row in rows:
        flag_style = "bold white" if not row.seen else "dim"
        table.add_row(
            str(row.uid),
            Text("*" if not row.seen else " ", style="cyan" if not row.seen else "dim"),
            Text(row.from_addr, style=flag_style, overflow="ellipsis"),
            Text(row.subject, style=flag_style, overflow="ellipsis"),
            Text(row.date, style="dim"),
            Text(fmt_size(row.size), style="dim"),
        )

    console.print()
    console.print(table)
    if total is not None:
        remaining = int(total) - offset - len(rows)
        if remaining > 0:
            console.print(f"  [dim]... {remaining} more. Use --offset {offset + len(rows)}.[/]")
    console.print()


def render_message(message: MessageDetail) -> None:
    header_grid = Table.grid(padding=(0, 2))
    header_grid.add_column(style="bold dim", no_wrap=True)
    header_grid.add_column()
    header_grid.add_row("From:", message.from_addr)
    header_grid.add_row("To:", message.to)
    if message.cc:
        header_grid.add_row("Cc:", message.cc)
    header_grid.add_row("Date:", fmt_date(message))
    header_grid.add_row("Subject:", f"[bold]{message.subject}[/]")
    if message.attachments:
        header_grid.add_row("Attachments:", "  ".join(message.attachments))
    if message.uid is not None:
        header_grid.add_row("UID:", f"{message.uid}   [dim]{' '.join(message.flags)}[/]")

    console.print()
    console.print(Panel(header_grid, title="[bold cyan]Message[/]", expand=False))
    console.print()
    console.print(message.body or "[dim](no text body)[/]")
    console.print()


def render_folders(rows: list[FolderInfo], counts: bool = False) -> None:
    table = Table(title="IMAP Folders", box=box.ROUNDED, show_header=True, header_style="bold cyan")
    table.add_column("#", justify="right", width=4, style="dim")
    table.add_column("Folder", min_width=25)
    if counts:
        table.add_column("Total", justify="right", width=7)
        table.add_column("Unread", justify="right", width=7, style="cyan")
    table.add_column("Flags", style="dim")

    for index, row in enumerate(rows, 1):
        is_noselect = "\\Noselect" in row.flags
        name = f"[dim]{row.name}[/]" if is_noselect else row.name
        flags = "  ".join(flag for flag in row.flags if flag != "\\HasNoChildren")
        cells = [str(index), name]
        if counts:
            cells.extend(
                [
                    str(row.total or "") if not is_noselect else "",
                    str(row.unread or "") if not is_noselect else "",
                ]
            )
        cells.append(flags)
        table.add_row(*cells)

    console.print()
    console.print(table)
    console.print(f"  [dim]{len(rows)} folder(s)[/]\n")


def render_action(result: ActionResult) -> None:
    if result.action == "send":
        console.print(f"\n[bold green]Message sent[/] -> {', '.join(result.recipients)}")
        if result.folder:
            console.print(f"  [dim]Saved to {result.folder}[/]")
        console.print()
        return
    if result.action == "reply":
        console.print(f"\n[bold green]Reply sent[/] -> {', '.join(result.recipients)}")
        if result.folder:
            console.print(f"  [dim]Saved to {result.folder}[/]")
        console.print()
        return

    pieces = [f"UID {result.uid}" if result.uid is not None else None, result.action]
    if result.destination:
        pieces.append(f"-> {result.destination}")
    console.print(f"[green]{' '.join(piece for piece in pieces if piece)}[/]")


def render_saved_attachments(paths: list[Path], fmt: OutputFormat) -> None:
    if fmt == OutputFormat.json:
        return
    if paths:
        console.print(f"[green]Saved {len(paths)} attachment(s):[/]")
        for path in paths:
            console.print(f"  {path}")
        console.print()
