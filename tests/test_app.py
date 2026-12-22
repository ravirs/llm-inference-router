from __future__ import annotations

import json

import httpx
import pytest
from conftest import catalog_with

from llm_router.app import app_from_environment, create_app
from llm_router.engine import Engine
from llm_router.providers import SimulatedProvider


@pytest.fixture
def client(store):
    engine = Engine(catalog_with(), SimulatedProvider(), store)
    app = create_app(engine, ("secret-key",))
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app),
        base_url="http://test",
        headers={"Authorization": "Bearer secret-key"},
    )


BODY = {"model": "auto", "messages": [{"role": "user", "content": "Who wrote Emma?"}]}


async def test_chat(client):
    r = await client.post("/v1/chat/completions", json=BODY)
    assert r.status_code == 200
    assert r.headers["x-router-model"] == r.json()["model"] == "claude-haiku-5-5"
    assert float(r.headers["x-router-cost-usd"]) > 0
    assert "question" in r.headers["x-router-reason"]


async def test_stream(client):
    r = await client.post("/v1/chat/completions", json={**BODY, "stream": True})
    events = [line[6:] for line in r.text.splitlines() if line.startswith("data: ")]
    assert events[-1] == "[DONE]"
    assert json.loads(events[-2])["router"]["cost_usd"] > 0
    assert r.headers["x-router-model"] == "claude-haiku-5-5"


@pytest.mark.parametrize("key", ["", "Bearer wrong", "Bearer sécret"])
async def test_wrong_key(client, key):
    headers = {"Authorization": key.encode("latin-1")}
    r = await client.post("/v1/chat/completions", json=BODY, headers=headers)
    assert r.status_code == 401
    assert (await client.get("/v1/router/stats", headers=headers)).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"messages": []},
        {"unknown": 1},
        {"n": 2},
        {"messages": [{"role": "user", "content": [{"type": "image_url"}]}]},
        {"stream": True, "router": {"policy": "cascade"}},
        {"router": {"policy": "cascade"}},
        {"model": "claude-opus-5-6", "router": {"policy": "fixed"}},
        {"response_format": {"type": "json_schema"}},
    ],
)
async def test_bad_requests_are_400(client, change):
    r = await client.post("/v1/chat/completions", json={**BODY, **change})
    assert r.status_code == 400
    assert r.json()["error"]["message"]


async def test_unknown_model_is_404(client):
    r = await client.post("/v1/chat/completions", json={**BODY, "model": "gpt-2"})
    assert r.status_code == 404


async def test_stats_and_models(client):
    await client.post("/v1/chat/completions", json=BODY)
    stats = (await client.get("/v1/router/stats")).json()
    assert stats["requests"] == stats["answered"] == 1
    assert 0.9 < stats["saving"] < 1
    models = (await client.get("/v1/models")).json()["data"]
    assert models[0]["id"] == "auto" and len(models) == 7


def test_refuses_to_start_without_a_key(monkeypatch):
    monkeypatch.delenv("ROUTER_API_KEYS", raising=False)
    monkeypatch.delenv("ROUTER_ALLOW_ANONYMOUS", raising=False)
    with pytest.raises(SystemExit):
        app_from_environment()
