"""Task and plan routing, per-user budgets, and policy changes while running."""

from __future__ import annotations

import sys

import httpx
import pytest
import sqlalchemy as sa
import yaml
from conftest import ROOT, ScriptedProvider, ask, catalog_with, rows

from llm_router import cli
from llm_router.app import create_app
from llm_router.config import Catalog, load_catalog
from llm_router.engine import Engine
from llm_router.providers import ProviderError
from llm_router.reload import LiveEngine
from llm_router.schemas import RequestError
from llm_router.store import Store, metadata

HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"


def tagged(task=None, plan=None, text="Who wrote Emma?", **fields):
    options = {k: v for k, v in {"task": task, "plan": plan}.items() if v}
    return ask(text, router={**options, **fields.pop("router", {})}, **fields)


# Routing table


@pytest.mark.parametrize(
    ("task", "plan", "model"),
    [
        ("concept", "free", HAIKU),
        ("concept", "paid", HAIKU),
        ("code_review", "free", HAIKU),
        ("code_review", "paid", SONNET),
        ("system_design", "free", SONNET),
        ("system_design", "paid", OPUS),
        ("system_design", None, SONNET),  # The default plan is free.
        (None, "paid", SONNET),
        ("typo", "paid", SONNET),
    ],
)
async def test_table_decides(engine, store, task, plan, model):
    reply = await engine.complete(tagged(task, plan))
    assert reply["model"] == model
    row = rows(store)[0]
    assert (row["policy"], row["plan"]) == ("table", plan or "free")
    assert row["catalog_version"] == reply["router"]["policy_version"]


async def test_unlisted_task_is_explained(engine):
    reply = await engine.complete(tagged("typo", "free"))
    assert "no policy for task typo" in reply["router"]["reason"]


async def test_untagged_requests_route_as_before(engine):
    reply = await engine.complete(ask())
    assert reply["router"]["policy"] == "fixed"


async def test_a_tag_works_with_an_explicit_policy(engine):
    reply = await engine.complete(tagged("concept", router={"policy": "fixed"}))
    assert reply["router"]["policy"] == "fixed" and reply["model"] == HAIKU


async def test_unknown_plan_is_refused(engine):
    with pytest.raises(RequestError, match="unknown plan pro"):
        await engine.complete(tagged("concept", "pro"))


async def test_named_backup_answers_first(provider, engine):
    # Without the backup named in the table, another provider's strongest close match would go.
    provider.replies[SONNET] = ProviderError(503, "down")
    data = engine.catalog.model_dump()
    data["routing"]["tasks"]["system_design"]["backup"] = "gpt-6-luna"
    engine = Engine(Catalog.model_validate(data), provider, engine.store)
    reply = await engine.complete(tagged("system_design", "free"))
    assert reply["model"] == "gpt-6-luna"


async def test_task_change_moves_a_conversation_and_same_task_does_not(engine, provider):
    talk = {"router": {"conversation_id": "c1"}}
    assert (await engine.complete(tagged("concept", "paid", **talk)))["model"] == HAIKU
    assert (await engine.complete(tagged("system_design", "paid", **talk)))["model"] == OPUS
    provider.replies[OPUS] = [ProviderError(503, "down"), "back"]
    moved = (await engine.complete(tagged("system_design", "paid", **talk)))["model"]
    assert moved == "gpt-6.3-astra"
    assert (await engine.complete(tagged("system_design", "paid", **talk)))["model"] == moved


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["routing"]["tasks"].pop("unknown"),
        lambda d: d["routing"]["tasks"]["concept"]["plans"].pop("paid"),
        lambda d: d["routing"]["tasks"]["concept"].update(backup="gpt-2"),
        lambda d: d.update(default_plan="gold"),
    ],
)
def test_broken_tables_are_refused(change):
    data = load_catalog(ROOT / "config/catalog.yaml").model_dump()
    change(data)
    with pytest.raises(ValueError):
        Catalog.model_validate(data)


# Budgets per user. One scripted Opus call costs 1000 x $4 + 500 x $20 per million = $0.014.


def with_plan(provider, store, **plan) -> Engine:
    plans = {"paid": {"user_daily_budget_usd": 0.015, **plan}}
    return Engine(catalog_with(plans=plans, limits={"retries": 0}), provider, store)


async def test_user_over_budget_gets_the_cheapest_model_and_others_do_not(provider, store):
    engine = with_plan(provider, store)
    models = [
        (await engine.complete(tagged("system_design", "paid", user=u)))["model"]
        for u in ("ann", "ann", "bob")
    ]
    assert models == [OPUS, HAIKU, OPUS]
    assert "this user's daily budget" in rows(store)[1]["reason"]


async def test_user_budget_can_refuse_and_survives_a_restart(provider, store):
    await with_plan(provider, store).complete(tagged("system_design", "paid", user="ann"))
    engine = with_plan(provider, store, on_budget="stop")
    with pytest.raises(RequestError, match="this user") as refused:
        await engine.complete(tagged("system_design", "paid", user="ann"))
    assert refused.value.status == 429
    assert engine.budget._accounts[None].reserved == 0


