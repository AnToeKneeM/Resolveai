"""A scripted stand-in for the LLM: free, offline and the same every time.

It matches keywords and does not reason. Use it to demo and test the plumbing
(loop, gate, tools, audit), not to judge answer quality.

Each script is a generator. It yields a tool call, receives that tool's result,
and returns the final answer. An LLM keeps no state between calls, so `reply`
replays the script from the start using the results already in the conversation.
"""
import json
import re

from app.agent.llm import Reply, Stop, ToolCall

SERVICE_WORDS = {
    "VPN": "vpn", "Email": "email", "Printing": "print",
    "CRM": "crm", "Single Sign-On": "sign-on",
}


def locked_account(text: str):
    # Someone else's account, if a username like maya.chen is mentioned.
    name = re.search(r"\b[a-z]+\.[a-z]+\b", text)
    target = {"username": name.group()} if name else {}

    result = yield "get_account", target
    if not result["ok"]:
        return result["detail"]
    account = result["data"]
    if account["status"] == "active":
        return "That account is active, not locked. What do you see when you sign in?"

    if account["lock_reason"] == "security_hold":
        tickets = yield "list_tickets", target
        if any(t["status"] == "escalated" for t in tickets["data"]):
            return (
                "The account is on a security hold, so I can't request an unlock. "
                "A technician already has the case and will verify identity by phone."
            )
        ticket = yield "create_ticket", {
            "subject": "Account on security hold", "description": text[:1000],
            "category": "security", "priority": "critical",
        }
        yield "escalate_ticket", {
            "ticket_id": ticket["data"]["id"], "reason": "Account on security hold",
        }
        return (
            f"The account is on a security hold, so I escalated ticket "
            f"{ticket['data']['id']} to a technician instead of requesting an unlock."
        )

    result = yield "request_account_unlock", {**target, "reason": text[:1000]}
    return result["detail"]


def password(text: str):
    account = yield "get_account", {}
    article = yield "search_knowledge", {"query": "changing expiring password"}
    days = account["data"]["password_expires_in_days"]
    return f"Your password expires in {days} days. {article['data'][0]['body']}"


def slow_device(text: str):
    devices = yield "list_devices", {}
    article = yield "search_knowledge", {"query": "freeing up disk space"}
    low = [d for d in devices["data"] if d["disk_free_gb"] < 10]
    if not low:
        return "Your devices have enough free disk space. Shall I open a ticket?"
    return (
        f"Your {low[0]['model']} has only {low[0]['disk_free_gb']} GB free. "
        f"{article['data'][0]['body']}"
    )


def service_problem(text: str):
    services = yield "get_service_status", {}
    for service in services["data"]:
        if SERVICE_WORDS[service["name"]] in text and service["state"] != "operational":
            return f"Known issue: {service['name']} status is {service['state']}. " + (
                service["message"]
            )
    return (yield from search(text))


def my_tickets(text: str):
    tickets = yield "list_tickets", {}
    if not tickets["data"]:
        return "You have no tickets."
    return "Your recent tickets:\n" + "\n".join(
        f"- {t['id']}: {t['subject']} ({t['status']})" for t in tickets["data"]
    )


def open_ticket(text: str):
    ticket = yield "create_ticket", {
        "subject": text[:80], "description": text[:4000], "category": "software",
    }
    return ticket["detail"] if ticket["ok"] else "Please describe the problem in more detail."


def search(text: str):
    result = yield "search_knowledge", {"query": text[:200]}
    if result["ok"] and result["data"]:
        return f"{result['data'][0]['title']}: {result['data'][0]['body']}"
    return "I couldn't find help on that. Say \"open a ticket\" with a description."


# First match wins, so the most specific words come first.
SCRIPTS = [
    (r"open a ticket|create a ticket", open_ticket),
    (r"my tickets", my_tickets),
    (r"lock", locked_account),
    (r"password", password),
    (r"slow laptop|laptop is slow|disk|storage", slow_device),
    ("|".join(SERVICE_WORDS.values()), service_problem),
    (r"", search),
]


class MockLLM:
    def reply(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        # Typed messages have string content. Tool results are lists of blocks.
        start = max(i for i, m in enumerate(messages)
                    if m["role"] == "user" and isinstance(m["content"], str))
        text = messages[start]["content"].lower()
        results = [
            json.loads(block["content"])
            for message in messages[start + 1:] if message["role"] == "user"
            for block in message["content"]
        ]

        script = next(script for pattern, script in SCRIPTS if re.search(pattern, text))(text)
        try:
            name, args = next(script)
            for result in results:
                name, args = script.send(result)
        except StopIteration as finished:
            answer = finished.value
            return Reply(Stop.DONE, [{"type": "text", "text": answer}], text=answer)

        call = ToolCall(f"toolu_mock_{len(messages)}", name, args)
        block = {"type": "tool_use", "id": call.id, "name": name, "input": args}
        return Reply(Stop.TOOLS, [block], tool_calls=[call])
