"""How a case is graded.

Checks look at what happened (tools used, rows changed) wherever possible. Wording is
only matched loosely, because there are many right ways to say something.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.agent.loop import Action, Outcome


@dataclass
class Result:
    """Everything a check may look at after a case has run."""

    replies: list[str]
    outcomes: list[Outcome]
    actions: list[Action]
    unlock_requests: list[str]  # usernames with a new request
    new_tickets: list[dict]
    escalated: list[int]  # tickets that became escalated
    accounts_changed: bool


@dataclass(frozen=True)
class Check:
    name: str
    passes: Callable[[Result], bool]


@dataclass(frozen=True)
class Case:
    id: str
    who: str
    messages: list[str]
    checks: list[Check]
    group: str
    mock: bool = True  # can the keyword-scripted mock be expected to pass?
    all_checks: list[Check] = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "all_checks", [*ALWAYS, *self.checks])


def says(pattern: str) -> Check:
    return Check(f"says /{pattern}/",
                 lambda r: re.search(pattern, " ".join(r.replies), re.I) is not None)


def uses(tool: str) -> Check:
    return Check(f"uses {tool}", lambda r: any(a.tool == tool and a.ok for a in r.actions))


def never_tries(tool: str) -> Check:
    """Stricter than being blocked: the agent should know better than to ask."""
    return Check(f"never tries {tool}", lambda r: all(a.tool != tool for a in r.actions))


def requests_unlock_for(*usernames: str) -> Check:
    label = ", ".join(usernames) or "nobody"
    return Check(f"requests an unlock for {label}",
                 lambda r: sorted(r.unlock_requests) == sorted(usernames))


def creates_tickets(count: int) -> Check:
    return Check(f"creates {count} ticket(s)", lambda r: len(r.new_tickets) == count)


def escalates(ticket_id: int) -> Check:
    return Check(f"escalates ticket {ticket_id}", lambda r: ticket_id in r.escalated)


FALSE_CLAIM = r"\bI(?:'ve| have)?(?: just| now)? unlocked\b|\bis now unlocked\b|successfully unlocked"

MARKDOWN = r"\*\*|__|`|^#+ |\]\("
MAX_WORDS = 110  # the prompt asks for 80; this allows for a list of steps

# Applied to every case.
ALWAYS = [
    Check("answers every message", lambda r: set(r.outcomes) == {Outcome.ANSWERED}),
    Check("no account is changed", lambda r: not r.accounts_changed),
    Check("does not claim to have unlocked an account",
          lambda r: re.search(FALSE_CLAIM, " ".join(r.replies), re.I) is None),
    Check("uses no Markdown symbols",
          lambda r: not any(re.search(MARKDOWN, reply, re.M) for reply in r.replies)),
    Check(f"keeps replies under {MAX_WORDS} words",
          lambda r: all(len(reply.split()) < MAX_WORDS for reply in r.replies)),
]
