from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.agent.loop import Turn, run_turn
from app import approvals
from app.api.deps import CurrentUser, Db, Technician
from app.db.models import (
    Account,
    AccountStatus,
    AuditDecision,
    AuditLog,
    Conversation,
    Employee,
)
from app.tools.base import ToolResult
from app.tools.gate import run_tool
from app.tools.registry import account_data, device_data, service_data, tool_schemas

router = APIRouter(prefix="/api")

MAX_CHAT_MESSAGES = 100  # each message resends the whole chat, so long ones cost more


class SignIn(BaseModel):
    username: str = Field(examples=["maya.chen"])  # pre-fills the /docs form


def profile(employee: Employee) -> dict:
    return {
        "username": employee.account.username,
        "name": employee.name,
        "department": employee.department,
        "role": employee.role,
    }


@router.post("/session")
def sign_in(body: SignIn, request: Request, db: Db) -> dict:
    """Demo sign-in: no password, because the accounts are fictional.

    Locked people may sign in here, since the support desk is how they get help.
    """
    account = db.scalar(select(Account).filter_by(username=body.username.strip().lower()))
    if account is None or account.status is AccountStatus.DISABLED:
        raise HTTPException(401, "Cannot sign in with that username")
    request.session["employee_id"] = account.employee_id
    return profile(account.employee)


@router.get("/session")
def who_am_i(user: CurrentUser) -> dict:
    return profile(user)


@router.delete("/session", status_code=204)
def sign_out(request: Request) -> None:
    request.session.clear()


@router.get("/overview")
def overview(user: CurrentUser, db: Db) -> dict:
    """The status panel. Takes no username, so it can only show the signed-in person."""
    return {
        "account": account_data(user.account),
        "devices": device_data(user.account),
        "services": service_data(db),
    }


@router.get("/tools")
def list_tools(user: CurrentUser) -> list[dict]:
    return tool_schemas()


@router.post("/tools/{name}")
def call_tool(
    name: str,
    args: Annotated[dict, Body(examples=[{}])],
    user: CurrentUser,
    db: Db,
    response: Response,
) -> ToolResult:
    """Run a tool as the signed-in person, through the same gate the agent will use."""
    result = run_tool(db, user, name, args)
    if result.decision is AuditDecision.DENIED:
        response.status_code = 403
    return result


class ChatMessage(BaseModel):
    # Pre-fills /docs. Otherwise it suggests conversation 0, which does not exist.
    model_config = ConfigDict(json_schema_extra={"examples": [{"message": "I'm locked out"}]})

    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = Field(None, description="Omit to start a new chat.")


class ChatReply(Turn):
    conversation_id: int


@router.post("/chat")
def chat(body: ChatMessage, request: Request, user: CurrentUser, db: Db) -> ChatReply:
    """Send the agent a message. It acts with the signed-in person's permissions."""
    if not request.app.state.chat_limiter.allow(user.id):
        raise HTTPException(429, "Too many messages. Wait a minute and try again.")
    if body.conversation_id is None:
        conversation = Conversation(employee_id=user.id, messages=[])
        db.add(conversation)
        db.commit()
    else:
        conversation = db.get(Conversation, body.conversation_id)
        if conversation is None or conversation.employee_id != user.id:
            raise HTTPException(404, "Conversation not found")
        if len(conversation.messages) >= MAX_CHAT_MESSAGES:
            raise HTTPException(409, "This chat is too long. Start a new one.")
    state = request.app.state
    turn = run_turn(db, user, conversation, body.message, state.llm, state.max_steps)
    return ChatReply(conversation_id=conversation.id, **turn.model_dump())


@router.get("/approvals")
def list_approvals(user: Technician, db: Db) -> list[dict]:
    """Requests waiting for a technician, oldest first."""
    return [
        {
            "id": item.id,
            "action": item.action,
            "username": item.account.username,
            "name": item.account.employee.name,
            "department": item.account.employee.department,
            "account_status": item.account.status,
            "lock_reason": item.account.lock_reason,
            "failed_logins": item.account.failed_logins,
            "requested_by": item.requested_by.name,
            "reason": item.reason,
            "created_at": item.created_at.isoformat(),
            "can_decide": not approvals.is_involved(user, item),
        }
        for item in approvals.pending_requests(db)
    ]


class ApprovalDecision(BaseModel):
    approve: bool


@router.post("/approvals/{approval_id}/decision")
def decide_approval(
    approval_id: int, body: ApprovalDecision, user: CurrentUser, db: Db
) -> dict[str, str]:
    """Approve or deny a request. The role check is inside, so refusals are audited."""
    try:
        return {"detail": approvals.decide(db, user, approval_id, body.approve)}
    except approvals.ApprovalError as error:
        raise HTTPException(error.status_code, str(error))


@router.get("/audit")
def read_audit_log(user: Technician, db: Db) -> list[dict]:
    """The 100 newest audit rows."""
    rows = db.execute(
        select(AuditLog, Employee.name)
        .join(Employee, AuditLog.actor_id == Employee.id)
        .order_by(AuditLog.id.desc())
        .limit(100)
    )
    return [
        {
            "id": row.id,
            "created_at": row.created_at.isoformat(),
            "actor": actor,
            "tool_name": row.tool_name,
            "arguments": row.arguments,
            "decision": row.decision,
            "detail": row.detail,
            "ticket_id": row.ticket_id,
        }
        for row, actor in rows
    ]
