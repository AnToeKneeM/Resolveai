"""The complete list of things the agent can do.

Approving an unlock is deliberately not here: the agent can only request one.
"""
import re

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Account,
    AccountStatus,
    ApprovalAction,
    ApprovalRequest,
    ApprovalStatus,
    AuditDecision,
    Category,
    Employee,
    KnowledgeArticle,
    Priority,
    Service,
    Ticket,
    TicketNote,
    TicketStatus,
    utcnow,
)
from app.tools import policy
from app.tools.base import Tool, ToolArgs, ToolError, ToolResult

# --- Arguments ---------------------------------------------------------------


class NoArgs(ToolArgs):
    pass


class PersonArgs(ToolArgs):
    username: str | None = Field(
        None, max_length=50, description="Omit for the signed-in person's own account."
    )


class SearchArgs(ToolArgs):
    query: str = Field(min_length=2, max_length=200)


class CreateTicketArgs(ToolArgs):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=4000)
    category: Category
    priority: Priority = Priority.MEDIUM


class EscalateArgs(ToolArgs):
    ticket_id: int
    reason: str = Field(min_length=3, max_length=1000)


class UnlockArgs(PersonArgs):
    reason: str = Field(min_length=3, max_length=1000)


# --- Actions -----------------------------------------------------------------


def ticket_data(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "requester": ticket.requester.name,
        "subject": ticket.subject,
        "description": ticket.description,
        "category": ticket.category,
        "priority": ticket.priority,
        "status": ticket.status,
        "resolution": ticket.resolution,
        "created_at": ticket.created_at.isoformat(),
        "notes": [
            {"author": n.author.name, "body": n.body, "created_at": n.created_at.isoformat()}
            for n in ticket.notes
        ],
    }


def account_data(account: Account) -> dict:
    return {
        "username": account.username,
        "name": account.employee.name,
        "status": account.status,
        "lock_reason": account.lock_reason,
        "failed_logins": account.failed_logins,
        "mfa_enabled": account.mfa_enabled,
        "password_expires_at": account.password_expires_at.isoformat(),
        # Worked out here because an LLM does not know today's date.
        "password_expires_in_days": (account.password_expires_at - utcnow()).days,
    }


def device_data(account: Account) -> list[dict]:
    return [
        {
            "asset_tag": device.asset_tag,
            "model": device.model,
            "os": device.os,
            "status": device.status,
            "disk_free_gb": device.disk_free_gb,
            "last_seen_at": device.last_seen_at.isoformat(),
        }
        for device in account.employee.devices
    ]


def service_data(session: Session) -> list[dict]:
    services = session.scalars(select(Service).order_by(Service.name))
    return [{"name": s.name, "state": s.state, "message": s.message} for s in services]


def get_account(session: Session, actor: Employee, args: PersonArgs) -> ToolResult:
    return ToolResult(data=account_data(policy.target_account(session, actor, args.username)))


def list_devices(session: Session, actor: Employee, args: PersonArgs) -> ToolResult:
    return ToolResult(data=device_data(policy.target_account(session, actor, args.username)))


def get_service_status(session: Session, actor: Employee, args: NoArgs) -> ToolResult:
    return ToolResult(data=service_data(session))


STOP_WORDS = set("a an and are can for how i in is it my not of on or the to will with".split())


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP_WORDS


def search_knowledge(session: Session, actor: Employee, args: SearchArgs) -> ToolResult:
    """Keyword overlap, title words counting triple. Enough for a small article set."""
    wanted = words(args.query)
    scored = []
    for article in session.scalars(select(KnowledgeArticle).order_by(KnowledgeArticle.id)):
        score = 3 * len(wanted & words(article.title)) + len(wanted & words(article.body))
        if score:
            scored.append((score, article))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return ToolResult(data=[
        {"slug": a.slug, "title": a.title, "body": a.body} for _, a in scored[:3]
    ])


