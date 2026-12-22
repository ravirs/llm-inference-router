from __future__ import annotations

import numpy as np
import pytest

from llm_router import checks
from llm_router.evaluation.compare import agreement, always, blind_mix, evaluate
from llm_router.evaluation.llmrouterbench import FLAGSHIP, POOL, AnswerTable, normalise_answer
from llm_router.evaluation.train import split
from llm_router.features import classify_task, dense_features, hashed_ngrams
from llm_router.policies.predictor import CorrectnessPredictor, cheapest_above_bar


@pytest.mark.parametrize(
    ("text", "task"),
    [
        ("Write a Python function that reverses a list", "code"),
        ("Solve for $x$: $x^2 = 4$", "maths"),
        ("Extract the names as JSON", "extraction"),
        ("Draft an email to my landlord", "writing"),
        ("Who wrote Emma?", "question"),
        ("hello there", "chat"),
        ("", "chat"),
    ],
)
def test_tasks(text, task):
    assert classify_task(text) == task


def test_features_are_bounded_and_stable():
    text = "word " * 1_000_000
    index, value = hashed_ngrams(text)
    assert len(index) < 10 and np.linalg.norm(value) == pytest.approx(1)
    assert np.isfinite(dense_features(text)).all() and np.isfinite(dense_features("")).all()
    # Fixed slots: a saved predictor must mean the same thing in every process.
    assert sorted(hashed_ngrams("hello")[0].tolist()) == [907060870 & 32767]


def test_cheapest_above_bar():
    cost = {"a": 1.0, "b": 2.0, "c": 3.0}
    assert cheapest_above_bar({"a": 0.5, "b": 0.8, "c": 0.9}, cost, 0.7) == "b"
    assert cheapest_above_bar({"a": 0.5, "b": 0.6, "c": 0.65}, cost, 0.7) == "c"


def test_answers_and_verdicts():
    assert checks.final_answer("so Answer: **42**.", "Answer:") == "42"
    assert checks.final_answer("no marker", "Answer:") == ""
    assert checks.final_answer("x" * 500, None) == ""
    assert checks.verdict_is_pass("Looks right.\nPASS")
    assert not checks.verdict_is_pass("It does not PASS, so FAIL")
    assert not checks.verdict_is_pass("")
    assert normalise_answer(r"$\dfrac{3}{4}$") == normalise_answer(r"\frac34")


def table(n: int = 1200) -> AnswerTable:
    """Short maths questions the cheap models get right when easy, and code."""
    rng = np.random.default_rng(0)
    easy = rng.random(n) < 0.6
    prompts = [
        f"What is {i} {'plus one' if e else 'to the hard power'}?" for i, e in enumerate(easy)
    ]
    correct = np.ones((n, len(POOL)))
    correct[~easy, :-1] = 0
    answer = np.where(correct == 1, "right", "").astype("U20")
    for m in range(len(POOL) - 1):
        answer[~easy, m] = f"wrong{m}"
    cost = np.tile([0.001, 0.001, 0.003, 0.004, 0.006, 0.05], (n, 1))
    correct[: n // 50] = 0  # Some nobody can answer, so every model has both outcomes.
    return AnswerTable(prompts, np.array(["mmlupro"] * n), correct, cost, answer, POOL)


def test_split_has_no_overlap():
    train, calibration, test = split(table())
    assert len({*train, *calibration, *test}) == len(train) + len(calibration) + len(test) == 1200


def test_blind_mix_spends_no_more_than_allowed():
    t = table()
    for spend in (0.0001, 0.001, 0.02, 0.05, 1.0):
        shares = blind_mix(t, spend)
        assert shares.sum() == pytest.approx(1)
        assert shares @ t.cost.mean(0) <= max(spend, t.cost.mean(0).min()) + 1e-12


def test_agreement_pays_for_every_call():
    t = table()
    out = agreement(POOL[0], POOL[1], always(FLAGSHIP))(t)
    agree = (t.answer[:, 0] == t.answer[:, 1]) & (t.answer[:, 0] != "")
    assert out.cost[agree] == pytest.approx(0.002)
    assert out.cost[~agree] == pytest.approx(0.052)


def test_evaluation_finds_the_pattern_and_the_predictor_survives_saving(tmp_path):
    report, predictor = evaluate(table(), "synthetic")
    policies = report["slices"]["everything"]["policies"]
    assert policies["learned"]["passes"]
    assert not policies[f"always {FLAGSHIP}"]["passes"]
    path = tmp_path / "p.npz"
    predictor.save(path)
    again = CorrectnessPredictor.load(path)
    assert again.predict("What is 5 plus one?") == pytest.approx(
        predictor.predict("What is 5 plus one?")
    )
