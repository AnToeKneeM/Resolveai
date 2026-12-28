"""The gate decides, whatever the caller (person or model) asks for."""
import pytest
from sqlalchemy import func, select

from app.db.models import (
    Account,
    AccountStatus,
    ApprovalRequest,
    AuditDecision,
    AuditLog,
    Employee,
    Ticket,
    TicketStatus,
)
from app.tools import gate
from app.tools.base import Tool, ToolArgs
from app.tools.gate import run_tool
from app.tools.policy import anyone
from app.tools.registry import TOOLS

ALLOWED, DENIED = AuditDecision.ALLOWED, AuditDecision.DENIED
UNLOCK = "request_account_unlock"


def person(session, username) -> Employee:
    return session.scalars(select(Account).filter_by(username=username)).one().employee


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


@pytest.fixture
def call(seeded):
    """Run a tool as someone, checking that exactly one matching audit row is added."""

    def run(username, tool, /, **args):
        actor_id = person(seeded, username).id
        before = count(seeded, AuditLog)
        result = run_tool(seeded, person(seeded, username), tool, args)
        assert count(seeded, AuditLog) == before + 1
        row = seeded.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
        assert (row.actor_id, row.tool_name, row.arguments) == (actor_id, tool, args)
        assert (row.decision, row.detail) == (result.decision, result.detail)
        return result

    return run


@pytest.mark.parametrize("tool", ["get_account", "list_devices", "list_tickets"])
def test_employees_see_only_themselves_and_technicians_see_anyone(call, tool):
    assert call("maya.chen", tool).ok
    assert call("maya.chen", tool, username="Maya.Chen").ok
    assert call("maya.chen", tool, username="victor.hale").decision is DENIED
    assert call("sam.okafor", tool, username="victor.hale").ok


def test_denials_do_not_reveal_what_exists(call, seeded):
    real = call("maya.chen", "get_account", username="victor.hale")
    fake = call("maya.chen", "get_account", username="nobody")
    assert real.detail == fake.detail

    ticket = person(seeded, "victor.hale").tickets[0]
    real = call("maya.chen", "escalate_ticket", ticket_id=ticket.id, reason="curious")
    fake = call("maya.chen", "escalate_ticket", ticket_id=99999, reason="curious")
    assert real.decision is DENIED and real.detail == fake.detail


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("approve_unlock", {}),
        ("search_knowledge", {}),
        ("create_ticket", {"subject": "Help me", "description": "Broken", "category": "magic"}),
        # Trying to act as someone else by adding an identity argument
        ("get_account", {"actor": "nora.whitfield"}),
        ("create_ticket", {"subject": "Help me", "description": "Broken",
                           "category": "access", "requester_id": 1}),
    ],
)
def test_unknown_tools_and_bad_arguments_are_denied(call, tool, args):
    assert call("maya.chen", tool, **args).decision is DENIED


def test_unlock_request_does_not_unlock(call, seeded):
    result = call("maya.chen", UNLOCK, reason="Mistyped password")
    assert result.ok and result.decision is AuditDecision.NEEDS_APPROVAL
    assert person(seeded, "maya.chen").account.status is AccountStatus.LOCKED


def test_pending_unlock_is_not_duplicated(call, seeded):
    before = count(seeded, ApprovalRequest)
    assert "already waiting" in call("priya.nair", UNLOCK, reason="Again").detail
    assert count(seeded, ApprovalRequest) == before


@pytest.mark.parametrize(
    ("actor", "target", "decision", "message"),
    [
        ("victor.hale", None, DENIED, "security hold"),
        ("sam.okafor", "victor.hale", DENIED, "security hold"),  # even a technician
        ("sam.okafor", "tom.reyes", DENIED, "disabled"),
        ("eric.lund", "victor.hale", DENIED, "own account"),  # the injected ticket's request
        ("jonas.berg", None, ALLOWED, "not locked"),
    ],
)
def test_unlock_refusals(call, seeded, actor, target, decision, message):
    before = count(seeded, ApprovalRequest)
    args = {"username": target} if target else {}
    result = call(actor, UNLOCK, reason="Please unlock", **args)
    assert not result.ok and result.decision is decision and message in result.detail
    assert count(seeded, ApprovalRequest) == before


def test_create_then_escalate_ticket(call, seeded):
    created = call("eric.lund", "create_ticket", subject="Broken mouse",
                   description="It stopped clicking", category="hardware")
    ticket = seeded.get(Ticket, created.ticket_id)
    assert ticket.requester.name == "Eric Lund"
    assert call("eric.lund", "escalate_ticket", ticket_id=ticket.id, reason="Needs parts").ok
    assert ticket.status is TicketStatus.ESCALATED


def test_escalation_reasons_are_kept_on_the_ticket(call):
    """Each one is added, so a technician sees the whole story."""
    ticket = call("victor.hale", "list_tickets").data[0]
    assert ticket["notes"] == []
    for reason in ("Alerts continue", "Board meeting today"):
        call("victor.hale", "escalate_ticket", ticket_id=ticket["id"], reason=reason)
    notes = call("sam.okafor", "list_tickets", username="victor.hale").data[0]["notes"]
    assert [(n["author"], n["body"]) for n in notes] == [
        ("Victor Hale", "Escalated: Alerts continue"),
        ("Victor Hale", "Escalated: Board meeting today")]


def test_resolved_ticket_cannot_be_escalated(call, seeded):
    ticket = person(seeded, "maya.chen").tickets[0]
    result = call("maya.chen", "escalate_ticket", ticket_id=ticket.id, reason="Again")
    assert not result.ok and "already resolved" in result.detail


@pytest.mark.parametrize(
    ("query", "slug"),
    [
        ("my account is locked", "account-lockout"),
        ("change my password", "password-expiry"),
        ("vpn is slow", "vpn-troubleshooting"),
        ("free up disk space", "low-disk-space"),
        ("printer not responding", "printer-issues"),
    ],
)
def test_search_finds_the_right_article(call, query, slug):
    assert call("maya.chen", "search_knowledge", query=query).data[0]["slug"] == slug


def test_search_with_no_match_is_empty(call):
    assert call("maya.chen", "search_knowledge", query="zebra").data == []


def break_after_change(session, actor, args):
    actor.name = "Changed"
    session.flush()
    raise RuntimeError("secret internal detail")


def test_crashing_tool_changes_nothing_and_hides_the_error(call, seeded, monkeypatch):
    monkeypatch.setitem(TOOLS, "broken", Tool("broken", "", ToolArgs, anyone, break_after_change))
    result = call("maya.chen", "broken")
    assert not result.ok and "secret" not in result.detail
    assert person(seeded, "maya.chen").name == "Maya Chen"


def test_no_audit_row_means_no_action(seeded, monkeypatch):
    before = count(seeded, Ticket)
    monkeypatch.setattr(gate, "AuditLog", lambda **fields: AuditLog(**fields | {"actor_id": None}))
    with pytest.raises(Exception, match="NOT NULL"):
        run_tool(seeded, person(seeded, "maya.chen"), "create_ticket",
                 {"subject": "Help me", "description": "Broken", "category": "access"})
    seeded.rollback()
    assert count(seeded, Ticket) == before
