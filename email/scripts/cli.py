from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, TypeVar

import typer

from . import __version__
from .core import service
from .core.errors import EmailError
from .output import OutputFormat, render, render_error, render_saved_attachments

app = typer.Typer(help="Read and write email via IMAP/SMTP.", no_args_is_help=True)
manage_app = typer.Typer(help="Manage messages: move, delete, flag, mark.")
app.add_typer(manage_app, name="manage")

T = TypeVar("T")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"email {__version__}")
        raise typer.Exit()


def _body_from_input(body: str | None, body_file: Path | None, html_text: str | None = None) -> str:
    if body_file:
        return body_file.read_text(encoding="utf-8")
    if body is not None:
        return body
    if html_text:
        return "This message is best viewed in an HTML-capable email client."

    typer.echo("Enter message body. Type a single '.' on a line to finish:")
    lines: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line == ".":
            break
        lines.append(line)
    return "\n".join(lines)


def _run(fmt: OutputFormat, callback: Callable[[], T]) -> T:
    try:
        return callback()
    except EmailError as exc:
        render_error(str(exc), fmt)
        raise typer.Exit(1) from exc


@app.callback()
def root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version_callback, help="Show version and exit."),
    ] = False,
) -> None:
    _ = version


@app.command("list")
def list_command(
    folder: Annotated[str | None, typer.Option("--folder", "-f", help="Mailbox folder.")] = None,
    limit: Annotated[int | None, typer.Option("--limit", "-n", help="Maximum messages.")] = None,
    offset: Annotated[int, typer.Option("--offset", "-o", help="Skip N newest messages.")] = 0,
    unread: Annotated[
        bool, typer.Option("--unread", "-u", help="Show only unread messages.")
    ] = False,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    def work() -> None:
        resolved_folder, total, rows = service.list_messages(folder, limit, offset, unread)
        render(rows, output, folder=resolved_folder, total=total, offset=offset, unread=unread)

    _run(output, work)


@app.command("read")
def read_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f", help="Mailbox folder.")] = None,
    save_dir: Annotated[
        Path | None,
        typer.Option(
            "--save-attachments", "-a", file_okay=False, help="Attachment save directory."
        ),
    ] = None,
    no_mark_read: Annotated[
        bool, typer.Option("--no-mark-read", help="Do not mark message as read.")
    ] = False,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    def work() -> None:
        message, saved = service.read_message(uid, folder, save_dir, no_mark_read)
        render(message, output)
        render_saved_attachments(saved, output)

    _run(output, work)


@app.command("send")
def send_command(
    to_addrs: Annotated[
        list[str] | None, typer.Option("--to", "-t", help="Recipient address.")
    ] = None,
    cc_addrs: Annotated[list[str] | None, typer.Option("--cc", "-c", help="CC address.")] = None,
    subject: Annotated[str, typer.Option("--subject", "-s", help="Message subject.")] = "",
    body: Annotated[str | None, typer.Option("--body", "-b", help="Message body text.")] = None,
    body_file: Annotated[
        Path | None,
        typer.Option("--body-file", "-B", exists=True, dir_okay=False, help="Read body from file."),
    ] = None,
    attach_files: Annotated[
        list[Path] | None,
        typer.Option("--attach", "-a", exists=True, dir_okay=False, help="Attachment file."),
    ] = None,
    html_file: Annotated[
        Path | None,
        typer.Option("--html-file", exists=True, dir_okay=False, help="Read HTML body from file."),
    ] = None,
    from_name: Annotated[
        str | None, typer.Option("--from-name", help="Override From display name.")
    ] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    if not to_addrs:
        render_error("At least one --to address is required.", output)
        raise typer.Exit(1)
    if not subject:
        render_error("--subject is required.", output)
        raise typer.Exit(1)

    resolved_to = list(to_addrs)
    resolved_cc = list(cc_addrs or [])

    def work() -> None:
        html_text = html_file.read_text(encoding="utf-8") if html_file else None
        body_text = _body_from_input(body, body_file, html_text)
        result = service.send_message(
            to_addrs=resolved_to,
            cc_addrs=resolved_cc,
            subject=subject,
            body_text=body_text,
            attach_files=list(attach_files or []),
            html_text=html_text,
            from_name=from_name,
        )
        render(result, output)

    _run(output, work)


@app.command("reply")
def reply_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f", help="Mailbox folder.")] = None,
    body: Annotated[str | None, typer.Option("--body", "-b", help="Reply body text.")] = None,
    body_file: Annotated[
        Path | None,
        typer.Option("--body-file", "-B", exists=True, dir_okay=False, help="Read body from file."),
    ] = None,
    reply_all: Annotated[
        bool, typer.Option("--reply-all", help="Reply to all recipients.")
    ] = False,
    extra_cc: Annotated[
        list[str] | None, typer.Option("--cc", "-c", help="Additional CC address.")
    ] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    def work() -> None:
        body_text = _body_from_input(body, body_file)
        result = service.reply_message(uid, folder, body_text, reply_all, list(extra_cc or []))
        render(result, output)

    _run(output, work)


@app.command("search")
def search_command(
    query: Annotated[list[str] | None, typer.Argument(help="Free-text body query.")] = None,
    folder: Annotated[str | None, typer.Option("--folder", "-f", help="Folder to search.")] = None,
    from_addr: Annotated[str | None, typer.Option("--from", help="Sender address or name.")] = None,
    to_addr: Annotated[str | None, typer.Option("--to", help="Recipient address or name.")] = None,
    subject: Annotated[str | None, typer.Option("--subject", help="Subject contains.")] = None,
    since: Annotated[str | None, typer.Option("--since", metavar="YYYY-MM-DD")] = None,
    before: Annotated[str | None, typer.Option("--before", metavar="YYYY-MM-DD")] = None,
    unread: Annotated[bool, typer.Option("--unread", help="Only unread messages.")] = False,
    flagged: Annotated[bool, typer.Option("--flagged", help="Only flagged messages.")] = False,
    larger: Annotated[int | None, typer.Option("--larger", metavar="KB")] = None,
    limit: Annotated[int, typer.Option("--limit", "-n", help="Maximum results.")] = 50,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    def work() -> None:
        resolved_folder, rows = service.search_messages(
            tuple(query or ()),
            folder,
            from_addr,
            to_addr,
            subject,
            since,
            before,
            unread,
            flagged,
            larger,
            limit,
        )
        summary = (
            " + ".join(
                part
                for part in (
                    f"query={' '.join(query or [])!r}" if query else "",
                    f"from={from_addr!r}" if from_addr else "",
                    f"subject={subject!r}" if subject else "",
                    "unread" if unread else "",
                    "flagged" if flagged else "",
                )
                if part
            )
            or "all"
        )
        render(
            rows,
            output,
            folder=resolved_folder,
            title=f"Search: {summary} [{len(rows)} result(s) in {resolved_folder}]",
        )

    _run(output, work)


@app.command("folders")
def folders_command(
    counts: Annotated[
        bool, typer.Option("--counts", "-c", help="Show total/unread counts.")
    ] = False,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    def work() -> None:
        render(service.list_folders(counts), output, counts=counts)

    _run(output, work)


@manage_app.command("move")
def move_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    dest_folder: Annotated[str, typer.Option("--to", "-t", help="Destination folder.")],
    src_folder: Annotated[str | None, typer.Option("--from", "-f", help="Source folder.")] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    _run(output, lambda: render(service.move_message(uid, dest_folder, src_folder), output))


@manage_app.command("delete")
def delete_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f", help="Source folder.")] = None,
    permanent: Annotated[bool, typer.Option("--permanent", help="Expunge immediately.")] = False,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    _run(output, lambda: render(service.delete_message(uid, folder, permanent), output))


@manage_app.command("flag")
def flag_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f")] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    _run(
        output,
        lambda: render(service.set_message_flag(uid, folder, b"\\Flagged", True, "flag"), output),
    )


@manage_app.command("unflag")
def unflag_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f")] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    _run(
        output,
        lambda: render(
            service.set_message_flag(uid, folder, b"\\Flagged", False, "unflag"), output
        ),
    )


@manage_app.command("mark-read")
def mark_read_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f")] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    _run(
        output,
        lambda: render(service.set_message_flag(uid, folder, b"\\Seen", True, "mark-read"), output),
    )


@manage_app.command("mark-unread")
def mark_unread_command(
    uid: Annotated[int, typer.Argument(help="Message UID.")],
    folder: Annotated[str | None, typer.Option("--folder", "-f")] = None,
    output: Annotated[OutputFormat, typer.Option("--output", "-O")] = OutputFormat.text,
) -> None:
    _run(
        output,
        lambda: render(
            service.set_message_flag(uid, folder, b"\\Seen", False, "mark-unread"), output
        ),
    )


def main() -> None:
    app(prog_name="email")
