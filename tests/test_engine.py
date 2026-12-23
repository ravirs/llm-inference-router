from __future__ import annotations

import asyncio

import numpy as np
import pytest
from conftest import ScriptedProvider, ask, catalog_with, rows

from llm_router.engine import BREAKER_FAILURES, Engine
from llm_router.features import HASH_SIZE, dense_features
from llm_router.policies.predictor import CorrectnessPredictor
from llm_router.providers import ProviderError
from llm_router.schemas import RequestError

DOWN = ProviderError(503, "down")
HAIKU, LUNA, SONNET = "claude-haiku-5-5", "gpt-6-luna", "claude-sonnet-5-6"
SOL, OPUS, ASTRA = "gpt-6.2-sol", "claude-opus-5-6", "gpt-6.3-astra"
CODE = "Fix this Python traceback in my function"


async def test_fixed_policy_routes_by_task(engine, provider):
    assert (await engine.complete(ask()))["model"] == HAIKU
    assert (await engine.complete(ask(CODE)))["model"] == OPUS


async def test_cost_and_baseline_are_logged(engine, store):
    reply = await engine.complete(ask())
    # 1,000 in and 500 out: Haiku 0.0001 + 0.00025, Opus 0.004 + 0.010.
    assert reply["router"]["cost_usd"] == pytest.approx(0.00035)
    [row] = rows(store)
    assert row["cost_usd"] == pytest.approx(0.00035)
    assert row["baseline_cost_usd"] == pytest.approx(0.014)
    assert row["status"] == "ok" and row["prompt"] is None


async def test_cached_tokens_are_billed_at_the_cache_price(engine, provider):
    provider.usage = {
        "prompt_tokens": 1000,
        "completion_tokens": 0,
        "prompt_tokens_details": {"cached_tokens": 900},
    }
    reply = await engine.complete(ask(model=OPUS))
    assert reply["router"]["cost_usd"] == pytest.approx((100 * 4 + 900 * 0.2) / 1e6)


def test_long_prompts_use_the_higher_price():
    haiku = catalog_with().models[HAIKU]
    assert haiku.cost(100_000, 0) == pytest.approx(0.01)
    assert haiku.cost(100_001, 0) == pytest.approx(0.0500005)


async def test_outage_fails_over_to_the_other_provider(engine, provider, store):
    provider.replies = {HAIKU: DOWN, SONNET: DOWN, OPUS: DOWN}
    reply = await engine.complete(ask())
    assert reply["model"] == LUNA
    assert "unavailable" in reply["router"]["reason"]
    assert rows(store)[0]["fell_back"]


async def test_whole_outage_keeps_answering(engine, provider):
    provider.replies = {HAIKU: DOWN, SONNET: DOWN, OPUS: DOWN}
    replies = [await engine.complete(ask(f"Who is number {i}?")) for i in range(200)]
    assert {r["model"] for r in replies} == {LUNA}
    # The breaker stops sending requests to the provider that is down.
    assert provider.calls.count(HAIKU) == BREAKER_FAILURES


async def test_all_down_is_a_502_and_is_logged(engine, provider, store):
    provider.replies = dict.fromkeys(engine.models, DOWN)
    with pytest.raises(RequestError) as error:
        await engine.complete(ask())
    assert error.value.status == 502
    assert rows(store)[0]["status"] == "failed"
    assert len(rows(store)[0]["attempts"]) == 6


async def test_retry_then_success(provider, store):
    engine = Engine(catalog_with(limits={"retries": 1}), provider, store)
    provider.replies = {HAIKU: [ProviderError(429, "slow down"), "fine"]}
    assert (await engine.complete(ask()))["model"] == HAIKU
    assert provider.calls == [HAIKU, HAIKU]


async def test_slow_provider_times_out_and_fails_over(store):
    class Slow(ScriptedProvider):
        async def complete(self, name, model, body):
            if name == HAIKU:
                await asyncio.sleep(5)
            return await super().complete(name, model, body)

    engine = Engine(catalog_with(limits={"timeout_seconds": 0.05}), Slow(), store)
    assert (await engine.complete(ask()))["model"] == LUNA


