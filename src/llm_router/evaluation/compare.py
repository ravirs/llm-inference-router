"""Score routing policies against simple baselines on held-out recorded answers.

Each policy returns the accuracy and cost every prompt would have had. Everything that
is tuned (weights, quality bar, task map, blind-mix weights) uses train and calibration
prompts only. The test prompts are scored once, at the end.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from llm_router.evaluation.llmrouterbench import FLAGSHIP, AnswerTable
from llm_router.evaluation.train import fit, split
from llm_router.features import TASKS, classify_task
from llm_router.policies.predictor import CorrectnessPredictor, cheapest_above_bar

MAX_GAP = 0.03  # Release rule: no more than 3 points below the flagship...
MIN_SAVING = 0.50  # ...while costing at least 50% less.
TUNING_GAP = 0.02  # Tune to a tighter gap, leaving room for sampling error on the test.
SHORT_ANSWER = ("mmlupro", "gpqa", "livemathbench", "aime")

SLICES: dict[str, tuple[str, ...]] = {
    "short answers": SHORT_ANSWER,
    "code": ("livecodebench",),
    "facts": ("simpleqa",),
    "reasoning and code": (*SHORT_ANSWER, "livecodebench"),
    "everything": (*SHORT_ANSWER, "livecodebench", "simpleqa"),
}


@dataclass(frozen=True)
class Outcome:
    correct: np.ndarray
    cost: np.ndarray


Policy = Callable[[AnswerTable], Outcome]


def choose(table: AnswerTable, choice: np.ndarray) -> Outcome:
    rows = np.arange(len(table))
    return Outcome(table.correct[rows, choice], table.cost[rows, choice])


def always(model: str) -> Policy:
    return lambda t: choose(t, np.full(len(t), t.models.index(model)))


def fixed(tuning: AnswerTable) -> tuple[Policy, dict[str, str]]:
    """One model per task type: the cheapest within TUNING_GAP of the best on that task."""
    task = np.array([classify_task(p) for p in tuning.prompts])
    mapping = {}
    for name in TASKS:
        # Too few prompts of this type to judge, so fall back to the overall result.
        mask = task == name if (task == name).sum() >= 50 else np.ones(len(tuning), bool)
        accuracy = tuning.correct[mask].mean(0)
        cost = tuning.cost[mask].mean(0)
        good = np.flatnonzero(accuracy >= accuracy.max() - TUNING_GAP)
        mapping[name] = tuning.models[good[cost[good].argmin()]]

    def run(t: AnswerTable) -> Outcome:
        return choose(t, np.array([t.models.index(mapping[classify_task(p)]) for p in t.prompts]))

    return run, mapping


def learned(predictor: CorrectnessPredictor, mean_cost: dict[str, float]) -> Policy:
    def run(t: AnswerTable) -> Outcome:
        picks = [
            cheapest_above_bar(predictor.predict(p), mean_cost, predictor.quality_bar)
            for p in t.prompts
        ]
        return choose(t, np.array([t.models.index(m) for m in picks]))

    return run


def calibrate(
    predictor: CorrectnessPredictor, table: AnswerTable, mean_cost: dict[str, float]
) -> CorrectnessPredictor:
    """Pick the bar that saves the most while staying within TUNING_GAP of the flagship."""
    chances = [predictor.predict(p) for p in table.prompts]
    flagship = table.models.index(FLAGSHIP)
    target = table.correct[:, flagship].mean() - TUNING_GAP
    best = (table.cost[:, flagship].mean(), 1.0)
    for bar in np.linspace(0.30, 0.99, 139):
        picks = [table.models.index(cheapest_above_bar(c, mean_cost, bar)) for c in chances]
        out = choose(table, np.array(picks))
        if out.correct.mean() >= target and out.cost.mean() < best[0]:
            best = (out.cost.mean(), float(bar))
    return replace(predictor, quality_bar=best[1])


def agreement(first: str, second: str, otherwise: Policy) -> Policy:
    """Ask two cheap models. Keep a shared short answer, else pay for the flagship too.

    Prompts without a comparable answer never enter the cascade; `otherwise` serves them.
    """

    def run(t: AnswerTable) -> Outcome:
        a, b, top = (t.models.index(m) for m in (first, second, FLAGSHIP))
        checkable = np.isin(t.dataset, SHORT_ANSWER)
        agree = (t.answer[:, a] == t.answer[:, b]) & (t.answer[:, a] != "")
        fallback = otherwise(t)
        correct = np.where(agree, t.correct[:, a], t.correct[:, top])
        cost = t.cost[:, a] + t.cost[:, b] + np.where(agree, 0, t.cost[:, top])
        return Outcome(
            np.where(checkable, correct, fallback.correct),
            np.where(checkable, cost, fallback.cost),
        )

    return run


def tested_code(ladder: tuple[str, ...], otherwise: Policy) -> Policy:
    """For code whose caller supplies tests: try each model until one passes."""

    def run(t: AnswerTable) -> Outcome:
        code = t.dataset == "livecodebench"
        correct, cost = np.zeros(len(t)), np.zeros(len(t))
        for model in ladder:
            column = t.models.index(model)
            cost += np.where(correct > 0, 0, t.cost[:, column])
            correct = np.maximum(correct, t.correct[:, column])
        rest = otherwise(t)
        return Outcome(np.where(code, correct, rest.correct), np.where(code, cost, rest.cost))

    return run


def litellm_heuristic() -> Policy:
    """LiteLLM's default complexity router, with its default thresholds and no tuning."""
    from unittest.mock import MagicMock

    from litellm.router_strategy.complexity_router.complexity_router import ComplexityRouter

    tiers = {
        "SIMPLE": "qwen3-235b-a22b-2507",
        "MEDIUM": "deepseek-v3.1-terminus",
        "COMPLEX": "gpt-5-chat",
        "REASONING": FLAGSHIP,
    }
    router = ComplexityRouter("auto", MagicMock(), {"tiers": tiers})
    return lambda t: choose(
        t,
        np.array([t.models.index(tiers[router.classify(p)[0].value]) for p in t.prompts]),
    )