async def test_downgraded_user_is_stopped_in_the_end(provider, store):
    engine = with_plan(provider, store)
    with pytest.raises(RequestError, match="this user"):
        for _ in range(100):
            await engine.complete(tagged("system_design", "paid", user="ann"))
    assert store.spent(rows(store)[0]["day"]) <= 0.015 * 1.2


async def test_same_user_name_under_two_keys_is_two_users(provider, store):
    engine = with_plan(provider, store)
    for caller in ("app-1", "app-2"):
        reply = await engine.complete(tagged("system_design", "paid", user="ann"), caller)
        assert reply["model"] == OPUS
    assert "ann" not in str(rows(store))


async def test_streams_count_toward_the_user(provider, store):
    engine = with_plan(provider, store)
    _, chunks = await engine.stream(tagged("system_design", "paid", user="ann", stream=True))
    async for _ in chunks:
        pass
    assert (await engine.complete(tagged("system_design", "paid", user="ann")))["model"] == HAIKU
    assert all(a.reserved == pytest.approx(0) for a in engine.budget._accounts.values())


# Policy changes while running


@pytest.fixture
def live(tmp_path, store):
    path = tmp_path / "catalog.yaml"
    path.write_text((ROOT / "config/catalog.yaml").read_text())
    return LiveEngine(path, ScriptedProvider(), store)


def edit(path, change) -> None:
    data = yaml.safe_load(path.read_text())
    change(data)
    path.write_text(yaml.safe_dump(data))


def concept_to_sonnet(data) -> None:
    data["routing"]["tasks"]["concept"]["plans"]["free"] = SONNET


async def test_edit_applies_without_a_restart(live):
    talk = {"router": {"conversation_id": "c1"}}
    before = await live.engine.complete(tagged("concept", "free", user="ann", **talk))
    spent = live.engine.budget.total.spent
    edit(live.path, concept_to_sonnet)
    assert live.refresh() and not live.refresh()
    assert live.engine.budget.total.spent == spent > 0
    after = await live.engine.complete(tagged("concept", "free", user="ann", **talk))
    assert (before["model"], after["model"]) == (HAIKU, SONNET)
    assert before["router"]["policy_version"] != after["router"]["policy_version"]


async def test_bad_edit_keeps_the_old_policy(live):
    good = live.path.read_text()
    old = live.engine
    for bad in ("", "models: [", good.replace("backup: gpt-6-luna", "backup: gpt-2")):
        live.path.write_text(bad)
        assert not live.refresh() and live.engine is old and live.error
    live.path.write_text(good)
    assert not live.refresh() and live.error is None


async def test_running_app_picks_up_an_edit(live):
    import asyncio

    app = create_app(live, (), reload_seconds=0.02)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client,
    ):
        before = (await client.get("/healthz")).json()["catalog"]
        edit(live.path, concept_to_sonnet)
        for _ in range(100):
            await asyncio.sleep(0.02)
            if (await client.get("/healthz")).json()["catalog"] != before:
                break
        body = {"messages": [{"role": "user", "content": "hi"}], "router": {"task": "concept"}}
        reply = await client.post("/v1/chat/completions", json=body)
        assert reply.json()["model"] == SONNET


def test_rollback(tmp_path, monkeypatch, capsys):
    path, url = tmp_path / "catalog.yaml", f"sqlite:///{tmp_path}/r.db"
    original = (ROOT / "config/catalog.yaml").read_text()
    path.write_text(original)
    monkeypatch.setenv("ROUTER_CATALOG", str(path))
    monkeypatch.setenv("DATABASE_URL", url)
    live = LiveEngine(path, ScriptedProvider(), Store(url))
    first = live.engine.catalog.version
    edit(path, concept_to_sonnet)
    live.refresh()

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["llm-router", *args])
        cli.main()
        return capsys.readouterr().out

    history = run("policy", "history")
    assert history.count("last loaded") == 2 and f"> {live.engine.catalog.version}" in history
    run("policy", "rollback", first)
    assert path.read_text() == original
    assert live.refresh() and live.engine.catalog.version == first
    assert run("policy", "show", first) == original
    with pytest.raises(SystemExit):
        run("policy", "rollback", "never-was")
    path.write_text("models: [")
    assert "kept as" in run("policy", "rollback", first)
    assert path.read_text() == original
    assert path.with_suffix(".broken.yaml").read_text() == "models: ["


def test_an_older_database_gains_the_new_columns(tmp_path):
    url = f"sqlite:///{tmp_path}/old.db"
    old = sa.create_engine(url)
    metadata.create_all(old)
    with old.begin() as db:
        db.execute(sa.text("DROP INDEX ix_requests_user_key"))
        for column in ("plan", "user_key"):
            db.execute(sa.text(f"ALTER TABLE requests DROP COLUMN {column}"))
    for _ in range(2):
        store = Store(url)
        inspector = sa.inspect(store.engine)
        assert {"plan", "user_key"} <= {c["name"] for c in inspector.get_columns("requests")}
        assert "ix_requests_user_key" in {i["name"] for i in inspector.get_indexes("requests")}
        assert store.spent("2026-01-01", "x") == 0