async def test_bad_request_is_not_sent_to_every_model(engine, provider):
    provider.replies = {HAIKU: ProviderError(400, "bad")}
    with pytest.raises(RequestError) as error:
        await engine.complete(ask())
    assert error.value.status == 400
    assert provider.calls == [HAIKU]


async def test_named_model_is_never_swapped_silently(engine, provider):
    provider.replies = {OPUS: DOWN}
    with pytest.raises(RequestError):
        await engine.complete(ask(model=OPUS))
    reply = await engine.complete(ask(model=OPUS, router={"allow_fallback": True}))
    assert reply["model"] != OPUS


async def test_conversation_stays_on_one_model(engine):
    first = await engine.complete(ask(CODE))
    later = await engine.complete(
        ask(
            messages=[
                {"role": "user", "content": CODE},
                {"role": "assistant", "content": "..."},
                {"role": "user", "content": "Who wrote it?"},
            ]
        )
    )
    assert first["model"] == later["model"] == OPUS
    assert "same model" in later["router"]["reason"]


async def test_conversations_of_different_callers_are_separate(engine):
    options = {"conversation_id": "1"}
    await engine.complete(ask(CODE, router=options), caller="a")
    assert (await engine.complete(ask(router=options), caller="b"))["model"] == HAIKU
    assert (await engine.complete(ask(router=options), caller="a"))["model"] == OPUS


async def test_forced_tools_skip_models_that_refuse_them(engine):
    tool = {"type": "function", "function": {"name": "f", "parameters": {"type": "object"}}}
    reply = await engine.complete(ask(CODE, tools=[tool], tool_choice="required"))
    assert reply["model"] == ASTRA  # Opus rejects forced tools; this is the closest in strength.


async def test_context_too_long_for_a_model(engine):
    # About 286,000 tokens: over Astra's limit in the catalogue, fine for the others.
    models = engine.eligible(ask("x"), 286_000)
    assert ASTRA not in models and OPUS in models


async def test_cost_cap_limits_output_and_excludes_dear_models(engine, provider):
    reply = await engine.complete(ask(CODE, router={"max_cost_usd": 0.001}))
    assert reply["model"] in (HAIKU, LUNA)
    spent = provider.bodies[0]["max_tokens"] * 0.5 / 1e6
    assert spent <= 0.001
    with pytest.raises(RequestError, match="over the cost limit"):
        await engine.complete(ask(router={"max_cost_usd": 0.0000001}))


# Budget


async def test_budget_downgrades_then_stops(provider, store):
    # Each Haiku call costs 0.00035 and is held at about 0.00025.
    limits = {"daily_budget_usd": 0.001, "hard_stop_multiple": 2.0}
    engine = Engine(catalog_with(limits=limits), provider, store)
    models, stopped = [], None
    for i in range(20):
        try:
            models.append((await engine.complete(ask(f"{CODE} {i}")))["model"])
        except RequestError as error:
            stopped = error
            break
    assert OPUS not in models and set(models) <= {HAIKU, LUNA}
    assert len(models) >= 5
    assert stopped is not None and stopped.code == "budget_exceeded"
    assert store.spent(rows(store)[0]["day"]) <= 0.0025


async def test_budget_stop_mode(provider, store):
    limits = {"daily_budget_usd": 0.001, "on_budget": "stop"}
    engine = Engine(catalog_with(limits=limits), provider, store)
    with pytest.raises(RequestError) as error:
        await engine.complete(ask(CODE))
    assert error.value.status == 429 and provider.calls == []


async def test_budget_survives_a_restart(provider, store):
    limits = {"daily_budget_usd": 0.0005, "on_budget": "stop"}
    await Engine(catalog_with(limits=limits), provider, store).complete(ask())
    with pytest.raises(RequestError):
        await Engine(catalog_with(limits=limits), provider, store).complete(ask())


async def test_reservations_are_released(engine, provider):
    provider.replies = dict.fromkeys(engine.models, DOWN)
    for _ in range(3):
        with pytest.raises(RequestError):
            await engine.complete(ask())
    assert engine.budget.total.reserved == pytest.approx(0)


