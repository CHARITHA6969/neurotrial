"""Deterministic scoring for Neurotrial's retrieval and citation behaviour.

A retrieved chunk counts as *relevant* when it contains one of the case's
evidence snippets (whitespace-normalized, case-sensitive). Gold labels are
snippets rather than chunk ids so the eval keeps working when chunk size or
overlap changes.
"""

from __future__ import annotations

import random
import re


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def relevance_flags(chunks: list[str], evidence: list[str]) -> list[bool]:
    """For each retrieved chunk (in rank order), whether it holds any evidence snippet."""
    snippets = [normalize(e) for e in evidence]
    return [any(s in normalize(chunk) for s in snippets) for chunk in chunks]


def evidence_recall(chunks: list[str], evidence: list[str]) -> float:
    """Share of evidence snippets found in at least one retrieved chunk."""
    if not evidence:
        raise ValueError("evidence_recall needs at least one evidence snippet")
    joined = [normalize(c) for c in chunks]
    found = sum(1 for e in evidence if any(normalize(e) in c for c in joined))
    return found / len(evidence)


def hit_at_1(flags: list[bool]) -> float:
    return 1.0 if flags and flags[0] else 0.0


def reciprocal_rank(flags: list[bool]) -> float:
    for rank, relevant in enumerate(flags, start=1):
        if relevant:
            return 1.0 / rank
    return 0.0


def context_precision(flags: list[bool]) -> float:
    """RAGAS-style context precision: mean of precision@i over the relevant ranks.

    Rewards rankings that put relevant chunks above irrelevant ones, and, unlike
    plain precision@k, is not capped when only one chunk can be relevant.
    """
    relevant_seen = 0
    total = 0.0
    for rank, relevant in enumerate(flags, start=1):
        if relevant:
            relevant_seen += 1
            total += relevant_seen / rank
    return total / relevant_seen if relevant_seen else 0.0


def citation_labels(answer: str) -> set[str]:
    return {label.upper() for label in re.findall(r"\[(S\d+)\]", answer, flags=re.IGNORECASE)}


def bootstrap_ci(values: list[float], reps: int = 2000, seed: int = 7) -> tuple[float, float]:
    """95% percentile bootstrap interval for a mean; seeded so reruns match."""
    if not values:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]
