"""The interface every LLM implements, and the live Claude version.

The agent loop only sees `LLM.reply`, so it cannot tell mock and live apart.
"""
import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

import anthropic

from app.config import Settings

logger = logging.getLogger(__name__)


class Stop(StrEnum):
    DONE = "done"  # final answer
    TOOLS = "tools"  # wants tool results before continuing
    INCOMPLETE = "incomplete"  # refused or cut off: its tool calls must not run


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass(frozen=True)
class Reply:
    stop: Stop
    content: list[dict]  # raw blocks, sent back unchanged on the next step
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0  # including cached tokens
    output_tokens: int = 0


class LLMUnavailable(Exception):
    pass


class LLM(Protocol):
    def reply(self, system: str, messages: list[dict], tools: list[dict]) -> Reply: ...


class ClaudeLLM:
    def __init__(self, client: anthropic.Anthropic, model: str):
        self.client = client
        self.model = model

    def reply(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=messages,
                tools=tools,
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},  # each step resends the history
                # If a safety classifier declines, retry on a fallback model server-side.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (anthropic.APIConnectionError, anthropic.RateLimitError) as error:
            logger.warning("Claude temporarily unavailable: %s", type(error).__name__)
            raise LLMUnavailable from error
        except anthropic.APIStatusError as error:
            # 4xx here usually means a wrong key or model name, so make it easy to spot.
            logger.error("Claude API error %s: %s", error.status_code, error.message)
            raise LLMUnavailable from error

        stop = {"end_turn": Stop.DONE, "tool_use": Stop.TOOLS}.get(
            response.stop_reason, Stop.INCOMPLETE
        )
        usage = response.usage
        return Reply(
            stop=stop,
            content=[block.to_dict(mode="json") for block in response.content],
            text="\n".join(b.text for b in response.content if b.type == "text").strip(),
            tool_calls=[
                ToolCall(b.id, b.name, b.input)
                for b in response.content
                if b.type == "tool_use"
            ],
            input_tokens=usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0),
            output_tokens=usage.output_tokens,
        )


def make_llm(settings: Settings) -> LLM:
    if settings.llm_mode == "mock":
        from app.agent.mock import MockLLM

        return MockLLM()
    client = anthropic.Anthropic(
        api_key=settings.llm_api_key.get_secret_value(),
        timeout=settings.llm_timeout_seconds,
        max_retries=1,  # someone is waiting for the answer
    )
    return ClaudeLLM(client, settings.llm_model)
