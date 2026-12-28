"""Types shared by the tools, the policies and the gate."""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.models import AuditDecision, Employee


class ToolArgs(BaseModel):
    """Base for tool arguments. Unknown fields are rejected, not ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ToolResult(BaseModel):
    ok: bool = True
    decision: AuditDecision = AuditDecision.ALLOWED
    detail: str = ""
    data: Any = None
    ticket_id: int | None = None


class ToolError(Exception):
    """An expected refusal or failure. The message is safe to show the user."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[ToolArgs]
    check: Callable[[Session, Employee, Any], None]  # raises ToolError to deny
    run: Callable[[Session, Employee, Any], ToolResult]
