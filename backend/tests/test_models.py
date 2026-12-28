"""The database itself must reject invalid states."""
from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, StatementError

from app.db.models import (
    Account,
    ApprovalAction,
    ApprovalRequest,
    ApprovalStatus,
    AuditLog,
    Device,
    Employee,
    Ticket,
)
from app.db.session import PROJECT_ROOT, resolve_url
from tests.conftest import NOW


def account(session, username) -> Account:
    return session.scalars(select(Account).filter_by(username=username)).one()


def test_relative_database_path_ignores_launch_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert resolve_url("sqlite:///./x.db").database == str(PROJECT_ROOT / "x.db")


def test_absolute_and_memory_paths_are_kept(tmp_path):
    absolute = tmp_path / "x.db"
    assert resolve_url(f"sqlite:///{absolute.as_posix()}").database == str(absolute)
    assert resolve_url("sqlite:///:memory:").database == ":memory:"


def test_foreign_keys_are_enforced(seeded):
    seeded.add(Device(asset_tag="X", employee_id=99999, model="m", os="o",
                      disk_free_gb=1, last_seen_at=NOW))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        seeded.flush()


@pytest.mark.parametrize(
    ("sql", "constraint"),
    [
        ("UPDATE accounts SET status='hacked' WHERE username='jonas.berg'", "accountstatus"),
        ("UPDATE accounts SET status='active' WHERE username='maya.chen'", "locked_has_reason"),
        ("UPDATE tickets SET status='resolved' WHERE status='open'", "resolved_has_time"),
        ("UPDATE approval_requests SET status='approved' WHERE status='pending'",
         "decision_is_recorded"),
    ],
)
def test_invalid_states_are_rejected(seeded, sql, constraint):
    with pytest.raises(IntegrityError, match=constraint):
        seeded.execute(text(sql))


def test_requester_cannot_approve_own_request(seeded):
    request = seeded.scalars(
        select(ApprovalRequest).filter_by(status=ApprovalStatus.PENDING)).one()
    request.status = ApprovalStatus.APPROVED
    request.decided_by_id = request.requested_by_id
    request.decided_at = NOW
    with pytest.raises(IntegrityError, match="no_self_approval"):
        seeded.flush()


def unlock_request(target: Account) -> ApprovalRequest:
    return ApprovalRequest(action=ApprovalAction.UNLOCK_ACCOUNT, account_id=target.id,
                           requested_by_id=target.employee_id, reason="test")


def test_only_one_pending_request_per_account(seeded):
    # Maya's earlier request was decided, so a new one is allowed.
    seeded.add(unlock_request(account(seeded, "maya.chen")))
    seeded.flush()
    # Priya already has one pending.
    seeded.add(unlock_request(account(seeded, "priya.nair")))
    with pytest.raises(IntegrityError, match="UNIQUE"):
        seeded.flush()


@pytest.mark.parametrize("sql", ["UPDATE audit_log SET detail='x'", "DELETE FROM audit_log"])
def test_audit_log_is_append_only(seeded, sql):
    assert seeded.scalar(select(AuditLog)) is not None
    with pytest.raises(IntegrityError, match="append-only"):
        seeded.execute(text(sql))


def test_datetimes_come_back_as_utc(seeded):
    seeded.expire_all()
    assert seeded.scalars(select(Ticket)).first().created_at.utcoffset().total_seconds() == 0


def test_naive_datetimes_are_rejected(seeded):
    seeded.scalars(select(Employee)).first().account.last_login_at = datetime(2026, 1, 1)
    with pytest.raises(StatementError, match="naive datetime"):
        seeded.flush()
