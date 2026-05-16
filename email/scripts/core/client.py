from __future__ import annotations

import smtplib
import ssl
from contextlib import suppress
from typing import Any

from imapclient import IMAPClient

from .config import get_logger, get_password
from .errors import ConnectionError

SENT_CANDIDATES = [
    "Sent",
    "Sent Messages",
    "Sent Items",
    "Gesendete Elemente",
    "Gesendete Objekte",
    "Gesendet",
    "INBOX.Sent",
    "INBOX.Gesendet",
    "[Gmail]/Sent Mail",
    "[Google Mail]/Sent Mail",
]


def imap_connect(cfg: dict[str, Any]) -> IMAPClient:
    password = get_password(cfg)
    icfg = cfg["imap"]
    host = icfg["host"]
    port = int(icfg.get("port", 993))
    use_ssl = bool(icfg.get("ssl", True))
    starttls = bool(icfg.get("starttls", False))
    username = icfg.get("username") or cfg["account"]["email"]

    log = get_logger()
    log.debug("IMAP connecting to {}:{} as {}", host, port, username)

    try:
        client = IMAPClient(host, port=port, ssl=use_ssl, use_uid=True)
        if starttls:
            client.starttls()
        client.login(username, password)
    except Exception as exc:
        log.error("IMAP connection failed: {}", exc)
        raise ConnectionError(f"IMAP connection failed: {exc}") from exc
    finally:
        del password

    return client


def smtp_connect(cfg: dict[str, Any]) -> smtplib.SMTP:
    password = get_password(cfg)
    scfg = cfg["smtp"]
    host = scfg["host"]
    port = int(scfg.get("port", 587))
    username = scfg.get("username") or cfg["account"]["email"]
    timeout = int(scfg.get("timeout", 30))

    if port == 587:
        mode = "starttls"
    elif port == 465:
        mode = "ssl"
    elif port == 25:
        mode = "plain"
    elif scfg.get("ssl"):
        mode = "ssl"
    elif scfg.get("starttls", True):
        mode = "starttls"
    else:
        mode = "plain"

    log = get_logger()
    log.debug("SMTP connecting to {}:{} (mode={}) as {}", host, port, mode, username)
    ctx = ssl.create_default_context()

    smtp: smtplib.SMTP
    try:
        if mode == "ssl":
            smtp = smtplib.SMTP_SSL(host, port, context=ctx, timeout=timeout)
            smtp.ehlo()
        elif mode == "starttls":
            smtp = smtplib.SMTP(host, port, timeout=timeout)
            smtp.ehlo()
            smtp.starttls(context=ctx)
            smtp.ehlo()
        else:
            smtp = smtplib.SMTP(host, port, timeout=timeout)
            smtp.ehlo()
        smtp.login(username, password)
    except smtplib.SMTPAuthenticationError as exc:
        log.error("SMTP authentication failed for {}", username)
        raise ConnectionError(
            "SMTP authentication failed. Check username/password and provider app-password rules."
        ) from exc
    except ssl.SSLError as exc:
        raise ConnectionError(
            f"SMTP SSL error: {exc}. Connected to {host}:{port} in {mode} mode."
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise ConnectionError(
            f"SMTP connection failed ({host}:{port}, mode={mode}): {exc}"
        ) from exc
    finally:
        del password

    return smtp


def find_sent_folder(client: IMAPClient, preferred: str = "Sent") -> str | None:
    try:
        folders = client.list_folders()
    except Exception:
        return None

    folder_names: list[tuple[list[str], str]] = []
    for flags, _delimiter, name in folders:
        flag_strs = [flag.decode() if isinstance(flag, bytes) else str(flag) for flag in flags]
        folder_names.append((flag_strs, name))

    for _flags, name in folder_names:
        if name.lower() == preferred.lower():
            return name

    for flags, name in folder_names:
        if any("sent" in flag.lower() for flag in flags):
            return name

    names_lower = [(name.lower(), name) for _flags, name in folder_names]
    for candidate in SENT_CANDIDATES:
        candidate_lower = candidate.lower()
        for name_lower, name in names_lower:
            if candidate_lower == name_lower or candidate_lower in name_lower:
                return name

    return None


def append_to_sent(cfg: dict[str, Any], raw_message: bytes, preferred: str = "Sent") -> str | None:
    client = imap_connect(cfg)
    try:
        folder = find_sent_folder(client, preferred)
        if folder is None:
            return None
        client.append(folder, raw_message, flags=[b"\\Seen"])
        return folder
    finally:
        with suppress(Exception):
            client.logout()
