from __future__ import annotations


class EmailError(Exception):
    """Base exception for user-facing email failures."""


class ConfigError(EmailError):
    """Configuration or credential loading failed."""


class ConnectionError(EmailError):
    """IMAP or SMTP connection failed."""


class NotFoundError(EmailError):
    """Requested resource was not found."""


class AllowlistError(EmailError):
    """Operation was blocked by an allowlist."""
