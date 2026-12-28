"""The policy gate: the only way to run a tool.

Steps: known tool? valid arguments? permitted? run it, then write one audit row.
"""
import logging

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db.models import AuditDecision, AuditLog, Employee
from app.tools.base import ToolError, ToolResult
from app.tools.registry import TOOLS

logger = logging.getLogger(__name__)


def explain(error: ValidationError) -> str:
    problems = (
        f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()
    )
    return "Invalid arguments. " + "; ".join(problems)


def run_tool(session: Session, actor: Employee, name: str, raw_args: dict) -> ToolResult:
    """Run one tool call. Commits the session, so pass one with no pending changes."""
    decision = AuditDecision.DENIED  # until every check has passed
    try:
        tool = TOOLS.get(name)
        if tool is None:
            raise ToolError("Unknown tool.")
        args = tool.args_model.model_validate(raw_args)
        tool.check(session, actor, args)
        decision = AuditDecision.ALLOWED
        result = tool.run(session, actor, args)
        session.flush()  # surface database errors here, not at commit
    except ValidationError as error:
        result = ToolResult(ok=False, decision=decision, detail=explain(error))
    except ToolError as error:
        result = ToolResult(ok=False, decision=decision, detail=str(error))
    except Exception:
        logger.exception("Tool %r failed", name)
        result = ToolResult(
            ok=False, decision=decision, detail="The tool failed. Nothing was changed."
        )

    if not result.ok:
        session.rollback()
    # Same commit as the change itself: an action cannot happen without its audit row.
    session.add(AuditLog(
        actor_id=actor.id,
        ticket_id=result.ticket_id,
        tool_name=name[:100],
        arguments=raw_args,
        decision=result.decision,
        detail=result.detail,
    ))
    session.commit()
    return result
