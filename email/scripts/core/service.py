from __future__ import annotations

import email as email_lib
from contextlib import suppress
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parseaddr
from pathlib import Path
from textwrap import indent
from typing import Any

from ..models import ActionResult, FolderInfo, MessageDetail, MessageSummary
from .client import append_to_sent, imap_connect, smtp_connect
from .config import (
    check_read_allowlist,
    check_send_allowlist,
    default_folder,
    get_logger,
    load_config,
    resolve_aliases,
    setup_logging,
)
from .errors import EmailError, NotFoundError
from .message import (
    build_mime,
    decode_env_str,
    fmt_date,
    format_addr,
    msg_to_bytes_crlf,
    parse_message,
    save_attachments,
)


def _flags_to_strings(flags: list[Any] | tuple[Any, ...]) -> list[str]:
    return [flag.decode() if isinstance(flag, bytes) else str(flag) for flag in flags]


def _summary_from_fetch(uid: int, data: dict[Any, Any]) -> MessageSummary:
    env = data.get(b"ENVELOPE")
    flags = data.get(b"FLAGS", [])
    size = data.get(b"RFC822.SIZE")
    seen = b"\\Seen" in flags

    if env:
        subject = decode_env_str(env.subject)
        sender = format_addr(env.from_)
        date_str = str(env.date or "")[:16]
    else:
        subject = "(unknown)"
        sender = "(unknown)"
        date_str = ""

    return MessageSummary(
        uid=uid,
        seen=seen,
        subject=subject,
        **{"from": sender},
        date=date_str,
        size=size,
        flags=_flags_to_strings(flags),
    )


def list_messages(
    folder: str | None = None,
    limit: int | None = None,
    offset: int = 0,
    unread: bool = False,
) -> tuple[str, int, list[MessageSummary]]:
    cfg = load_config()
    setup_logging(cfg)
    folder = folder or default_folder(cfg, "inbox", "INBOX")
    limit = limit or int(cfg.get("defaults", {}).get("page_size", 20))

    client = imap_connect(cfg)
    try:
        client.select_folder(folder, readonly=True)
        criteria = ["UNSEEN"] if unread else ["ALL"]
        uids: list[int] = list(reversed(client.search(criteria)))
        total = len(uids)
        page_uids = uids[offset : offset + limit]
        if not page_uids:
            return folder, total, []
        fetch_data = client.fetch(page_uids, ["ENVELOPE", "RFC822.SIZE", "FLAGS"])
    finally:
        client.logout()

    return folder, total, [_summary_from_fetch(uid, fetch_data.get(uid, {})) for uid in page_uids]


def read_message(
    uid: int,
    folder: str | None = None,
    save_dir: Path | None = None,
    no_mark_read: bool = False,
) -> tuple[MessageDetail, list[Path]]:
    cfg = load_config()
    setup_logging(cfg)
    folder = folder or default_folder(cfg, "inbox", "INBOX")

    client = imap_connect(cfg)
    try:
        client.select_folder(folder, readonly=no_mark_read)
        data = client.fetch([uid], ["RFC822", "FLAGS"])
        if uid not in data:
            raise NotFoundError(f"Message UID {uid} not found in {folder}.")
        raw = bytes(data[uid][b"RFC822"])
        flags = data[uid].get(b"FLAGS", [])
        if not no_mark_read:
            client.add_flags([uid], [b"\\Seen"])
    finally:
        client.logout()

    message = parse_message(raw, uid=uid, flags=_flags_to_strings(flags))
    check_read_allowlist(cfg, message.from_addr)
    get_logger().info("Message read from {}", message.from_addr)

    saved = save_attachments(raw, save_dir) if save_dir else []
    return message, saved


