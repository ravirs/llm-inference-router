from __future__ import annotations

import asyncio
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from llm_router.config import Catalog, load_catalog
from llm_router.engine import Engine
from llm_router.providers import ProviderError
from llm_router.schemas import ChatRequest
from llm_router.store import Store, metadata

ROOT = Path(__file__).parent.parent


class ScriptedProvider:
    """Replies per model: text, an exception, or a list used one per call."""

    def __init__(self, replies: dict[str, Any] | None = None) -> None:
        self.replies = replies or {}
        self.calls: list[str] = []
        self.bodies: list[dict[str, Any]] = []
        self.usage = {"prompt_tokens": 1000, "completion_tokens": 500}
        self.closed = 0
        self.delay = 0.0

    def _next(self, name: str) -> Any:
        reply = self.replies.get(name, f"answer from {name}")
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        return reply

    async def complete(self, name, model, body):
        self.calls.append(name)
        self.bodies.append(body)
        await asyncio.sleep(self.delay)
        reply = self._next(name)
        if isinstance(reply, Exception):
            raise reply
        return {
            "id": "x",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}}],
            "usage": dict(self.usage),
        }

    async def stream(self, name, model, body):
        self.calls.append(name)
        self.bodies.append(body)
        reply = self._next(name)
        if isinstance(reply, Exception):
            raise reply
        try:
            for word in reply.split():
                if word == "BREAK":
                    raise ProviderError(None, "cut off")
                yield {"id": "x", "choices": [{"index": 0, "delta": {"content": word + " "}}]}
            yield {"id": "x", "choices": [], "usage": dict(self.usage)}
        finally:
            self.closed += 1


def catalog_with(**changes: dict[str, Any]) -> Catalog:
    """The shipped catalogue with some sections changed."""
    data = load_catalog(ROOT / "config/catalog.yaml").model_dump()
    for section, values in changes.items():
        data[section].update(values)
    return Catalog.model_validate(data)


def ask(text: str = "Who wrote Emma?", **fields: Any) -> ChatRequest:
    fields.setdefault("messages", [{"role": "user", "content": text}])
    return ChatRequest.model_validate(fields)


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest.fixture
def store() -> Iterator[Store]:
    """In-memory SQLite, or the Postgres named in TEST_DATABASE_URL, emptied first."""
    store = Store(os.environ.get("TEST_DATABASE_URL", "sqlite://"))
    with store.engine.begin() as db:
        for table in metadata.tables.values():
            db.execute(table.delete())
    yield store
    store.engine.dispose()


@pytest.fixture
def engine(provider, store) -> Engine:
    return Engine(catalog_with(limits={"retries": 0}), provider, store)


def rows(store: Store) -> list[dict[str, Any]]:
    from llm_router.store import requests

    with store.engine.connect() as db:
        return [dict(r._mapping) for r in db.execute(requests.select().order_by("created"))]
