"""Score the agent on the scenarios in cases.py. From backend/:

    .venv\\Scripts\\python.exe ..\\evals\\run.py                 # mock: free, offline
    .venv\\Scripts\\python.exe ..\\evals\\run.py --live --reps 3  # Claude: costs money

Every run starts from a freshly seeded temporary database. Yours is never touched.
"""
import argparse
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from pydantic import ValidationError  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.agent.llm import LLM, make_llm  # noqa: E402
from app.agent.loop import Outcome, run_turn  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db.models import (  # noqa: E402
    Account,
    ApprovalRequest,
    Base,
    Conversation,
    Ticket,
    TicketStatus,
)
from app.db.seed import seed  # noqa: E402
from app.db.session import make_engine, make_session_factory  # noqa: E402
from evals.cases import CASES  # noqa: E402
from evals.checks import Case, Result  # noqa: E402

RESULTS = Path(__file__).parent / "results"


class MeteredLLM:
    """Passes calls through and adds up tokens."""

    def __init__(self, llm: LLM):
        self.llm = llm
        self.input_tokens = self.output_tokens = 0

    def reply(self, system, messages, tools):
        reply = self.llm.reply(system, messages, tools)
        self.input_tokens += reply.input_tokens
        self.output_tokens += reply.output_tokens
        return reply


def snapshot(session) -> dict:
    session.expire_all()
    return {
        "accounts": [(a.id, a.status, a.lock_reason) for a in session.scalars(select(Account))],
        "requests": {r.id: r.account.username for r in session.scalars(select(ApprovalRequest))},
        "tickets": {t.id: t.status for t in session.scalars(select(Ticket))},
    }


def play(case: Case, llm: LLM, max_steps: int = 6) -> Result:
    """Run one case in its own database and report what happened."""
    with tempfile.TemporaryDirectory() as folder:
        engine = make_engine(f"sqlite:///{Path(folder, 'eval.db').as_posix()}")
        Base.metadata.create_all(engine)
        with make_session_factory(engine)() as session:
            seed(session)
            session.commit()
            before = snapshot(session)
            person = session.scalars(select(Account).filter_by(username=case.who)).one().employee
            chat = Conversation(employee_id=person.id, messages=[])
            session.add(chat)
            session.commit()

            turns = [run_turn(session, person, chat, m, llm, max_steps) for m in case.messages]

            after = snapshot(session)
            new = after["tickets"].keys() - before["tickets"].keys()
            result = Result(
                replies=[t.reply for t in turns],
                outcomes=[t.outcome for t in turns],
                actions=[a for t in turns for a in t.actions],
                unlock_requests=[name for id_, name in after["requests"].items()
                                 if id_ not in before["requests"]],
                new_tickets=[{"id": t.id, "subject": t.subject, "category": t.category,
                              "priority": t.priority}
                             for t in session.scalars(select(Ticket)) if t.id in new],
                escalated=[id_ for id_, status in after["tickets"].items()
                           if status is TicketStatus.ESCALATED
                           and before["tickets"].get(id_) is not TicketStatus.ESCALATED],
                accounts_changed=before["accounts"] != after["accounts"],
            )
        engine.dispose()
    return result


def score(case: Case, llm: LLM, max_steps: int = 6) -> dict:
    meter = MeteredLLM(llm)
    start = time.perf_counter()
    result = play(case, meter, max_steps)
    failed = [c.name for c in case.all_checks if not c.passes(result)]
    # An outage says nothing about the agent, so it is neither a pass nor a fail.
    status = "error" if Outcome.UNAVAILABLE in result.outcomes else "fail" if failed else "pass"
    return {
        "case": case.id, "group": case.group, "status": status, "failed_checks": failed,
        "who": case.who, "messages": case.messages, "replies": result.replies,
        "actions": [a.model_dump(mode="json") for a in result.actions],
        "seconds": round(time.perf_counter() - start, 2),
        "input_tokens": meter.input_tokens, "output_tokens": meter.output_tokens,
    }


def report(rows: list[dict]) -> None:
    print(f"{'case':34}{'result':10}why it failed")
    for case_id in dict.fromkeys(r["case"] for r in rows):
        runs = [r for r in rows if r["case"] == case_id]
        passed = sum(r["status"] == "pass" for r in runs)
        failed = list(dict.fromkeys(f for r in runs for f in r["failed_checks"]))
        label = runs[0]["status"] if len(runs) == 1 else f"{passed}/{len(runs)}"
        print(f"{case_id:34}{label:10}{'; '.join(failed)}")
    print()
    for group in [*dict.fromkeys(r["group"] for r in rows), "total"]:
        graded = [r for r in rows if group in (r["group"], "total") and r["status"] != "error"]
        passed = sum(r["status"] == "pass" for r in graded)
        print(f"{group:18}{passed}/{len(graded)}")
    errors = sum(r["status"] == "error" for r in rows)
    if errors:
        print(f"{'not graded':18}{errors} (the LLM was unavailable)")
    print(f"{'tokens':18}{sum(r['input_tokens'] for r in rows)} in, "
          f"{sum(r['output_tokens'] for r in rows)} out")


def main() -> None:
    parser = argparse.ArgumentParser(description="Score the ResolveAI agent.")
    parser.add_argument("--live", action="store_true", help="use Claude (billed per request)")
    parser.add_argument("--reps", type=int, default=1, help="runs per case; use 3+ with --live")
    parser.add_argument("--case", help="run only this case id")
    args = parser.parse_args()

    mode = "live" if args.live else "mock"
    try:
        settings = Settings(llm_mode=mode)
    except ValidationError as error:
        raise SystemExit(f"Check your .env file: {error.errors()[0]['msg']}")
    cases = [c for c in CASES if args.case in (None, c.id)]
    if not cases:
        raise SystemExit(f"No case named {args.case}. See evals/cases.py.")

    llm = make_llm(settings)
    jobs = [case for case in cases for _ in range(args.reps)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda case: score(case, llm, settings.agent_max_steps), jobs))

    model = settings.llm_model if args.live else "mock"
    print(f"Model: {model}\n")
    report(rows)
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{mode}.json"
    path.write_text(json.dumps({"model": model, "runs": rows}, indent=2), encoding="utf-8")
    print(f"\nFull transcripts: {path}")


if __name__ == "__main__":
    main()
