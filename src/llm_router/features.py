"""Task classification and numeric features, computed locally with no model call.

The same code runs when the learned policy is trained and when it serves traffic,
so a prompt always gets the same features in both places.
"""

from __future__ import annotations

import math
import re
import zlib

import numpy as np

TASKS = ("code", "maths", "extraction", "question", "writing", "chat")

_CODE = re.compile(
    r"```|\bdef \w+\(|\bclass \w+[:({]|#include|\bSELECT\b.+\bFROM\b|;\s*\n\s*}|"
    r"\b(python|javascript|typescript|java|rust|golang|c\+\+|sql|regex|stdin|stdout|"
    r"compile|traceback|unit tests?|pseudocode|time complexity|testcases?|test cases?|"
    r"(first|each|second) line (of (the )?input|contains)|leetcode|"
    r"return the (maximum|minimum|number))\b",
    re.I | re.S,
)
_MATHS = re.compile(
    r"\$[^$\n]+\$|\\(frac|sqrt|sum|int|log|cdot|begin|triangle|angle)|\b(integral|derivative|"
    r"equation|polynomial|probability that|prove that|theorem|triangle|integers?|real numbers?|"
    r"matrix|modulo|sequence|solve for)\b",
    re.I,
)
_EXTRACT = re.compile(
    r"\b(extract|json|parse|csv|fields?|schema|classify|categori[sz]e|label (this|the)|"
    r"convert (this|the)|table of)\b",
    re.I,
)
_WRITING = re.compile(
    r"\b(write|draft|rewrite|compose|summari[sz]e|translate|proofread|poem|story|essay|"
    r"blog|email|tweet|slogan)\b",
    re.I,
)
_QUESTION = re.compile(
    r"^\s*(who|what|when|where|which|why|how|is|are|does|did|in what|on what)\b|\?\s*$", re.I
)

HASH_BITS = 15
HASH_SIZE = 1 << HASH_BITS
DENSE_NAMES = (
    "log_chars",
    "digit_share",
    "symbol_share",
    "newline_share",
    "avg_word_len",
    "question_marks",
    "latex",
    *(f"task_{t}" for t in TASKS),
)
_WORD = re.compile(r"[A-Za-z]+|\d|[^\sA-Za-z\d]")
MAX_CHARS = 12_000  # Head and tail of longer prompts, which keeps routing time bounded.


def classify_task(text: str) -> str:
    """Return one task name from TASKS. Rules only, checked from most to least specific."""
    sample = clip(text)
    code = len(_CODE.findall(sample))
    maths = len(_MATHS.findall(sample))
    if code and code >= maths / 2:
        return "code"
    if maths:
        return "maths"
    if _EXTRACT.search(sample):
        return "extraction"
    if _WRITING.search(sample):
        return "writing"
    if _QUESTION.search(sample):
        return "question"
    return "chat"


def clip(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    half = MAX_CHARS // 2
    return text[:half] + "\n" + text[-half:]


def dense_features(text: str) -> np.ndarray:
    sample = clip(text)
    n = max(len(sample), 1)
    words = sample.split()
    task = classify_task(sample)
    return np.array(
        [
            math.log1p(len(text)) / 10,
            sum(c.isdigit() for c in sample) / n,
            sum(not c.isalnum() and not c.isspace() for c in sample) / n,
            sample.count("\n") / n,
            min(sum(map(len, words)) / max(len(words), 1), 20) / 10,
            min(sample.count("?"), 5) / 5,
            min(sample.count("\\"), 20) / 20,
            *(1.0 if task == t else 0.0 for t in TASKS),
        ],
        dtype=np.float32,
    )


def hashed_ngrams(text: str) -> tuple[np.ndarray, np.ndarray]:
    """Word unigrams and bigrams hashed into HASH_SIZE slots, sublinear counts, unit length."""
    tokens = [t.lower() for t in _WORD.findall(clip(text))]
    counts: dict[int, int] = {}
    previous = ""
    for token in tokens:
        for gram in (token, f"{previous} {token}") if previous else (token,):
            # crc32 rather than hash(): Python salts hash() differently in every process.
            slot = zlib.crc32(gram.encode()) & (HASH_SIZE - 1)
            counts[slot] = counts.get(slot, 0) + 1
        previous = token
    if not counts:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float32)
    index = np.fromiter(counts.keys(), dtype=np.int64, count=len(counts))
    value = 1 + np.log(np.fromiter(counts.values(), dtype=np.float32, count=len(counts)))
    return index, (value / np.linalg.norm(value)).astype(np.float32)
