"""Measure matcher accuracy against hand labels. Pure, no I/O."""

from __future__ import annotations

import random
from collections import defaultdict

from .matching import Match
from .models import Kind

LEVELS = ("high", "medium", "low")


def sample_matches(matches: list[Match], per_level: int, seed: int = 0) -> list[Match]:
    """Random photo matches, up to per_level from each confidence level (videos can't be shown side by side yet)."""
    rng = random.Random(seed)  # fixed seed: the same sample every run
    by_level = defaultdict(list)
    for m in matches:
        if m.icloud.kind is Kind.PHOTO:
            by_level[m.confidence].append(m)
    out = []
    for level in LEVELS:
        pool = by_level[level]
        out += rng.sample(pool, min(per_level, len(pool)))
    return out


def precision_by_level(labels: list[dict]) -> dict[str, tuple[int, int]]:
    """labels: [{"confidence": "high", "label": "same"|"different"|"unsure"}] -> {level: (correct, judged)}."""
    result = {}
    for level in LEVELS:
        judged = [x["label"] for x in labels if x["confidence"] == level and x["label"] in ("same", "different")]
        result[level] = (judged.count("same"), len(judged))
    return result
