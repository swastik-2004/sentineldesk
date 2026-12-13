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

if __name__ == "__main__":
    assert hit_at_k(["A", "B", "C"], ["C"], 3) is True
    assert hit_at_k(["A", "B", "C"], ["C"], 2) is False      # C is 3rd, so not in the top 2
    assert hit_at_k(["A", "B", "C"], ["X", "A"], 1) is True  # any one relevant id is enough
    assert hit_at_k(["A"], ["A"], 3) is True                 # fewer results than k is fine
    assert hit_at_k([], ["A"], 3) is False                   # search returned nothing
    print("All checks passed")
