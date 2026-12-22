"""Calls to model providers: real ones through LiteLLM, or simulated ones for tests and demos."""

from __future__ import annotations

import asyncio
import os
import zlib
from collections.abc import AsyncIterator
from typing import Any, Protocol

from llm_router.config import Model
from llm_router.schemas import FORWARDED


class ProviderError(Exception):
    def __init__(self, status: int | None, message: str) -> None:
        super().__init__(message)
        self.status = status  # None means the provider could not be reached.

    @property
    def callers_fault(self) -> bool:
        """The same request would fail anywhere, so trying another model is pointless."""
        return self.status in (400, 413, 422)

    @property
    def worth_retrying(self) -> bool:
        return self.status == 429 or (self.status is not None and self.status >= 500)


class Provider(Protocol):
    async def complete(self, name: str, model: Model, body: dict[str, Any]) -> dict[str, Any]: ...

    def stream(
        self, name: str, model: Model, body: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any]]: ...


KEY_VARIABLES = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


def prepare_body(model: Model, body: dict[str, Any]) -> dict[str, Any]:
    """Adapt one request to one model."""
    out = {k: v for k, v in body.items() if k not in model.drop_params}
    if model.provider == "anthropic":
        # Use Claude's own fields. LiteLLM imitates JSON schemas with a tool call on Claude
        # models it does not know yet, which only asks for the format instead of enforcing it.
        native: dict[str, Any] = {}
        if (out.get("response_format") or {}).get("type") == "json_schema":
            wanted = out.pop("response_format")["json_schema"]
            native["format"] = {"type": "json_schema", "schema": wanted["schema"]}
        if effort := out.pop("reasoning_effort", None):
            native["effort"] = effort
        if native:
            out["output_config"] = native
    else:
        # Claude's reasoning blocks mean nothing to another provider, which may reject them.
        out["messages"] = [
            {k: v for k, v in m.items() if k not in ("thinking_blocks", "reasoning_content")}
            for m in body["messages"]
        ]
    return out


class LiteLLMProvider:
    def __init__(self) -> None:
        # Use the bundled price list: no network call at import. Costs come from our catalogue.
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm

        litellm.telemetry = False
        litellm.suppress_debug_info = True
        self._litellm = litellm

    async def _call(self, model: Model, body: dict[str, Any], **extra: Any) -> Any:
        if model.provider == "openai":
            # Otherwise LiteLLM refuses these for models newer than its own list.
            extra["allowed_openai_params"] = [k for k in FORWARDED if k in body]
        try:
            return await self._litellm.acompletion(
                model=model.api_model, num_retries=0, max_retries=0, **body, **extra
            )
        except Exception as error:
            raise self._translate(error) from error

    @staticmethod
    def _translate(error: Exception) -> ProviderError:
        status = getattr(error, "status_code", None)
        name = type(error).__name__
        if name in ("APIConnectionError", "Timeout"):
            status = None
        # Only the error's type is kept: provider messages can quote the prompt.
        return ProviderError(status if isinstance(status, int) else None, name)

    async def complete(self, name: str, model: Model, body: dict[str, Any]) -> dict[str, Any]:
        response = await self._call(model, prepare_body(model, body))
        return response.model_dump(exclude_none=True)

    async def stream(
        self, name: str, model: Model, body: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any]]:
        chunks = await self._call(
            model,
            prepare_body(model, body),
            stream=True,
            stream_options={"include_usage": True},
        )
        try:
            async for chunk in chunks:
                yield chunk.model_dump(exclude_none=True)
        except ProviderError:
            raise
        except Exception as error:
            raise self._translate(error) from error


class SimulatedProvider:
    """Canned answers with realistic token counts. Costs nothing and needs no key.

    Set `down` to provider names to simulate an outage.
    """

    def __init__(self, down: set[str] | None = None, delay: float = 0.0) -> None:
        self.down = down if down is not None else set()
        self.delay = delay

    def _answer(self, name: str, model: Model, body: dict[str, Any]) -> tuple[str, dict]:
        if model.provider in self.down:
            raise ProviderError(503, "simulated outage")
        prompt = str(body["messages"][-1].get("content", ""))
        text = f"[simulated {name}] Received {len(prompt)} characters."
        usage = {
            "prompt_tokens": max(sum(len(str(m.get("content"))) for m in body["messages"]) // 4, 1),
            "completion_tokens": 40 + zlib.crc32(f"{name}{prompt}".encode()) % 200,
        }
        return text, usage

    async def complete(self, name: str, model: Model, body: dict[str, Any]) -> dict[str, Any]:
        await asyncio.sleep(self.delay)
        text, usage = self._answer(name, model, body)
        return {
            "id": "chatcmpl-simulated",
            "object": "chat.completion",
            "created": 0,
            "model": name,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
            ],
            "usage": usage,
        }

    async def stream(
        self, name: str, model: Model, body: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any]]:
        await asyncio.sleep(self.delay)
        text, usage = self._answer(name, model, body)
        base = {
            "id": "chatcmpl-simulated",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": name,
        }
        for word in text.split(" "):
            delta = {"role": "assistant", "content": word + " "}
            yield {**base, "choices": [{"index": 0, "delta": delta}]}
        yield {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        yield {**base, "choices": [], "usage": usage}


def configured_providers() -> set[str]:
    return {name for name, variable in KEY_VARIABLES.items() if os.environ.get(variable)}
