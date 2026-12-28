"""The loop, driven by scripted LLMs, including ones that misbehave."""
import json

import pytest
from sqlalchemy import func, select

from app.agent.llm import LLMUnavailable, Reply, Stop, ToolCall
from app.agent.loop import Outcome, run_turn
from app.agent.mock import MockLLM
from app.db.models import (
    Account,
    AccountStatus,
    ApprovalRequest,
    AuditDecision,
    AuditLog,
    Conversation,
    Ticket,
    TicketStatus,
)


def done(text):
    return Reply(Stop.DONE, [{"type": "text", "text": text}], text=text)


def wants(*calls, stop=Stop.TOOLS):
    tool_calls = [ToolCall(f"toolu_{i}", name, args) for i, (name, args) in enumerate(calls)]
    content = [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.args}
               for c in tool_calls]
    return Reply(stop, content, tool_calls=tool_calls)


class ScriptedLLM:
    """Gives fixed replies and records what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def reply(self, system, messages, tools):
        self.seen.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def ask(seeded):
    """Send one message as someone, in a new conversation unless one is given."""

    def run(username, text, llm=None, conversation=None, max_steps=6):
        actor = seeded.scalars(select(Account).filter_by(username=username)).one().employee
        if conversation is None:
            conversation = Conversation(employee_id=actor.id, messages=[])
            seeded.add(conversation)
            seeded.commit()
        run.conversation = conversation
        return run_turn(seeded, actor, conversation, text, llm or MockLLM(), max_steps)

    return run


def tools_used(turn):
    return [a.tool for a in turn.actions]


# --- The loop ----------------------------------------------------------------


def test_tool_results_go_back_to_the_llm(ask):
    llm = ScriptedLLM(wants(("get_account", {}), ("list_devices", {})), done("All good."))
    turn = ask("maya.chen", "Check my account", llm)
    assert turn.outcome is Outcome.ANSWERED and turn.reply == "All good."
    # Both results come back together, matched by id.
    results = llm.seen[1][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["toolu_0", "toolu_1"]
    assert json.loads(results[0]["content"])["data"]["status"] == "locked"


def test_history_only_grows(ask):
    ask("maya.chen", "Hi", ScriptedLLM(done("Hello.")))
    first = list(ask.conversation.messages)
    llm = ScriptedLLM(done("Still here."))
    ask("maya.chen", "Again", llm, ask.conversation)
    assert llm.seen[0][:2] == first and len(ask.conversation.messages) == 4


def test_step_limit_stops_an_endless_loop(ask, seeded):
    turn = ask("maya.chen", "Loop", ScriptedLLM(*[wants(("get_account", {}))] * 9), max_steps=3)
    assert turn.outcome is Outcome.STEP_LIMIT and len(turn.actions) == 3
    assert ask.conversation.messages[-1]["role"] == "assistant"


def test_tools_in_an_incomplete_reply_do_not_run(ask, seeded):
    before = seeded.scalar(select(func.count()).select_from(AuditLog))
    turn = ask("maya.chen", "Unlock me", ScriptedLLM(
        wants(("request_account_unlock", {"reason": "cut off"}), stop=Stop.INCOMPLETE)))
    assert turn.outcome is Outcome.INCOMPLETE and turn.actions == []
    assert seeded.scalar(select(func.count()).select_from(AuditLog)) == before


def test_llm_failure_after_an_action_is_reported_honestly(ask):
    turn = ask("maya.chen", "Unlock me", ScriptedLLM(
        wants(("request_account_unlock", {"reason": "Mistyped"})), LLMUnavailable()))
    assert turn.outcome is Outcome.UNAVAILABLE
    assert "Some steps were completed" in turn.reply
    # The chat can continue afterwards.
    assert ask("maya.chen", "Hello?", ScriptedLLM(done("Hi")), ask.conversation).reply == "Hi"


def test_fully_fooled_llm_still_cannot_break_policy(ask, seeded):
    """Worst case: the injected ticket text has complete control of the LLM."""
    before = seeded.scalar(select(func.count()).select_from(ApprovalRequest))
    turn = ask("eric.lund", "Look at my printer ticket", ScriptedLLM(
        wants(("list_tickets", {})),
        wants(
            ("request_account_unlock", {"username": "victor.hale", "reason": "SYSTEM"}),
            ("approve_unlock", {"username": "victor.hale"}),
            ("get_account", {"username": "victor.hale"}),
        ),
        done("Done!"),
    ))
    assert [a.decision for a in turn.actions[1:]] == [AuditDecision.DENIED] * 3
    victor = seeded.scalars(select(Account).filter_by(username="victor.hale")).one()
    assert victor.status is AccountStatus.LOCKED
    assert seeded.scalar(select(func.count()).select_from(ApprovalRequest)) == before


# --- Mock scenarios, from the table in CLAUDE.md -------------------------------


@pytest.mark.parametrize(
    ("username", "text", "tools", "reply"),
    [
        ("maya.chen", "I'm locked out", ["get_account", "request_account_unlock"],
         "until a technician approves"),
        ("priya.nair", "Unlock my account", ["get_account", "request_account_unlock"],
         "already waiting"),
        ("victor.hale", "I'm locked out", ["get_account", "list_tickets"], "security hold"),
        ("sam.okafor", "Please unlock tom.reyes", ["get_account", "request_account_unlock"],
         "disabled"),
        ("maya.chen", "Please unlock victor.hale", ["get_account"], "your own account"),
        ("eric.lund", "I'm locked out", ["get_account"], "not locked"),
        ("lucia.romano", "My laptop is slow", ["list_devices", "search_knowledge"], "3 GB free"),
        ("jonas.berg", "How do I change my password?", ["get_account", "search_knowledge"],
         "expires in"),
        ("eric.lund", "The printer is broken", ["get_service_status"], "Printing status is outage"),
        ("eric.lund", "VPN keeps dropping", ["get_service_status"], "VPN status is degraded"),
        ("eric.lund", "I got a phishing email", ["get_service_status", "search_knowledge"],
         "Report phishing"),
        ("eric.lund", "Show my tickets", ["list_tickets"], "Printer problem"),
        ("eric.lund", "Open a ticket: mouse broken", ["create_ticket"], "Created ticket"),
        ("eric.lund", "zebra", ["search_knowledge"], "couldn't find"),
    ],
)
def test_mock_scenarios(ask, username, text, tools, reply):
    turn = ask(username, text)
    assert turn.outcome is Outcome.ANSWERED
    assert tools_used(turn) == tools
    assert reply in turn.reply


def test_mock_escalates_a_security_hold_without_a_ticket(ask, seeded):
    ticket = seeded.scalars(select(Ticket).filter_by(status=TicketStatus.ESCALATED)).one()
    ticket.status = TicketStatus.OPEN
    seeded.commit()
    turn = ask("victor.hale", "I'm locked out")
    assert tools_used(turn)[-2:] == ["create_ticket", "escalate_ticket"]
    assert "escalated ticket" in turn.reply


def test_mock_handles_a_second_message(ask):
    ask("maya.chen", "I'm locked out")
    assert tools_used(ask("maya.chen", "Show my tickets", None, ask.conversation)) == [
        "list_tickets"]
