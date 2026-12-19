"""Eval metrics (sentineldesk/metrics.py)."""
import pytest

from sentineldesk.metrics import hit_at_k, precision_recall


@pytest.mark.parametrize("retrieved, relevant, k, expected", [
    (["A", "B", "C"], ["C"], 3, True),
    (["A", "B", "C"], ["C"], 2, False),       # C is 3rd, so not in the top 2
    (["A", "B", "C"], ["X", "A"], 1, True),   # any one relevant id is enough
    (["A"], ["A"], 3, True),                  # fewer results than k is fine
    ([], ["A"], 3, False),                    # search returned nothing
])
def test_hit_at_k(retrieved, relevant, k, expected):
    assert hit_at_k(retrieved, relevant, k) is expected


def test_hit_at_k_is_undefined_without_a_correct_article():
    with pytest.raises(ValueError):
        hit_at_k(["A"], [], 3)


def test_hit_at_k_needs_a_positive_k():
    with pytest.raises(ValueError):
        hit_at_k(["A"], ["A"], 0)


@pytest.mark.parametrize("predicted, expected, precision, recall", [
    ([True, True, False, False], [True, False, True, False], 0.5, 0.5),
    ([True, True, True], [True, True, False], 2 / 3, 1.0),
    ([False, True], [True, True], 1.0, 0.5),
])
def test_precision_recall(predicted, expected, precision, recall):
    p, r = precision_recall(predicted, expected)
    assert p == pytest.approx(precision)
    assert r == pytest.approx(recall)


def test_precision_recall_needs_equal_lengths():
    with pytest.raises(ValueError):
        precision_recall([True], [True, False])


def test_precision_recall_is_zero_when_undefined():
    assert precision_recall([False], [False]) == (0.0, 0.0)
