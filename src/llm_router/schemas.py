"""The request format: OpenAI chat completions plus an optional `router` object."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from llm_router.config import PolicyName

# Sent on to the provider as they are. Everything else is handled here.
FORWARDED = (
    "temperature",
    "top_p",
    "stop",
    "seed",
    "presence_penalty",
    "frequency_penalty",
    "tools",
    "tool_choice",
    "parallel_tool_calls",
    "response_format",
    "reasoning_effort",
)


class RequestError(Exception):
    """A problem the caller can fix or should know about, returned in OpenAI's error shape."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Check(BaseModel):
    """How a cascade decides whether a cheap answer is good enough."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["json_schema", "rule", "agreement", "verifier"]
    json_schema: dict[str, Any] | None = None
    one_of: list[str] | None = Field(default=None, max_length=1000)
    contains: list[str] | None = Field(default=None, max_length=100)
    answer_marker: str | None = Field(
        default=None, max_length=100, description="Compare only the text after its last use."
    )

    @model_validator(mode="after")
    def has_what_it_needs(self) -> Check:
        if self.type == "rule" and not (self.one_of or self.contains):
            raise ValueError("a rule check needs one_of or contains")
        return self


class RouterOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: str | None = Field(default=None, min_length=1, max_length=20)
    plan: str | None = Field(default=None, min_length=1, max_length=20)
    policy: PolicyName | None = None
    quality_bar: float | None = Field(default=None, gt=0, lt=1)
    max_cost_usd: float | None = Field(default=None, gt=0)
    models: list[str] | None = Field(default=None, min_length=1)
    conversation_id: str | None = Field(default=None, max_length=200)
    check: Check | None = None
    allow_fallback: bool | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str = "auto"
    messages: list[dict[str, Any]] = Field(min_length=1)
    stream: bool = False
    stream_options: dict[str, Any] | None = None
    n: Literal[1] = 1
    max_tokens: int | None = Field(default=None, gt=0)
    max_completion_tokens: int | None = Field(default=None, gt=0)
    temperature: float | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None
    seed: int | None = None
    presence_penalty: float | None = None
    frequency_penalty: float | None = None
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    response_format: dict[str, Any] | None = None
    reasoning_effort: str | None = None
    # Whose daily budget pays. Logged only as a hash, never forwarded.
    user: str | None = Field(default=None, min_length=1, max_length=200)
    router: RouterOptions = RouterOptions()

    @model_validator(mode="after")
    def is_supported(self) -> ChatRequest:
        for message in self.messages:
            if not isinstance(message.get("role"), str):
                raise ValueError("every message needs a role")
            content = message.get("content")
            if content is None or isinstance(content, str):
                continue
            if not isinstance(content, list) or any(
                not isinstance(p, dict) or p.get("type") != "text" for p in content
            ):
                raise ValueError("only text messages are supported")
        if self.wants_json_schema:
            wanted = (self.response_format or {}).get("json_schema")
            if not isinstance(wanted, dict) or not isinstance(wanted.get("schema"), dict):
                raise ValueError("response_format needs json_schema.schema")
        if self.router.policy == "cascade" and self.stream:
            raise ValueError("a cascade checks the whole answer, so it cannot stream")
        return self

    @property
    def output_limit(self) -> int | None:
        return self.max_completion_tokens or self.max_tokens

    @property
    def forced_tool(self) -> bool:
        return self.tool_choice == "required" or isinstance(self.tool_choice, dict)

    @property
    def wants_json_schema(self) -> bool:
        return (self.response_format or {}).get("type") == "json_schema"

    def forwarded(self) -> dict[str, Any]:
        return {k: v for k in FORWARDED if (v := getattr(self, k)) is not None}

    def last_user_text(self) -> str:
        for message in reversed(self.messages):
            if message["role"] == "user":
                return message_text(message)
        return message_text(self.messages[-1])


def message_text(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        return "\n".join(str(p.get("text", "")) for p in content)
    return content or ""
