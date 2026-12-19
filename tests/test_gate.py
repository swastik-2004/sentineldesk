"""The escalation gate (sentineldesk/gate.py): every rule, in the order it is checked."""
import pytest

from sentineldesk.gate import confidence, should_escalate
from sentineldesk.schemas import ResolutionResult, TriageResult


def tri(severity="P3"):
    return TriageResult(reason="x", severity=severity, category="email")


def res(fit="full", clear=True, condition=False):
    return ResolutionResult(reason="x", article_id="KB-EML-001", fit=fit, ticket_clear=clear,
                            escalation_condition_met=condition, answer="x")


CASES = [
    ("blocked by the content filter", dict(triage=None, blocked=True, top_score=0.0, resolution=None), True),
    ("P1 incident", dict(triage=tri("P1"), blocked=False, top_score=3.5, resolution=res()), True),
    ("no KB article matches", dict(triage=tri(), blocked=False, top_score=1.5, resolution=res()), True),
    ("the article says a human is needed",
     dict(triage=tri("P2"), blocked=False, top_score=3.5, resolution=res(condition=True)), True),
    ("the article doesn't fit", dict(triage=tri(), blocked=False, top_score=2.4, resolution=res(fit="none")), True),
    ("the ticket is too vague", dict(triage=tri(), blocked=False, top_score=2.4, resolution=res(clear=False)), True),
    ("the article only partly fits",
     dict(triage=tri(), blocked=False, top_score=3.2, resolution=res(fit="partial")), True),
    ("clear ticket, full fit, strong match", dict(triage=tri(), blocked=False, top_score=3.2, resolution=res()), False),
]


@pytest.mark.parametrize("name, kwargs, expected", CASES, ids=[c[0] for c in CASES])
def test_should_escalate(name, kwargs, expected):
    escalate, reason = should_escalate(**kwargs)
    assert escalate is expected, f"{name}: got escalate={escalate} ({reason})"
    assert isinstance(reason, str) and reason


def test_no_match_threshold_boundary():
    """Decision 13: "no KB hit" means a top score BELOW 2.0, so exactly 2.0 still counts as a match."""
    assert should_escalate(tri(), False, 2.0, res()) == (False, "answered automatically")
    assert should_escalate(tri(), False, 1.99, res()) == (True, "no KB article matches")


@pytest.mark.parametrize("fit, clear, top_score, expected", [
    ("none", True, 3.5, "low"),
    ("full", False, 3.5, "low"),
    ("full", True, 1.9, "low"),
    ("partial", True, 3.5, "medium"),
    ("full", True, 3.5, "high"),
])
def test_confidence(fit, clear, top_score, expected):
    assert confidence(res(fit=fit, clear=clear), top_score) == expected