def search_messages(
    query: tuple[str, ...],
    folder: str | None = None,
    from_addr: str | None = None,
    to_addr: str | None = None,
    subject: str | None = None,
    since: str | None = None,
    before: str | None = None,
    unread: bool = False,
    flagged: bool = False,
    larger: int | None = None,
    limit: int = 50,
) -> tuple[str, list[MessageSummary]]:
    cfg = load_config()
    setup_logging(cfg)
    folder = folder or default_folder(cfg, "inbox", "INBOX")

    criteria: list[Any] = []
    if unread:
        criteria.append("UNSEEN")
    if flagged:
        criteria.append("FLAGGED")
    if from_addr:
        criteria += ["FROM", from_addr]
    if to_addr:
        criteria += ["TO", to_addr]
    if subject:
        criteria += ["SUBJECT", subject]
    if query:
        criteria += ["BODY", " ".join(query)]
    if since:
        try:
            parsed = date.fromisoformat(since)
        except ValueError as exc:
            raise EmailError(f"Invalid --since date: {since!r} (use YYYY-MM-DD)") from exc
        criteria += ["SINCE", parsed.strftime("%d-%b-%Y")]
    if before:
        try:
            parsed = date.fromisoformat(before)
        except ValueError as exc:
            raise EmailError(f"Invalid --before date: {before!r} (use YYYY-MM-DD)") from exc
        criteria += ["BEFORE", parsed.strftime("%d-%b-%Y")]
    if larger:
        criteria += ["LARGER", larger * 1024]
    if not criteria:
        criteria = ["ALL"]

    client = imap_connect(cfg)
    try:
        client.select_folder(folder, readonly=True)
        uids: list[int] = list(reversed(client.search(criteria)))[:limit]
        if not uids:
            return folder, []
        fetch_data = client.fetch(uids, ["ENVELOPE", "RFC822.SIZE", "FLAGS"])
    finally:
        client.logout()

    return folder, [_summary_from_fetch(uid, fetch_data.get(uid, {})) for uid in uids]


def list_folders(counts: bool = False) -> list[FolderInfo]:
    cfg = load_config()
    setup_logging(cfg)
    client = imap_connect(cfg)
    rows: list[FolderInfo] = []

    try:
        for flags, delimiter, name in client.list_folders():
            flag_strs = _flags_to_strings(flags)
            row = FolderInfo(name=name, flags=flag_strs, delimiter=delimiter)

            if counts and "\\Noselect" not in flag_strs:
                try:
                    info = client.select_folder(name, readonly=True)
                    row.total = info.get(b"EXISTS", "?")
                    row.unread = info.get(b"UNSEEN", "?")
                    client.unselect_folder()
                except Exception:
                    row.total = "?"
                    row.unread = "?"
            rows.append(row)
    finally:
        client.logout()

    return rows


def send_message(
    to_addrs: list[str],
    cc_addrs: list[str],
    subject: str,
    body_text: str,
    attach_files: list[Path],
    html_text: str | None = None,
    from_name: str | None = None,
) -> ActionResult:
    cfg = load_config()
    setup_logging(cfg)
    account = cfg["account"]
    name = from_name or account.get("name", "")
    email_addr = account["email"]
    from_addr = f"{name} <{email_addr}>" if name else email_addr

    resolved_to = resolve_aliases(cfg, to_addrs)
    resolved_cc = resolve_aliases(cfg, cc_addrs)
    check_send_allowlist(cfg, resolved_to, resolved_cc)

    msg = build_mime(
        from_addr=from_addr,
        to_list=resolved_to,
        cc_list=resolved_cc,
        subject=subject,
        body=body_text,
        attachments=attach_files,
        html_body=html_text,
    )

    smtp = smtp_connect(cfg)
    try:
        smtp.send_message(msg)
    except Exception as exc:
        raise EmailError(f"Send failed: {exc}") from exc
    finally:
        with suppress(Exception):
            smtp.quit()

    sent_folder = default_folder(cfg, "sent_folder", "Sent")
    saved_folder = None
    try:
        saved_folder = append_to_sent(cfg, msg_to_bytes_crlf(msg), preferred=sent_folder)
    except Exception:
        saved_folder = None

    return ActionResult(
        action="send",
        recipients=resolved_to,
        folder=saved_folder,
        message="Message sent",
    )


def _quote_body(message: MessageDetail) -> str:
    quoted = indent("\n".join(message.body.splitlines()), "> ")
    return f"\n\n---\nOn {fmt_date(message)}, {message.from_addr} wrote:\n{quoted}\n"


