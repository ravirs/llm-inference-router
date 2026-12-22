"""Train the correctness predictor on recorded answers."""

from __future__ import annotations

import numpy as np

from llm_router.evaluation.llmrouterbench import AnswerTable
from llm_router.features import HASH_SIZE, dense_features, hashed_ngrams
from llm_router.policies.predictor import CorrectnessPredictor

# Inverse regularisation strength. Picked on the calibration prompts.
ALPHA = 0.25


def split(table: AnswerTable, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """50% train, 20% calibration, 30% held-out test, with the same dataset mix in each."""
    rng = np.random.default_rng(seed)
    parts: tuple[list, list, list] = ([], [], [])
    for name in np.unique(table.dataset):
        index = rng.permutation(np.flatnonzero(table.dataset == name))
        a, b = int(0.5 * len(index)), int(0.7 * len(index))
        for part, chunk in zip(parts, (index[:a], index[a:b], index[b:]), strict=True):
            part.append(chunk)
    train, calibration, test = (np.sort(np.concatenate(p)) for p in parts)
    return train, calibration, test


def fit(table: AnswerTable, trained_on: str) -> CorrectnessPredictor:
    import scipy.sparse as sp
    from sklearn.linear_model import LogisticRegression

    rows, cols, values = [], [], []
    for i, prompt in enumerate(table.prompts):
        index, value = hashed_ngrams(prompt)
        rows.append(np.full(len(index), i))
        cols.append(index)
        values.append(value)
    hashed = sp.csr_matrix(
        (np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))),
        shape=(len(table), HASH_SIZE),
    )
    dense = np.stack([dense_features(p) for p in table.prompts])
    x = sp.hstack([hashed, sp.csr_matrix(dense)]).tocsr()
    weights, bias = [], []
    for column, model in enumerate(table.models):
        y = table.correct[:, column]
        if len(np.unique(y)) < 2:
            raise ValueError(f"{model} was always right or always wrong; nothing to learn from")
        fitted = LogisticRegression(alpha=ALPHA, max_iter=2000).fit(x, y)
        weights.append(fitted.coef_[0])
        bias.append(fitted.intercept_[0])
    coef = np.stack(weights)
    return CorrectnessPredictor(
        table.models,
        coef[:, :HASH_SIZE].astype(np.float32),
        coef[:, HASH_SIZE:].astype(np.float32),
        np.array(bias, dtype=np.float32),
        quality_bar=0.5,
        trained_on=trained_on,
    )
