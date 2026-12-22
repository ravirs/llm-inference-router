"""Predicts, for each model, the chance that it answers a prompt correctly.

One logistic regression per model. Weights are plain numpy arrays, so serving needs
neither scikit-learn nor pickle.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from llm_router.features import HASH_SIZE, dense_features, hashed_ngrams

FORMAT_VERSION = 1


@dataclass(frozen=True)
class CorrectnessPredictor:
    models: tuple[str, ...]
    hashed: np.ndarray  # shape (models, HASH_SIZE)
    dense: np.ndarray  # shape (models, dense features)
    bias: np.ndarray  # shape (models,)
    quality_bar: float  # Chosen on calibration prompts, never on the held-out test.
    trained_on: str

    def predict(self, text: str) -> dict[str, float]:
        index, value = hashed_ngrams(text)
        score = self.hashed[:, index] @ value + self.dense @ dense_features(text) + self.bias
        chance = 1 / (1 + np.exp(-score))
        return {m: float(p) for m, p in zip(self.models, chance, strict=True)}

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = {
            "format": FORMAT_VERSION,
            "models": self.models,
            "quality_bar": self.quality_bar,
            "trained_on": self.trained_on,
        }
        np.savez_compressed(
            path,
            meta=np.array(json.dumps(meta)),
            hashed=self.hashed.astype(np.float32),
            dense=self.dense.astype(np.float32),
            bias=self.bias.astype(np.float32),
        )

    @classmethod
    def load(cls, path: Path) -> CorrectnessPredictor:
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            if meta["format"] != FORMAT_VERSION or z["hashed"].shape[1] != HASH_SIZE:
                raise ValueError(f"{path} was trained with an incompatible version; retrain it")
            return cls(
                tuple(meta["models"]),
                z["hashed"],
                z["dense"],
                z["bias"],
                float(meta["quality_bar"]),
                str(meta["trained_on"]),
            )


def cheapest_above_bar(chance: dict[str, float], cost: dict[str, float], bar: float) -> str:
    """The cheapest model that clears the bar, or the likeliest one when none does."""
    if not chance:
        raise ValueError("no models to choose from")
    good = [m for m, p in chance.items() if p >= bar]
    if good:
        return min(good, key=lambda m: (cost[m], -chance[m]))
    return max(chance, key=lambda m: (chance[m], -cost[m]))
