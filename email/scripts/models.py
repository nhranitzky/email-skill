from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ErrorPayload(BaseModel):
    error: str
    code: str = "error"


class MessageSummary(BaseModel):
    uid: int
    seen: bool
    subject: str
    from_addr: str = Field(alias="from")
    date: str
    size: int | None = None
    flags: list[str] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class MessageDetail(BaseModel):
    uid: int | None = None
    subject: str
    from_addr: str = Field(alias="from")
    to: str = ""
    cc: str = ""
    date: str = ""
    date_dt: datetime | None = None
    message_id: str = ""
    in_reply_to: str = ""
    references: str = ""
    body_plain: str = ""
    body_html: str = ""
    body: str = ""
    attachments: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)

    model_config = {"populate_by_name": True, "arbitrary_types_allowed": True}


class FolderInfo(BaseModel):
    name: str
    flags: list[str] = Field(default_factory=list)
    delimiter: str | None = None
    total: int | str | None = None
    unread: int | str | None = None


class ActionResult(BaseModel):
    status: str = "ok"
    action: str
    uid: int | None = None
    folder: str | None = None
    destination: str | None = None
    recipients: list[str] = Field(default_factory=list)
    message: str | None = None


Jsonable = BaseModel | list[BaseModel] | dict[str, Any] | list[dict[str, Any]]