def reply_message(
    uid: int,
    folder: str | None,
    body_text: str,
    reply_all: bool,
    extra_cc: list[str],
) -> ActionResult:
    cfg = load_config()
    setup_logging(cfg)
    folder = folder or default_folder(cfg, "inbox", "INBOX")
    account = cfg["account"]
    my_email = account["email"]
    my_name = account.get("name", "")
    from_addr = f"{my_name} <{my_email}>" if my_name else my_email

    client = imap_connect(cfg)
    try:
        client.select_folder(folder, readonly=True)
        data = client.fetch([uid], ["RFC822"])
        if uid not in data:
            raise NotFoundError(f"Message UID {uid} not found in {folder}.")
        raw = bytes(data[uid][b"RFC822"])
    finally:
        client.logout()

    original = parse_message(raw, uid=uid)
    msg_obj = email_lib.message_from_bytes(raw)
    reply_to_hdr = msg_obj.get("Reply-To") or msg_obj.get("From") or ""
    _, reply_to_addr = parseaddr(reply_to_hdr)
    to_list = [reply_to_addr or original.from_addr]

    cc_list = list(extra_cc)
    if reply_all:
        for field in (original.to, original.cc):
            if not field:
                continue
            for part in field.split(","):
                _, addr = parseaddr(part.strip())
                if addr and addr.lower() != my_email.lower() and addr not in to_list:
                    cc_list.append(addr)

    subject = (
        original.subject
        if original.subject.lower().startswith("re:")
        else f"Re: {original.subject}"
    )
    full_body = body_text + _quote_body(original)

    msg = MIMEMultipart()
    msg["From"] = from_addr
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = subject
    msg["In-Reply-To"] = original.message_id
    msg["References"] = f"{original.references} {original.message_id}".strip()
    msg.attach(MIMEText(full_body, "plain", "utf-8"))

    smtp = smtp_connect(cfg)
    try:
        smtp.send_message(msg)
    except Exception as exc:
        raise EmailError(f"Send failed: {exc}") from exc
    finally:
        with suppress(Exception):
            smtp.quit()

    sent_folder = default_folder(cfg, "sent_folder", "Sent")
    saved_folder = None
    try:
        saved_folder = append_to_sent(cfg, msg_to_bytes_crlf(msg), preferred=sent_folder)
    except Exception:
        saved_folder = None

    return ActionResult(
        action="reply",
        uid=uid,
        folder=saved_folder,
        recipients=to_list,
        message="Reply sent",
    )


def move_message(uid: int, dest_folder: str, src_folder: str | None = None) -> ActionResult:
    cfg = load_config()
    setup_logging(cfg)
    folder = src_folder or default_folder(cfg, "inbox", "INBOX")
    client = imap_connect(cfg)
    try:
        client.select_folder(folder)
        client.move([uid], dest_folder)
    except Exception as exc:
        raise EmailError(f"Move failed: {exc}") from exc
    finally:
        client.logout()
    return ActionResult(action="move", uid=uid, folder=folder, destination=dest_folder)


def delete_message(uid: int, folder: str | None = None, permanent: bool = False) -> ActionResult:
    cfg = load_config()
    setup_logging(cfg)
    folder = folder or default_folder(cfg, "inbox", "INBOX")
    trash = default_folder(cfg, "trash_folder", "Trash")

    client = imap_connect(cfg)
    try:
        client.select_folder(folder)
        if permanent:
            client.add_flags([uid], [b"\\Deleted"])
            client.expunge([uid])
            action = "delete-permanent"
            destination = None
        else:
            client.move([uid], trash)
            action = "delete"
            destination = trash
    except Exception as exc:
        raise EmailError(f"Delete failed: {exc}") from exc
    finally:
        client.logout()

    return ActionResult(action=action, uid=uid, folder=folder, destination=destination)


def set_message_flag(
    uid: int,
    folder: str | None,
    flag_name: bytes,
    add: bool,
    action: str,
) -> ActionResult:
    cfg = load_config()
    setup_logging(cfg)
    folder = folder or default_folder(cfg, "inbox", "INBOX")
    client = imap_connect(cfg)
    try:
        client.select_folder(folder)
        if add:
            client.add_flags([uid], [flag_name])
        else:
            client.remove_flags([uid], [flag_name])
    except Exception as exc:
        raise EmailError(f"Flag operation failed: {exc}") from exc
    finally:
        client.logout()
    return ActionResult(action=action, uid=uid, folder=folder)
