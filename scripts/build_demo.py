"""Record the demo page's data: real routing decisions, simulated models, nothing paid.

Writes docs/data.js from the live engine and results/offline-evaluation.json.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from llm_router.config import Catalog, load_catalog
from llm_router.engine import Engine
from llm_router.providers import SimulatedProvider
from llm_router.schemas import ChatRequest
from llm_router.store import Store

AGREE = {"check": {"type": "agreement", "answer_marker": "Answer:"}}
CASES: list[dict[str, Any]] = [
    {"label": "Simple question", "prompt": "Who wrote Emma?"},
    {
        "label": "Coding task",
        "prompt": "Write a Python function that merges two sorted lists.",
    },
    {
        "label": "Extraction",
        "prompt": "Extract every date from this email: we meet on 3 May and again on 9 June.",
    },
    {
        "label": "Easy sum, checked",
        "prompt": "What is 17 x 24? End with 'Answer:' and the number.",
        "router": AGREE,
        "answers": {"": "Answer: 408"},
    },
    {
        "label": "Hard sum, checked",
        "prompt": "How many primes are there below 1,000? End with 'Answer:' and the number.",
        "router": AGREE,
        "answers": {"claude-haiku-5-5": "Answer: 167", "": "Answer: 168"},
    },
]
SITUATIONS = {
    "normal": {},
    "outage": {"down": {"anthropic"}},
    "budget": {"daily_budget_usd": 0.0003},
}


class Scripted(SimulatedProvider):
    """The simulated provider, with set answers where a case needs them."""

    def __init__(self, down: set[str], answers: dict[str, str]) -> None:
        super().__init__(down)
        self.answers = answers

    def _answer(self, name, model, body):
        text, usage = super()._answer(name, model, body)
        return self.answers.get(name, self.answers.get("", text)), usage


async def record(case: dict[str, Any], down=frozenset(), daily_budget_usd=None) -> dict[str, Any]:
    settings = load_catalog().model_dump()
    if daily_budget_usd is not None:
        settings["limits"] |= {"daily_budget_usd": daily_budget_usd, "hard_stop_multiple": 100}
    store = Store("sqlite://")
    provider = Scripted(set(down), case.get("answers", {}))
    engine = Engine(Catalog.model_validate(settings), provider, store)
    request = ChatRequest.model_validate(
        {
            "messages": [{"role": "user", "content": case["prompt"]}],
            "router": case.get("router", {}),
        }
    )
    routed = (await engine.complete(request))["router"]
    return {
        "model": routed["model"],
        "reason": routed["reason"],
        "cost": routed["cost_usd"],
        "baseline": store.stats()["baseline_cost_usd"],
        "attempts": [
            {"model": a["model"], "ok": a["status"] == "ok", "cost": a.get("cost_usd", 0)}
            for a in routed["attempts"]
        ],
    }


async def record_all() -> list[dict[str, Any]]:
    cases = []
    for case in CASES:
        runs = {name: await record(case, **changes) for name, changes in SITUATIONS.items()}
        cases.append({"label": case["label"], "prompt": case["prompt"], "runs": runs})
    return cases


def main() -> None:
    cases = asyncio.run(record_all())
    evaluation = json.loads(Path("results/offline-evaluation.json").read_text())
    data = {"cases": cases, "slices": evaluation["slices"]}
    Path("docs/data.js").write_text(f"const DATA = {json.dumps(data, indent=1)};\n")
    for case in cases:
        for name, run in case["runs"].items():
            path = ", ".join(f"{a['model']}{'' if a['ok'] else ' (down)'}" for a in run["attempts"])
            print(f"{case['label']} / {name}: {path}. {run['reason']} ${run['cost']:.6f}")


if __name__ == "__main__":
    main()