async def test_concurrent_requests_cannot_all_pass_the_budget(provider, store):
    # Room for about four calls at the estimated 0.00025 each.
    limits = {"daily_budget_usd": 0.0011, "on_budget": "stop"}
    engine = Engine(catalog_with(limits=limits), provider, store)
    provider.delay = 0.5  # So all twenty ask before the first is answered.
    results = await asyncio.gather(
        *(engine.complete(ask(f"Who is {i}?")) for i in range(20)), return_exceptions=True
    )
    assert sum(isinstance(r, dict) for r in results) == 4


async def test_database_failure_still_delivers_the_answer(engine, store, monkeypatch):
    def broken(*_):
        raise OSError("database is gone")

    monkeypatch.setattr(store, "pin", broken)
    monkeypatch.setattr(store, "log", broken)
    assert (await engine.complete(ask()))["model"] == HAIKU


async def test_agreement_uses_a_stand_in_when_the_strong_model_is_down(engine, provider):
    provider.replies = {HAIKU: "42", LUNA: "41", OPUS: DOWN}
    reply = await engine.complete(ask(router={"check": {"type": "agreement"}}))
    assert reply["model"] == "gpt-6.3-astra"


async def test_cascade_stops_at_the_cheapest_model_over_budget(provider, store):
    engine = Engine(catalog_with(limits={"daily_budget_usd": 0.001}), provider, store)
    reply = await engine.complete(ask(router={"check": {"type": "agreement"}}))
    assert provider.calls == [HAIKU] and "over the daily budget" in reply["router"]["reason"]


# Learned policy and shadow mode


def predictor(**chance: float) -> CorrectnessPredictor:
    names = {"haiku": HAIKU, "sonnet": SONNET, "opus": OPUS}
    p = np.array(list(chance.values()))
    return CorrectnessPredictor(
        tuple(names[k] for k in chance),
        np.zeros((len(p), HASH_SIZE), np.float32),
        np.zeros((len(p), len(dense_features("x"))), np.float32),
        np.log(p / (1 - p)),
        quality_bar=0.8,
        trained_on="test",
    )


async def test_learned_policy_takes_the_cheapest_above_the_bar(provider, store):
    engine = Engine(
        catalog_with(), provider, store, predictor=predictor(haiku=0.5, sonnet=0.85, opus=0.95)
    )

    async def choice(**router):
        return (await engine.complete(ask(router={"policy": "learned", **router})))["model"]

    assert await choice() == SONNET
    assert await choice(quality_bar=0.4) == HAIKU
    assert await choice(quality_bar=0.99) == OPUS  # None clears it, so the likeliest.


async def test_shadow_policy_is_logged_but_changes_nothing(provider, store, tmp_path):
    path = tmp_path / "p.npz"
    predictor(haiku=0.5, sonnet=0.85, opus=0.95).save(path)
    routing = {"shadow_policy": "learned", "predictor": str(path)}
    engine = Engine(catalog_with(routing=routing), provider, store)
    assert (await engine.complete(ask()))["model"] == HAIKU
    assert provider.calls == [HAIKU]
    assert rows(store)[0]["shadow_model"] == SONNET
    assert store.stats()["shadow"] == {"requests": 1, "same_choice": 0}


async def test_learned_without_a_predictor_is_an_error(engine):
    with pytest.raises(RequestError, match="has not been trained"):
        await engine.complete(ask(router={"policy": "learned"}))


# Streaming


async def collect(engine, request):
    trace, chunks = await engine.stream(request)
    return trace, [c async for c in chunks]


async def test_stream_ends_with_cost(engine, store):
    trace, chunks = await collect(engine, ask(stream=True))
    assert trace.model == HAIKU
    assert chunks[-1]["router"]["cost_usd"] == pytest.approx(0.00035)
    assert rows(store)[0]["status"] == "ok"
    assert engine.budget.total.reserved == pytest.approx(0)
    assert engine.budget.total.spent == pytest.approx(0.00035)


async def test_stream_fails_over_before_the_first_word(engine, provider):
    provider.replies = {HAIKU: DOWN}
    trace, _ = await collect(engine, ask(stream=True))
    assert trace.model == LUNA