def blind_mix(tuning: AnswerTable, spend: float) -> np.ndarray:
    """Best model shares for a given average spend, ignoring what each prompt says.

    This is the strongest prompt-blind rival: the best mix of at most two models.
    """
    accuracy, cost = tuning.correct.mean(0), tuning.cost.mean(0)
    n = len(tuning.models)
    affordable = np.flatnonzero(cost <= spend)
    if not len(affordable):
        return np.eye(n)[cost.argmin()]  # Nothing is that cheap, so compare with the cheapest.
    start = affordable[accuracy[affordable].argmax()]
    best, shares = accuracy[start], np.eye(n)[start]
    for i in affordable:
        for j in np.flatnonzero(cost > spend):
            w = (cost[j] - spend) / (cost[j] - cost[i])  # Share of the affordable model.
            value = w * accuracy[i] + (1 - w) * accuracy[j]
            if value > best:
                best, shares = value, np.zeros(n)
                shares[i] += w
                shares[j] += 1 - w
    return shares


def interval(difference: np.ndarray, rng: np.random.Generator, rounds: int = 4000) -> list[float]:
    """95% bootstrap interval for the mean of paired differences."""
    n = len(difference)
    means = [difference[rng.integers(0, n, (200, n))].mean(1) for _ in range(rounds // 200)]
    return [float(v) for v in np.percentile(np.concatenate(means), [2.5, 97.5])]


def evaluate(table: AnswerTable, trained_on: str) -> tuple[dict, CorrectnessPredictor]:
    train_index, calibration_index, test_index = split(table)
    train = table.subset(train_index)
    calibration = table.subset(calibration_index)
    tuning = table.subset(np.concatenate([train_index, calibration_index]))
    test = table.subset(test_index)
    mean_cost = dict(zip(table.models, train.cost.mean(0), strict=True))

    # The bar is tuned without the facts slice, where the cheapest model beats the
    # flagship and would hide poor choices everywhere else.
    core = calibration.subset(np.flatnonzero(calibration.dataset != "simpleqa"))
    predictor = calibrate(fit(train, trained_on), core, mean_cost)
    fixed_policy, task_map = fixed(tuning)
    learned_policy = learned(predictor, mean_cost)
    cheap, second = table.models[:2]
    cascade = agreement(cheap, second, always(FLAGSHIP))

    policies: dict[str, Policy] = {
        f"always {FLAGSHIP}": always(FLAGSHIP),
        **{f"always {m}": always(m) for m in table.models if m != FLAGSHIP},
        "LiteLLM complexity router": litellm_heuristic(),
        "fixed": fixed_policy,
        "learned": learned_policy,
        "cascade (agreement)": cascade,
        "cascade (agreement + code tests)": tested_code((cheap, second, FLAGSHIP), cascade),
        "cascade, learned elsewhere": agreement(cheap, second, learned_policy),
    }
    report: dict = {
        "data": trained_on,
        "prompts": {"train": len(train), "calibration": len(calibration), "test": len(test)},
        "quality_bar": predictor.quality_bar,
        "task_map": task_map,
        "slices": {},
    }
    outcomes = {name: policy(test) for name, policy in policies.items()}
    for slice_name, members in SLICES.items():
        mask = np.isin(test.dataset, members)
        tuning_slice = tuning.subset(np.flatnonzero(np.isin(tuning.dataset, members)))
        base = outcomes[f"always {FLAGSHIP}"]
        rows = {}
        for name, out in outcomes.items():
            rng = np.random.default_rng(1)
            correct, cost = out.correct[mask], out.cost[mask]
            blind = test.correct[mask] @ blind_mix(tuning_slice, cost.mean())
            gap = correct - base.correct[mask]
            saving = 1 - cost.mean() / base.cost[mask].mean()
            gap_range = interval(gap, rng)
            edge_range = interval(correct - blind, rng)
            rows[name] = {
                "accuracy": float(correct.mean()),
                "usd_per_1000": float(cost.mean() * 1000),
                "saving": float(saving),
                "gap": float(gap.mean()),
                "gap_95": gap_range,
                "edge_over_blind_mix": float((correct - blind).mean()),
                "edge_95": edge_range,
                "passes": bool(
                    saving >= MIN_SAVING and gap_range[0] >= -MAX_GAP and edge_range[0] > 0
                ),
            }
        report["slices"][slice_name] = {"prompts": int(mask.sum()), "policies": rows}
    return report, predictor


def to_markdown(report: dict) -> str:
    lines = [
        f"Held-out prompts: {report['prompts']['test']}. Data: {report['data']}.",
        "",
        f"A policy passes when it costs at least {MIN_SAVING:.0%} less than the flagship, the "
        f"95% interval of its accuracy gap stays above -{MAX_GAP * 100:.0f} points, and it beats "
        "the best prompt-blind mix of models at the same cost.",
    ]
    for name, block in report["slices"].items():
        lines += [
            "",
            f"### {name.capitalize()} ({block['prompts']} prompts)",
            "",
            "| Policy | Accuracy | $ per 1,000 | Saving | Gap to flagship, points (95%) "
            "| Edge over blind mix, points (95%) | Passes |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for policy, r in block["policies"].items():
            gap_low, gap_high = (100 * v for v in r["gap_95"])
            edge_low, edge_high = (100 * v for v in r["edge_95"])
            lines.append(
                f"| {policy} | {r['accuracy']:.1%} | {r['usd_per_1000']:.2f} | {r['saving']:.0%} "
                f"| {100 * r['gap']:+.1f} ({gap_low:+.1f} to {gap_high:+.1f}) "
                f"| {100 * r['edge_over_blind_mix']:+.1f} ({edge_low:+.1f} to {edge_high:+.1f}) "
                f"| {'yes' if r['passes'] else 'no'} |"
            )
    return "\n".join(lines) + "\n"


def write(report: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "offline-evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    (folder / "offline-evaluation.md").write_text(to_markdown(report))
