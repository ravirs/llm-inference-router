"""What is really sent to each provider, captured by a local server. Nothing leaves the machine."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest
from conftest import catalog_with

from llm_router.providers import LiteLLMProvider, ProviderError

MODELS = catalog_with().models
SCHEMA = {
    "type": "object",
    "properties": {"a": {"type": "string"}},
    "required": ["a"],
    "additionalProperties": False,
}
CLAUDE = {
    "id": "m",
    "type": "message",
    "role": "assistant",
    "model": "m",
    "content": [{"type": "text", "text": "hi"}],
    "stop_reason": "end_turn",
    "usage": {
        "input_tokens": 10,
        "output_tokens": 3,
        "cache_read_input_tokens": 5,
        "cache_creation_input_tokens": 2,
    },
}
GPT = {
    "id": "c",
    "object": "chat.completion",
    "created": 1,
    "model": "m",
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": "hi"}, "finish_reason": "stop"}
    ],
    "usage": {
        "prompt_tokens": 17,
        "completion_tokens": 3,
        "total_tokens": 20,
        "prompt_tokens_details": {"cached_tokens": 5},
    },
}

# LiteLLM uses OpenAI's Responses API when a request has both tools and reasoning effort.
RESPONSES = {
    "id": "r",
    "object": "response",
    "created_at": 1,
    "status": "completed",
    "model": "m",
    "output": [
        {
            "id": "o",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": "hi", "annotations": []}],
        }
    ],
    "usage": {"input_tokens": 17, "output_tokens": 3, "total_tokens": 20},
}


@pytest.fixture
def wire(monkeypatch):
    class Capture(BaseHTTPRequestHandler):
        sent: ClassVar[list[dict]] = []
        status = 200

        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            Capture.sent.append(body)
            reply = {"completions": GPT, "responses": RESPONSES}.get(
                self.path.rsplit("/", 1)[-1], CLAUDE
            )
            if Capture.status != 200:
                reply = {"error": {"type": "error", "message": "no"}}
            data = json.dumps(reply).encode()
            self.send_response(Capture.status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = HTTPServer(("127.0.0.1", 0), Capture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_BASE"):
        monkeypatch.setenv(name, url)
    for name in ("OPENAI_BASE_URL", "OPENAI_API_BASE"):
        monkeypatch.setenv(name, f"{url}/v1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    yield Capture
    server.shutdown()
    server.server_close()


def body(**extra):
    return {"messages": [{"role": "user", "content": "q"}], "max_tokens": 100, **extra}


@pytest.mark.parametrize("name", MODELS)
async def test_plain_request_drops_sampling_the_model_refuses(wire, name):
    model = MODELS[name]
    reply = await LiteLLMProvider().complete(name, model, body(temperature=0.2, top_p=0.5))
    assert reply["choices"][0]["message"]["content"] == "hi"
    assert reply["usage"]["prompt_tokens"] == 17
    assert reply["usage"]["prompt_tokens_details"]["cached_tokens"] == 5
    [sent] = wire.sent
    assert sent["model"] == name
    assert "temperature" not in sent and "top_p" not in sent
    limit = "max_tokens" if model.provider == "anthropic" else "max_completion_tokens"
    assert sent[limit] == 100


@pytest.mark.parametrize("name", MODELS)
async def test_schema_effort_and_tools_use_native_fields(wire, name):
    wanted = {"type": "json_schema", "json_schema": {"name": "x", "schema": SCHEMA}}
    tool = {"type": "function", "function": {"name": "f", "parameters": {"type": "object"}}}
    await LiteLLMProvider().complete(
        name,
        MODELS[name],
        body(response_format=wanted, reasoning_effort="low", tools=[tool], tool_choice="auto"),
    )
    [sent] = wire.sent
    assert len(sent["tools"]) == 1
    if MODELS[name].provider == "anthropic":
        assert sent["output_config"] == {
            "effort": "low",
            "format": {"type": "json_schema", "schema": SCHEMA},
        }
        assert sent["tool_choice"] == {"type": "auto"}
    else:
        assert sent["reasoning"]["effort"] == "low"
        assert sent["text"]["format"]["schema"] == SCHEMA


@pytest.mark.parametrize("name", ["claude-haiku-5-5", "gpt-6-luna"])
@pytest.mark.parametrize("status", [400, 401, 429, 500, 529])
async def test_provider_errors_keep_their_status(wire, name, status):
    wire.status = status
    with pytest.raises(ProviderError) as error:
        await LiteLLMProvider().complete(name, MODELS[name], body())
    # LiteLLM reports 529, Claude's "overloaded", as 500. Both mean retry, then fail over.
    assert error.value.status == (500 if status == 529 and "claude" in name else status)
    assert error.value.worth_retrying == (status in (429, 500, 529))
    assert len(wire.sent) == 1  # The router does the retrying, not the library.


async def test_claude_reasoning_is_not_sent_to_openai(wire):
    history = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "a", "thinking_blocks": [{"type": "thinking"}]},
        {"role": "user", "content": "q2"},
    ]
    request = {"messages": history, "max_tokens": 10}
    await LiteLLMProvider().complete("gpt-6-luna", MODELS["gpt-6-luna"], request)
    assert "thinking_blocks" not in wire.sent[0]["messages"][1]


async def test_unreachable_provider(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("OPENAI_API_BASE", "http://127.0.0.1:9/v1")
    with pytest.raises(ProviderError) as error:
        await LiteLLMProvider().complete("gpt-6-luna", MODELS["gpt-6-luna"], body())
    assert not error.value.callers_fault  # So the router moves on to another provider.
