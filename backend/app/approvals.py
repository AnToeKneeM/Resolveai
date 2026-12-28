"""Human decisions on sensitive actions.

Kept apart from app/tools on purpose: the agent has no way to call this code.
"""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import (
    Account,
    AccountStatus,
    ApprovalRequest,
    ApprovalStatus,
    AuditDecision,
    AuditLog,
    Employee,
    LockReason,
    Role,
    utcnow,
)


class ApprovalError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def is_involved(actor: Employee, request: ApprovalRequest) -> bool:
    """True if they made the request or it is about their own account."""
    return actor.id in (request.requested_by_id, request.account.employee_id)


def pending_requests(session: Session) -> list[ApprovalRequest]:
    return list(session.scalars(
        select(ApprovalRequest)
        .filter_by(status=ApprovalStatus.PENDING)
        .order_by(ApprovalRequest.created_at)
    ))


def _decide(session: Session, actor: Employee, approval_id: int, approve: bool) -> str:
    if actor.role is not Role.TECHNICIAN:
        raise ApprovalError(403, "Technicians only")
    request = session.get(ApprovalRequest, approval_id)
    if request is None:
        raise ApprovalError(404, "Approval request not found.")
    if is_involved(actor, request):
        raise ApprovalError(403, "Another technician must decide this request.")

    # Both updates check the current state as they write. If two technicians click
    # at the same moment, only the first one changes a row.
    decided = session.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id,
               ApprovalRequest.status == ApprovalStatus.PENDING)
        .values(status=ApprovalStatus.APPROVED if approve else ApprovalStatus.DENIED,
                decided_by_id=actor.id, decided_at=utcnow())
    )
    if decided.rowcount == 0:
        raise ApprovalError(409, "This request was already decided.")

    username = request.account.username
    if not approve:
        return f"Denied unlocking {username}."

    # The account may have changed since the request, for example to a security hold.
    unlocked = session.execute(
        update(Account)
        .where(Account.id == request.account_id,
               Account.status == AccountStatus.LOCKED,
               Account.lock_reason == LockReason.FAILED_LOGINS)
        .values(status=AccountStatus.ACTIVE, lock_reason=None, failed_logins=0)
    )
    if unlocked.rowcount == 0:
        raise ApprovalError(
            409, "The account changed since this request, so it cannot be unlocked. Deny it."
        )
    return f"Unlocked {username}."


def decide(session: Session, actor: Employee, approval_id: int, approve: bool) -> str:
    """Approve or deny a request. Every attempt is audited, including refused ones."""
    error = None
    try:
        detail = _decide(session, actor, approval_id, approve)
    except ApprovalError as refused:
        session.rollback()
        error, detail = refused, str(refused)
    session.add(AuditLog(
        actor_id=actor.id,
        tool_name="decide_approval",
        arguments={"approval_id": approval_id, "approve": approve},
        decision=AuditDecision.DENIED if error else AuditDecision.ALLOWED,
        detail=detail,
    ))
    session.commit()
    if error:
        raise error
    return detail
