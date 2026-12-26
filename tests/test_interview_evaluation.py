from __future__ import annotations

import json

import pytest
import yaml
from conftest import ROOT, catalog_with

from llm_router.evaluation import interview
from llm_router.providers import ProviderError

FOLDER = ROOT / "evals/interview"
HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
MODELS = [HAIKU, SONNET, OPUS]


def test_every_task_has_fifty_distinct_prompts():
    items = interview.load_items(FOLDER)
    for task in interview.TASKS:
        mine = [i for i in items if i.task == task]
        assert len(mine) == len({i.id for i in mine}) == len({i.prompt for i in mine}) == 50
    assert all(1 <= i.need <= len(i.must) for i in items)


@pytest.mark.parametrize(
    "row", yaml.safe_load((FOLDER / "code_review.yaml").read_text()), ids=lambda r: r["id"]
)
def test_planted_bugs_are_real(row):
    scope: dict = {}
    exec(row["code"], scope)
    try:
        got = eval(row["check"], scope)
    except RecursionError:
        got = "crashed"
    assert (got == eval(row["right"], scope)) == row.get("correct", False)


class Exam:
    """Haiku fails system design. The judge reads the verdict out of the answer."""

    def __init__(self) -> None:
        self.calls = 0
        self.broken_judge = False

    async def complete(self, name, model, body):
        self.calls += 1
        usage = {"prompt_tokens": 100, "completion_tokens": 100}
        if "response_format" in body:
            case = json.loads(body["messages"][1]["content"])
            met = [case["answer"] == "good"] * len(case["points"])
            text = "?" if self.broken_judge else None
            text = text or json.dumps({"points_met": met, "seriously_wrong": False})
        else:
            hard = body["messages"][0]["content"].startswith("Critique")
            text = "bad" if hard and name == HAIKU else "good"
        return {"choices": [{"message": {"content": text}}], "usage": usage}


async def go(tmp_path, provider, max_cost=100.0, models=MODELS, per_task=10):
    items = interview.pick_items(interview.load_items(FOLDER), per_task)
    records = interview.Records(tmp_path / "r.jsonl")
    args = (items, models, SONNET, catalog_with(), provider, records, max_cost)
    return items, records, await interview.run(*args)


async def test_report_finds_the_cheapest_good_enough_model(tmp_path):
    items, records, outcome = await go(tmp_path, Exam())
    assert not outcome["failures"] and not outcome["skipped"]
    r = interview.report(items, MODELS, SONNET, catalog_with(), records)
    assert [r["tasks"][t]["suggested"] for t in interview.TASKS] == [HAIKU, HAIKU, SONNET]
    assert r["tasks"]["system_design"]["models"][HAIKU]["state"] == "worse"
    # Haiku alone loses the 10% of traffic that is system design, so Sonnet is the best single.
    assert r["best_single"] == SONNET and r["routing_pays"]
    chosen = r["policies"]["suggested by this run"]
    assert chosen["gap"] == 0 and chosen["saving"] == pytest.approx(0.9 * 0.95)
    text = interview.to_markdown(r)
    assert "Routing pays" in text and "catalogue, free plan" in text
    assert "fail" in interview.spot_checks(items, MODELS, SONNET, records)


async def test_report_says_when_one_small_model_is_enough(tmp_path):
    provider = Exam()
    items, records, _ = await go(tmp_path, provider, models=[HAIKU, OPUS])
    for row in records.verdicts.values():
        row["points_met"] = [True] * len(row["points_met"])
    r = interview.report(items, [HAIKU, OPUS], SONNET, catalog_with(), records)
    assert r["best_single"] == HAIKU and not r["routing_pays"]
    assert "does not pay" in interview.to_markdown(r)


async def test_run_stops_at_the_cost_and_continues_later(tmp_path):
    provider = Exam()
    _, _, first = await go(tmp_path, provider, max_cost=0.05)
    assert first["skipped"] and first["spent_usd"] <= 0.05
    _, _, second = await go(tmp_path, provider)
    assert not second["skipped"]
    assert provider.calls == 2 * 30 * len(MODELS)  # Nothing was paid for twice.


async def test_failed_judging_keeps_the_paid_answer(tmp_path):
    provider = Exam()
    provider.broken_judge = True
    _, records, outcome = await go(tmp_path, provider, models=[HAIKU], per_task=2)
    assert len(outcome["failures"]) == 6 == len(records.answers) and not records.verdicts
    provider.broken_judge, provider.calls = False, 0
    _, records, outcome = await go(tmp_path, provider, models=[HAIKU], per_task=2)
    assert provider.calls == 6 == len(records.verdicts)


async def test_a_refusing_provider_is_reported(tmp_path):
    class Down:
        async def complete(self, *_):
            raise ProviderError(401, "bad key")

    _, _, outcome = await go(tmp_path, Down(), models=[HAIKU], per_task=1)
    assert len(outcome["failures"]) == 3 and outcome["spent_usd"] == 0
