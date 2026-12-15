"""Evaluation metrics. Swastik writes these.

Check your work with:  python -m sentineldesk.metrics
"""


def hit_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int) -> bool:
    """Returns True if any of the relevant_ids are in the top k retrieved_ids."""
    if not relevant_ids:
        raise ValueError("relevant_ids is empty: hit@k is undefined for tickets with no correct article")
    if k <= 0:
        raise ValueError("k must be a positive integer")
    if not retrieved_ids:
        return False  # No results retrieved, so no hits
    return any(rid in retrieved_ids[:k] for rid in relevant_ids)


def precision_recall(predicted: list[bool], expected: list[bool]) -> tuple[float, float]:
    """Precision and recall for "escalate" (True = sent to a human).

    predicted: what the gate decided for each ticket
    expected:  what the eval set says should have happened, in the same order

    precision: of the tickets the gate escalated, the share that really needed a human
    recall:    of the tickets that really needed a human, the share the gate escalated
    """
    if len(predicted) != len(expected):
        raise ValueError("predicted and expected must have the same length")
    true_positive = sum(p and e for p, e in zip(predicted, expected))
    false_positive = sum(p and not e for p, e in zip(predicted, expected))
    false_negative = sum(not p and e for p, e in zip(predicted, expected))

    precision = true_positive / (true_positive + false_positive) if (true_positive + false_positive) > 0 else 0.0
    recall = true_positive / (true_positive + false_negative) if (true_positive + false_negative) > 0 else 0.0

    return precision, recall


if __name__ == "__main__":
    assert hit_at_k(["A", "B", "C"], ["C"], 3) is True
    assert hit_at_k(["A", "B", "C"], ["C"], 2) is False      # C is 3rd, so not in the top 2
    assert hit_at_k(["A", "B", "C"], ["X", "A"], 1) is True  # any one relevant id is enough
    assert hit_at_k(["A"], ["A"], 3) is True                 # fewer results than k is fine
    assert hit_at_k([], ["A"], 3) is False                   # search returned nothing

    p, r = precision_recall([True, True, False, False], [True, False, True, False])
    assert (p, r) == (0.5, 0.5), (p, r)
    p, r = precision_recall([True, True, True], [True, True, False])
    assert abs(p - 2 / 3) < 1e-9 and r == 1.0, (p, r)
    p, r = precision_recall([False, True], [True, True])
    assert p == 1.0 and r == 0.5, (p, r)
    print("All checks passed")
