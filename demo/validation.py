"""Detection metrics vs synthetic ground truth (plan §10.4).

Compares propagation output against the planted fraud labels to report
precision / recall / F1 — proving the algorithm works **without** feeding any
label into the live path (invariant I2). Metrics are reported, not asserted to
a brittle threshold.
"""

from __future__ import annotations

from collections.abc import Iterable


def evaluate(
    predicted_ids: Iterable[str],
    truth_ids: Iterable[str],
    seed_ids: Iterable[str],
) -> dict[str, float]:
    """Score detection of *non-seed* fraud entities among the top predictions.

    Seeds are excluded from both sides: they were given to the algorithm, so
    crediting their detection would inflate the score. We measure how well
    propagation surfaces the *rest* of each planted ring.
    """

    seeds = set(seed_ids)
    truth = set(truth_ids) - seeds
    predicted = set(predicted_ids) - seeds

    if not predicted:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "to_detect": float(len(truth))}

    true_positives = len(predicted & truth)
    precision = true_positives / len(predicted)
    recall = true_positives / len(truth) if truth else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "to_detect": float(len(truth)),
        "detected": float(true_positives),
    }


__all__ = ["evaluate"]