def list_tickets(session: Session, actor: Employee, args: PersonArgs) -> ToolResult:
    account = policy.target_account(session, actor, args.username)
    tickets = session.scalars(
        select(Ticket)
        .filter_by(requester_id=account.employee_id)
        .order_by(Ticket.created_at.desc())
        .limit(20)
    )
    return ToolResult(data=[ticket_data(t) for t in tickets])


def create_ticket(session: Session, actor: Employee, args: CreateTicketArgs) -> ToolResult:
    ticket = Ticket(requester=actor, **args.model_dump())
    session.add(ticket)
    session.flush()  # assigns the id
    return ToolResult(
        detail=f"Created ticket {ticket.id}.", data=ticket_data(ticket), ticket_id=ticket.id
    )


def escalate_ticket(session: Session, actor: Employee, args: EscalateArgs) -> ToolResult:
    ticket = policy.target_ticket(session, actor, args.ticket_id)
    if ticket.status is TicketStatus.RESOLVED:
        raise ToolError("This ticket is already resolved. Create a new one.")
    ticket.status = TicketStatus.ESCALATED
    ticket.notes.append(TicketNote(author=actor, body=f"Escalated: {args.reason}"))
    session.flush()  # sets the note's time
    return ToolResult(
        detail=f"Escalated ticket {ticket.id} to a technician.",
        data=ticket_data(ticket),
        ticket_id=ticket.id,
    )


def request_account_unlock(session: Session, actor: Employee, args: UnlockArgs) -> ToolResult:
    account = policy.target_account(session, actor, args.username)
    if account.status is not AccountStatus.LOCKED:
        raise ToolError("This account is not locked.")

    request = session.scalar(select(ApprovalRequest).filter_by(
        account_id=account.id,
        action=ApprovalAction.UNLOCK_ACCOUNT,
        status=ApprovalStatus.PENDING,
    ))
    detail = "An unlock request is already waiting for a technician."
    if request is None:
        request = ApprovalRequest(
            action=ApprovalAction.UNLOCK_ACCOUNT,
            account=account,
            requested_by=actor,
            reason=args.reason,
        )
        session.add(request)
        session.flush()
        detail = "Unlock requested. The account stays locked until a technician approves."
    return ToolResult(
        decision=AuditDecision.NEEDS_APPROVAL,
        detail=detail,
        data={"approval_id": request.id, "status": request.status},
        ticket_id=request.ticket_id,
    )


# --- Registry ----------------------------------------------------------------

TOOLS = {
    tool.name: tool
    for tool in [
        Tool("get_account", "Get an account's status, lock reason and password expiry.",
             PersonArgs, policy.own_account_or_technician, get_account),
        Tool("list_devices", "List a person's devices with free disk space.",
             PersonArgs, policy.own_account_or_technician, list_devices),
        Tool("get_service_status", "Get the health of all company services. Check this first "
             "for VPN, email, printing or sign-in problems.",
             NoArgs, policy.anyone, get_service_status),
        Tool("search_knowledge", "Search IT help articles by keyword.",
             SearchArgs, policy.anyone, search_knowledge),
        Tool("list_tickets", "List a person's 20 most recent tickets.",
             PersonArgs, policy.own_account_or_technician, list_tickets),
        Tool("create_ticket", "Open a ticket for the signed-in person.",
             CreateTicketArgs, policy.anyone, create_ticket),
        Tool("escalate_ticket", "Hand a ticket to a human technician. The reason is added "
             "to the ticket for them to read.",
             EscalateArgs, policy.own_ticket_or_technician, escalate_ticket),
        Tool("request_account_unlock", "Ask a technician to approve unlocking an account. "
             "This does not unlock it.",
             UnlockArgs, policy.may_request_unlock, request_account_unlock),
    ]
}


def tool_schemas() -> list[dict]:
    """The tools as the LLM and the API describe them."""
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.args_model.model_json_schema(),
        }
        for tool in TOOLS.values()
    ]
