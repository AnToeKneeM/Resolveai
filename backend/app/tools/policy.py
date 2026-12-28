"""Who may do what. Each check raises ToolError to deny the call.

`actor` is always the signed-in person. It never comes from tool arguments.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Account, AccountStatus, Employee, LockReason, Role, Ticket
from app.tools.base import ToolError


def anyone(session: Session, actor: Employee, args) -> None:
    pass


def target_account(session: Session, actor: Employee, username: str | None) -> Account:
    """Find an account the actor may access. No username means their own."""
    if username is None or username.lower() == actor.account.username:
        return actor.account
    # Check permission before existence, so employees cannot probe for usernames.
    if actor.role is not Role.TECHNICIAN:
        raise ToolError("You can only access your own account.")
    account = session.scalar(select(Account).filter_by(username=username.lower()))
    if account is None:
        raise ToolError(f"No account named {username}.")
    return account


def target_ticket(session: Session, actor: Employee, ticket_id: int) -> Ticket:
    ticket = session.get(Ticket, ticket_id)
    if ticket is None or (
        ticket.requester_id != actor.id and actor.role is not Role.TECHNICIAN
    ):
        # Same message either way, so ticket numbers cannot be probed.
        raise ToolError("Ticket not found, or it is not yours.")
    return ticket


def own_account_or_technician(session: Session, actor: Employee, args) -> None:
    target_account(session, actor, args.username)


def own_ticket_or_technician(session: Session, actor: Employee, args) -> None:
    target_ticket(session, actor, args.ticket_id)


def may_request_unlock(session: Session, actor: Employee, args) -> None:
    account = target_account(session, actor, args.username)
    if account.status is AccountStatus.DISABLED:
        raise ToolError("This account is disabled and cannot be unlocked.")
    if account.lock_reason is LockReason.SECURITY_HOLD:
        raise ToolError(
            "This account is on a security hold. Escalate to a technician instead."
        )
