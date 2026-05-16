from __future__ import annotations

import email
import email.generator
import email.header
import io
import mimetypes
import re
import unicodedata
from contextlib import suppress
from email.message import Message
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote_to_bytes

from dateutil import parser as dateparser

from ..models import MessageDetail


def decode_header(value: str | bytes | None) -> str:
    if not value:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    parts = email.header.decode_header(value)
    decoded: list[str] = []
    for fragment, charset in parts:
        if isinstance(fragment, bytes):
            decoded.append(fragment.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(fragment)
    return "".join(decoded)


def decode_env_str(value: bytes | str | None) -> str:
    return decode_header(value)


def format_addr(addr_list: list[Any] | None) -> str:
    if not addr_list:
        return ""
    addr = addr_list[0]
    name = decode_env_str(addr.name)
    mailbox = decode_env_str(addr.mailbox) if addr.mailbox else ""
    host = decode_env_str(addr.host) if addr.host else ""
    email_addr = f"{mailbox}@{host}" if mailbox and host else ""
    if name:
        return f"{name} <{email_addr}>" if email_addr else name
    return email_addr or "(unknown)"


def extract_text(msg: Message) -> tuple[str, str]:
    plain = ""
    html = ""

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition") or "")
            if "attachment" in disposition:
                continue
            if content_type == "text/plain" and not plain:
                charset = part.get_content_charset() or "utf-8"
                raw = part.get_payload(decode=True)
                plain = cast(bytes, raw).decode(charset, errors="replace") if raw else ""
            elif content_type == "text/html" and not html:
                charset = part.get_content_charset() or "utf-8"
                raw = part.get_payload(decode=True)
                html = cast(bytes, raw).decode(charset, errors="replace") if raw else ""
    else:
        content_type = msg.get_content_type()
        charset = msg.get_content_charset() or "utf-8"
        raw = msg.get_payload(decode=True)
        text = cast(bytes, raw).decode(charset, errors="replace") if raw else ""
        if content_type == "text/html":
            html = text
        else:
            plain = text

    return plain, html


def html_to_text(html: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"<p[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def get_filename(part: Message) -> str:
    disp_raw = part.get("Content-Disposition") or ""
    match = re.search(
        r"filename\*\s*=\s*([A-Za-z0-9_-]*)'([^']*)'\s*(\S+)",
        disp_raw,
        re.IGNORECASE,
    )
    if match:
        charset = match.group(1) or "utf-8"
        encoded = match.group(3).strip().rstrip(";")
        try:
            decoded = unquote_to_bytes(encoded).decode(charset, errors="replace")
            return unicodedata.normalize("NFC", decoded)
        except Exception:
            pass

    filename = part.get_filename()
    if filename:
        return unicodedata.normalize("NFC", decode_header(filename))

    ct_raw = part.get("Content-Type") or ""
    match = re.search(r"name\*\s*=\s*([A-Za-z0-9_-]*)'[^']*'\s*(\S+)", ct_raw, re.IGNORECASE)
    if match:
        charset = match.group(1) or "utf-8"
        try:
            decoded = unquote_to_bytes(match.group(2)).decode(charset, errors="replace")
            return unicodedata.normalize("NFC", decoded)
        except Exception:
            pass

    name = part.get_param("name")
    if name:
        return unicodedata.normalize("NFC", decode_header(str(name)))

    return ""


def is_attachment(part: Message) -> bool:
    content_type = part.get_content_type()
    disposition = (part.get("Content-Disposition") or "").lower()

    if content_type.startswith("multipart/"):
        return False
    if disposition.lstrip().startswith("attachment"):
        return True

    filename = get_filename(part)
    if filename:
        return not (
            content_type in ("text/plain", "text/html")
            and (not disposition or disposition.strip() == "inline")
        )

    return False


def list_attachments(msg: Message) -> list[str]:
    return [name for part in msg.walk() if is_attachment(part) if (name := get_filename(part))]


def parse_message(
    raw: bytes, uid: int | None = None, flags: list[str] | None = None
) -> MessageDetail:
    msg = email.message_from_bytes(raw)
    plain, html = extract_text(msg)
    body = plain or (html_to_text(html) if html else "")

    date_str = decode_header(msg.get("Date"))
    date_dt = None
    with suppress(Exception):
        date_dt = dateparser.parse(date_str, fuzzy=True)

    return MessageDetail(
        uid=uid,
        subject=decode_header(msg.get("Subject")) or "(no subject)",
        **{"from": decode_header(msg.get("From")) or ""},
        to=decode_header(msg.get("To")) or "",
        cc=decode_header(msg.get("Cc")) or "",
        date=date_str,
        date_dt=date_dt,
        message_id=msg.get("Message-ID", ""),
        in_reply_to=msg.get("In-Reply-To", ""),
        references=msg.get("References", ""),
        body_plain=plain,
        body_html=html,
        body=body,
        attachments=list_attachments(msg),
        flags=flags or [],
    )


def save_attachments(raw: bytes, directory: Path) -> list[Path]:
    msg = email.message_from_bytes(raw)
    directory.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    for part in msg.walk() if msg.is_multipart() else [msg]:
        if not is_attachment(part):
            continue
        filename = get_filename(part)
        if not filename:
            ext = mimetypes.guess_extension(part.get_content_type()) or ".bin"
            filename = f"attachment{ext}"
        payload = part.get_payload(decode=True)
        if not payload:
            continue

        target = directory / filename
        if target.exists():
            stem, suffix = target.stem, target.suffix
            counter = 1
            while target.exists():
                target = directory / f"{stem}_{counter}{suffix}"
                counter += 1
        target.write_bytes(cast(bytes, payload))
        saved.append(target)

    return saved


def build_mime(
    from_addr: str,
    to_list: list[str],
    cc_list: list[str],
    subject: str,
    body: str,
    attachments: list[Path],
    reply_to_msgid: str = "",
    references: str = "",
    html_body: str | None = None,
) -> MIMEMultipart:
    msg = MIMEMultipart("mixed")
    msg["From"] = from_addr
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = subject

    if reply_to_msgid:
        msg["In-Reply-To"] = reply_to_msgid
        msg["References"] = f"{references} {reply_to_msgid}".strip()

    if html_body:
        alternative = MIMEMultipart("alternative")
        alternative.attach(MIMEText(body, "plain", "utf-8"))
        alternative.attach(MIMEText(html_body, "html", "utf-8"))
        msg.attach(alternative)
    else:
        msg.attach(MIMEText(body, "plain", "utf-8"))

    for path in attachments:
        with path.open("rb") as fh:
            part = MIMEApplication(fh.read(), Name=path.name)
        part["Content-Disposition"] = f'attachment; filename="{path.name}"'
        msg.attach(part)

    return msg


def msg_to_bytes_crlf(msg: Message) -> bytes:
    buf = io.BytesIO()
    generator = email.generator.BytesGenerator(buf, mangle_from_=False)
    generator.flatten(msg)
    raw = buf.getvalue()
    raw = raw.replace(b"\r\n", b"\n")
    raw = raw.replace(b"\r", b"\n")
    return raw.replace(b"\n", b"\r\n")


def fmt_date(message: MessageDetail) -> str:
    if message.date_dt:
        return message.date_dt.strftime("%Y-%m-%d %H:%M")
    return message.date[:16]
