"""Turn the public LLMRouterBench release into one table of recorded answers.

Every model in the pool answered every prompt once, so any policy can be scored
by looking up the answers it would have received. No model is called.

Download: https://huggingface.co/datasets/NPULH/LLMRouterBench (MIT; the underlying
datasets keep their own licences, so the prepared table is not committed).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Cheapest to dearest on average. The last one is the "always use the flagship" baseline.
POOL = (
    "qwen3-235b-a22b-2507",
    "deepseek-v3.1-terminus",
    "gemini-2.5-flash",
    "gpt-5-chat",
    "claude-sonnet-4",
    "gpt-5",
)
FLAGSHIP = "gpt-5"

# Left out: HLE (GPT-5's cost is missing on 507 of 2,158 prompts) and ARC-AGI (the
# recorded query is only a task number). Agent benchmarks are not single requests.
DATASETS = {
    "mmlupro": "mmlupro/test_3000",
    "gpqa": "gpqa/test",
    "livecodebench": "livecodebench/test",
    "livemathbench": "livemathbench/test",
    "aime": "aime/hybrid",
    "simpleqa": "simpleqa/test",
}

# In SimpleQA the recorded "prediction" is the grader's verdict, not the model's answer.
# Comparing those would leak the score into the agreement check.
NO_COMPARABLE_ANSWER = {"simpleqa", "livecodebench"}


@dataclass(frozen=True)
class AnswerTable:
    prompts: list[str]
    dataset: np.ndarray  # str, shape (n,)
    correct: np.ndarray  # 0/1, shape (n, models)
    cost: np.ndarray  # US dollars per request, shape (n, models)
    answer: np.ndarray  # str, the final answer parsed from each reply, "" when none
    models: tuple[str, ...]

    def __len__(self) -> int:
        return len(self.prompts)

    def subset(self, index: np.ndarray) -> AnswerTable:
        return AnswerTable(
            [self.prompts[i] for i in index],
            self.dataset[index],
            self.correct[index],
            self.cost[index],
            self.answer[index],
            self.models,
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            prompts=np.frombuffer(json.dumps(self.prompts).encode(), dtype=np.uint8),
            dataset=self.dataset.astype("U"),
            correct=self.correct,
            cost=self.cost,
            answer=self.answer.astype("U"),
            models=np.array(self.models, dtype="U"),
        )

    @classmethod
    def load(cls, path: Path) -> AnswerTable:
        with np.load(path, allow_pickle=False) as z:
            return cls(
                json.loads(z["prompts"].tobytes()),
                z["dataset"],
                z["correct"],
                z["cost"],
                z["answer"],
                tuple(str(m) for m in z["models"]),
            )


def normalise_answer(value: object) -> str:
    """A comparable form of a short answer. Long answers, such as code, become ""."""
    text = re.sub(r"\\(left|right|,|;|!|text|mathrm|displaystyle)|[\s${}]", "", str(value or ""))
    text = text.replace("dfrac", "frac").strip(".").lower()
    return text if len(text) <= 80 else ""


def _read(job: tuple[str, str]) -> dict[int, tuple[str, float, float, bool, str]]:
    folder, model = job
    files = sorted(Path(folder, model).glob("*.json"))
    if len(files) != 1:
        raise ValueError(f"expected one result file in {folder}/{model}, found {len(files)}")
    records = json.loads(files[0].read_text())["records"]
    return {
        int(r["index"]): (
            str(r["origin_query"]),
            float(r["score"]),
            float(r.get("cost") or 0),
            bool(str(r.get("raw_output") or "").strip()),
            normalise_answer(r.get("prediction")),
        )
        for r in records
    }


def prepare(release: Path) -> tuple[AnswerTable, dict[str, Counter]]:
    """Join the pool's answers by prompt. Prompts with a missing cost or answer are dropped."""
    prompts: list[str] = []
    dataset: list[str] = []
    correct: list[list[float]] = []
    cost: list[list[float]] = []
    answer: list[list[str]] = []
    dropped: dict[str, Counter] = {}
    seen: set[str] = set()
    jobs = [(str(release / folder), model) for folder in DATASETS.values() for model in POOL]
    with ProcessPoolExecutor() as pool:
        loaded = dict(zip(jobs, pool.map(_read, jobs), strict=True))
    for name, folder in DATASETS.items():
        by_model = [loaded[(str(release / folder), model)] for model in POOL]
        dropped[name] = Counter()
        for index in sorted(by_model[0]):
            rows = [m[index] for m in by_model if index in m]
            if len(rows) < len(POOL):
                dropped[name]["not answered by every model"] += 1
                continue
            text = rows[0][0]
            if any(r[0] != text for r in rows):
                dropped[name]["prompt text differs"] += 1
            elif any(r[2] <= 0 or not r[3] for r in rows):
                dropped[name]["missing cost or empty answer"] += 1
            elif text in seen:
                dropped[name]["duplicate prompt"] += 1
            else:
                seen.add(text)
                prompts.append(text)
                dataset.append(name)
                correct.append([r[1] for r in rows])
                cost.append([r[2] for r in rows])
                answer.append(["" if name in NO_COMPARABLE_ANSWER else r[4] for r in rows])
    table = AnswerTable(
        prompts, np.array(dataset), np.array(correct), np.array(cost), np.array(answer), POOL
    )
    if not np.isin(table.correct, (0.0, 1.0)).all():
        raise ValueError("expected every score to be 0 or 1")
    return table, dropped