async def test_stream_cut_off_midway_reports_an_error(engine, provider, store):
    provider.replies = {HAIKU: "one two BREAK three"}
    _, chunks = await collect(engine, ask(stream=True))
    assert any("error" in c for c in chunks)
    assert provider.calls == [HAIKU]
    assert rows(store)[0]["status"] == "failed" and rows(store)[0]["cost_usd"] > 0


async def test_caller_hanging_up_is_still_logged(engine, provider, store):
    _, chunks = await engine.stream(ask(stream=True))
    await anext(chunks)
    await chunks.aclose()
    assert provider.closed == 1
    assert rows(store)[0]["cost_usd"] > 0


async def test_stream_that_is_never_read_does_not_hold_budget(engine):
    _, chunks = await engine.stream(ask(stream=True))
    await chunks.aclose()
    assert engine.budget.total.reserved == pytest.approx(0)
    assert engine.budget.total.spent > 0


# Cascade

SCHEMA = {
    "type": "object",
    "properties": {"city": {"type": "string"}},
    "required": ["city"],
    "additionalProperties": False,
}


def cascade(check, text="Which city?", **router):
    return ask(text, router={"policy": "cascade", "check": check, **router})


async def test_schema_check_escalates(engine, provider):
    provider.replies = {HAIKU: "not json", LUNA: '{"city": 5}', OPUS: '{"city": "Pune"}'}
    reply = await engine.complete(cascade({"type": "json_schema", "json_schema": SCHEMA}))
    assert provider.calls == [HAIKU, LUNA, OPUS]
    assert reply["model"] == OPUS and reply["router"]["check_passed"]
    assert reply["router"]["cost_usd"] == pytest.approx(0.00035 * 2 + 0.014)


async def test_schema_check_stops_at_the_first_pass(engine, provider):
    provider.replies = {HAIKU: '{"city": "Pune"}'}
    await engine.complete(cascade({"type": "json_schema", "json_schema": SCHEMA}))
    assert provider.calls == [HAIKU]


async def test_failing_every_step_says_so(engine, provider):
    reply = await engine.complete(cascade({"type": "rule", "one_of": ["yes", "no"]}))
    assert reply["model"] == OPUS and reply["router"]["check_passed"] is False


async def test_agreement_keeps_a_shared_answer(engine, provider):
    provider.replies = {HAIKU: "Because... Answer: **B**", LUNA: "I think\nAnswer: b."}
    reply = await engine.complete(cascade({"type": "agreement", "answer_marker": "Answer:"}))
    assert reply["model"] == HAIKU and reply["router"]["check_passed"]
    assert sorted(provider.calls) == sorted([HAIKU, LUNA])


@pytest.mark.parametrize("second", ["Answer: C", "no marker here", DOWN])
async def test_agreement_escalates_otherwise(engine, provider, second):
    provider.replies = {HAIKU: "Answer: B", LUNA: second, OPUS: "Answer: C"}
    reply = await engine.complete(cascade({"type": "agreement", "answer_marker": "Answer:"}))
    assert reply["model"] == OPUS and reply["router"]["check_passed"] is False


async def test_verifier_check(engine, provider):
    provider.replies = {LUNA: ["The answer is wrong. FAIL", "luna's own answer", "PASS"]}
    reply = await engine.complete(cascade({"type": "verifier"}))
    assert provider.calls == [HAIKU, LUNA, LUNA, LUNA]
    assert reply["model"] == LUNA and reply["router"]["check_passed"]


async def test_cascade_cost_cap_keeps_the_last_answer(engine, provider):
    provider.replies = {HAIKU: "maybe", LUNA: "perhaps"}
    check = {"type": "rule", "one_of": ["yes"]}
    reply = await engine.complete(cascade(check, max_cost_usd=0.0012))
    assert OPUS not in provider.calls
    assert reply["router"]["cost_usd"] <= 0.0012


async def test_remote_schema_reference_is_never_fetched(engine):
    schema = {"$ref": "http://127.0.0.1:9/schema.json"}
    provider_reply = {"type": "json_schema", "json_schema": schema}
    engine.provider.replies = {HAIKU: "{}"}
    with pytest.raises(RequestError, match="cannot resolve"):
        await engine.complete(cascade(provider_reply))
