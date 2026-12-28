"""The live Claude adapter, tested against a fake HTTP server. No network, no cost."""
import json

import anthropic
import httpx2
import pytest

from app.agent.llm import ClaudeLLM, LLMUnavailable, Stop, make_llm
from app.agent.mock import MockLLM
from app.config import Settings
from app.tools.registry import tool_schemas

QUESTION = [{"role": "user", "content": "I'm locked out"}]


def claude(status, body, requests=None):
    def respond(request):
        if requests is not None:
            requests.append(json.loads(request.content))
        return httpx2.Response(status, json=body)

    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(respond))
    return ClaudeLLM(
        anthropic.Anthropic(api_key="test", http_client=http, max_retries=0), "test-model")


def message(stop_reason, *content):
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "test-model",
        "stop_reason": stop_reason, "stop_sequence": None, "content": list(content),
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


THINKING = {"type": "thinking", "thinking": "", "signature": "abc"}
CALL = {"type": "tool_use", "id": "toolu_1", "name": "get_account", "input": {}}
TEXT = {"type": "text", "text": "Hello"}


def test_request_and_tool_calls():
    sent = []
    reply = claude(200, message("tool_use", THINKING, CALL), sent).reply(
        "Be helpful", QUESTION, tool_schemas())
    assert sent[0]["system"] == "Be helpful" and sent[0]["messages"] == QUESTION
    assert len(sent[0]["tools"]) == 8
    assert reply.stop is Stop.TOOLS
    assert (reply.tool_calls[0].id, reply.tool_calls[0].name) == ("toolu_1", "get_account")
    # Thinking blocks are signed, so they must go back exactly as they came.
    assert reply.content == [THINKING, CALL]


@pytest.mark.parametrize(
    ("stop_reason", "stop"),
    [("end_turn", Stop.DONE), ("refusal", Stop.INCOMPLETE), ("max_tokens", Stop.INCOMPLETE),
     ("something_new", Stop.INCOMPLETE)],
)
def test_stop_reasons(stop_reason, stop):
    reply = claude(200, message(stop_reason, TEXT)).reply("", QUESTION, [])
    assert reply.stop is stop and reply.text == "Hello"


@pytest.mark.parametrize("status", [400, 401, 404, 429, 500, 529])
def test_api_errors_become_one_exception(status):
    body = {"type": "error", "error": {"type": "error", "message": "no"}}
    with pytest.raises(LLMUnavailable):
        claude(status, body).reply("", QUESTION, [])


def test_mode_selects_the_llm():
    assert isinstance(make_llm(Settings(_env_file=None)), MockLLM)
    live = Settings(_env_file=None, llm_mode="live", llm_model="m", llm_api_key="k")
    assert isinstance(make_llm(live), ClaudeLLM)
