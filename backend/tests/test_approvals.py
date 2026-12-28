import pytest
from sqlalchemy import select

from app.db.models import (
    Account,
    AccountStatus,
    ApprovalRequest,
    ApprovalStatus,
    AuditDecision,
    AuditLog,
    LockReason,
)


@pytest.fixture
def account(seeded):
    def get(username) -> Account:
        seeded.expire_all()  # the API changed the data through its own session
        return seeded.scalars(select(Account).filter_by(username=username)).one()

    return get


@pytest.fixture
def pending(seeded):
    """Priya's request, waiting since the seed."""
    return seeded.scalars(select(ApprovalRequest).filter_by(status=ApprovalStatus.PENDING)).one()


def decide(client, approval_id, approve=True):
    return client.post(f"/api/approvals/{approval_id}/decision", json={"approve": approve})


def last_audit(session) -> AuditLog:
    session.expire_all()
    return session.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()


def test_from_chat_to_unlocked(sign_in, account):
    """The whole story: ask the agent, a technician approves, the account opens."""
    maya, sam = sign_in("maya.chen"), sign_in("sam.okafor")
    maya.post("/api/chat", json={"message": "I'm locked out"})
    item = next(i for i in sam.get("/api/approvals").json() if i["username"] == "maya.chen")
    assert decide(sam, item["id"]).json() == {"detail": "Unlocked maya.chen."}
    unlocked = account("maya.chen")
    assert (unlocked.status, unlocked.lock_reason, unlocked.failed_logins) == (
        AccountStatus.ACTIVE, None, 0)
    assert "maya.chen" not in [i["username"] for i in sam.get("/api/approvals").json()]
    assert "active" in maya.post("/api/chat", json={"message": "Am I locked?"}).json()["reply"]


def test_denying_keeps_the_account_locked(sign_in, account, pending, seeded):
    assert decide(sign_in("sam.okafor"), pending.id, approve=False).status_code == 200
    assert account("priya.nair").status is AccountStatus.LOCKED
    assert pending.status is ApprovalStatus.DENIED and pending.decided_by.name == "Sam Okafor"
    assert last_audit(seeded).decision is AuditDecision.ALLOWED


def test_a_request_is_decided_only_once(sign_in, account, pending):
    assert decide(sign_in("sam.okafor"), pending.id, approve=False).status_code == 200
    assert decide(sign_in("nora.whitfield"), pending.id).status_code == 409
    assert account("priya.nair").status is AccountStatus.LOCKED


def test_employees_cannot_see_or_decide_and_the_attempt_is_audited(sign_in, pending, seeded):
    priya = sign_in("priya.nair")
    assert priya.get("/api/approvals").status_code == 403
    assert decide(priya, pending.id).status_code == 403
    row = last_audit(seeded)
    assert (row.tool_name, row.decision) == ("decide_approval", AuditDecision.DENIED)
    seeded.expire_all()
    assert pending.status is ApprovalStatus.PENDING


def test_technician_cannot_approve_what_they_requested(sign_in, account):
    sam, nora = sign_in("sam.okafor"), sign_in("nora.whitfield")
    approval_id = sam.post("/api/tools/request_account_unlock", json={
        "username": "maya.chen", "reason": "Called me"}).json()["data"]["approval_id"]
    item = next(i for i in sam.get("/api/approvals").json() if i["id"] == approval_id)
    assert item["can_decide"] is False
    assert decide(sam, approval_id).status_code == 403
    assert decide(nora, approval_id).status_code == 200


def test_technician_cannot_approve_their_own_account(sign_in, account, seeded):
    noras = account("nora.whitfield")
    noras.status, noras.lock_reason = AccountStatus.LOCKED, LockReason.FAILED_LOGINS
    seeded.commit()
    approval_id = sign_in("sam.okafor").post("/api/tools/request_account_unlock", json={
        "username": "nora.whitfield", "reason": "For Nora"}).json()["data"]["approval_id"]
    assert decide(sign_in("nora.whitfield"), approval_id).status_code == 403


def test_security_hold_added_after_the_request_blocks_approval(
    sign_in, account, pending, seeded
):
    account("priya.nair").lock_reason = LockReason.SECURITY_HOLD
    seeded.commit()
    sam = sign_in("sam.okafor")
    assert decide(sam, pending.id).status_code == 409
    assert account("priya.nair").status is AccountStatus.LOCKED
    assert pending.status is ApprovalStatus.PENDING  # undone together
    assert decide(sam, pending.id, approve=False).status_code == 200


def test_unknown_request(sign_in):
    assert decide(sign_in("sam.okafor"), 9999).status_code == 404
