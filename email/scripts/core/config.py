from __future__ import annotations

import email.utils
import os
from pathlib import Path
from typing import Any

import yaml
from loguru import logger

from .errors import AllowlistError, ConfigError

DEFAULT_CONFIG_FILE = Path("~/.config/email/config.yaml")

_logging_configured = False
logger.remove()


def config_path() -> Path:
    path = os.environ.get("EMAIL_CONFIG_FILE")
    return Path(path).expanduser().resolve() if path else DEFAULT_CONFIG_FILE.expanduser().resolve()


def load_config() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        raise ConfigError(
            f"Config file not found: {path}. Copy config.yaml.example to that path or set "
            "EMAIL_CONFIG_FILE."
        )

    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in config.yaml: {exc}") from exc

    if not isinstance(cfg, dict):
        raise ConfigError("config.yaml must be a YAML mapping.")

    for section in ("account", "imap", "smtp"):
        if section not in cfg:
            raise ConfigError(f"config.yaml is missing the '{section}' section.")

    password_cfg = cfg.get("password")
    if not isinstance(password_cfg, dict) or not password_cfg.get("env_var"):
        raise ConfigError("config.yaml is missing 'password.env_var'.")

    return cfg


def get_password(cfg: dict[str, Any]) -> str:
    password_cfg = cfg.get("password")
    if not isinstance(password_cfg, dict) or not password_cfg.get("env_var"):
        raise ConfigError("config.yaml is missing 'password.env_var'.")

    env_var = str(password_cfg["env_var"])
    password = os.environ.get(env_var, "")
    if not password:
        raise ConfigError(f"Environment variable {env_var!r} is missing or empty.")

    return password


def setup_logging(cfg: dict[str, Any]) -> None:
    global _logging_configured
    if _logging_configured:
        return
    _logging_configured = True

    log_cfg = cfg.get("logging", {})
    level = str(log_cfg.get("level", "none")).lower()
    logger.remove()

    if level == "none":
        return

    valid_levels = {"trace", "debug", "info", "success", "warning", "error", "critical"}
    if level not in valid_levels:
        raise ConfigError(
            "logging.level must be one of: none, trace, debug, info, success, warning, "
            "error, critical."
        )

    raw_path = log_cfg.get("file", "~/local/state/email.log")
    log_path = Path(str(raw_path)).expanduser()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_path,
        level=level.upper(),
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} {level:<8} {message}",
    )


def get_logger() -> Any:
    return logger


def default_folder(cfg: dict[str, Any], key: str, fallback: str) -> str:
    return str(cfg.get("defaults", {}).get(key, fallback))


def bare_addr(addr_str: str) -> str:
    _, addr = email.utils.parseaddr(addr_str)
    return (addr or addr_str).lower().strip()


def resolve_aliases(cfg: dict[str, Any], addrs: list[str]) -> list[str]:
    raw_aliases: dict[str, Any] = cfg.get("aliases") or {}
    aliases_lower = {k.lower(): v for k, v in raw_aliases.items()}

    resolved: list[str] = []
    for addr in addrs:
        if "@" in addr:
            resolved.append(addr)
            continue

        key = addr.lower()
        if key not in aliases_lower:
            raise ConfigError(
                f"Unknown alias: {addr!r}. Define it under 'aliases:' in config.yaml."
            )

        value = aliases_lower[key]
        if isinstance(value, list):
            resolved.extend(str(item) for item in value)
        else:
            resolved.append(str(value))
    return resolved


def check_send_allowlist(
    cfg: dict[str, Any], to_addrs: list[str], cc_addrs: list[str] | None = None
) -> None:
    allowed_raw: list[str] | None = cfg.get("allowlist", {}).get("send")
    if not allowed_raw:
        return

    allowed = {bare_addr(addr) for addr in allowed_raw}
    for addr in [*to_addrs, *(cc_addrs or [])]:
        if bare_addr(addr) not in allowed:
            get_logger().error("Send blocked: {} is not on the send allowlist", addr)
            raise AllowlistError(f"Send blocked: {addr!r} is not on the send allowlist.")


def check_read_allowlist(cfg: dict[str, Any], from_addr: str) -> None:
    allowed_raw: list[str] | None = cfg.get("allowlist", {}).get("read")
    if not allowed_raw:
        return

    allowed = {bare_addr(addr) for addr in allowed_raw}
    if bare_addr(from_addr) not in allowed:
        get_logger().error("Read blocked: {} is not on the read allowlist", from_addr)
        raise AllowlistError(f"Read blocked: {from_addr!r} is not on the read allowlist.")
