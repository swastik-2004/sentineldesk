"""The escalation gate: plain code that decides whether a ticket goes to a human. Swastik writes this.

Check your work with:  python -m sentineldesk.gate
"""
from typing import Literal

from sentineldesk.retrieval import NO_MATCH_THRESHOLD  # 2.0: below it, the KB has no answer
from sentineldesk.schemas import ResolutionResult, TriageResult


def confidence(resolution: ResolutionResult, top_score: float) -> Literal["high", "medium", "low"]:
    """How sure are we that the drafted answer actually solves the ticket?

    resolution: what the Resolution agent reported (fit, ticket_clear, ...)
    top_score:  the semantic score of the best search result (0 to 4)
    """
    if resolution.fit == "none" or not resolution.ticket_clear:
        return "low"
    if top_score < NO_MATCH_THRESHOLD:
        return "low"
    if resolution.fit == "partial":
        return "medium"
    return "high"
    


def should_escalate(triage: TriageResult | None, blocked: bool, top_score: float,
                    resolution: ResolutionResult | None) -> tuple[bool, str]:
    if blocked:
        return True, "blocked by the content filter"
    if triage is not None and triage.severity == "P1":
        return True, "P1 incident"
    if top_score < NO_MATCH_THRESHOLD:
        return True, "no KB article matches"
    if resolution is not None and resolution.escalation_condition_met:
        return True, "the article says a human is needed"
    c = confidence(resolution, top_score)
    if c == "low":
        return True, "the article doesn't fit or the ticket is too vague"
    if c == "medium":
        return True, "the article only partly fits"
    return False, "answered automatically"


if __name__ == "__main__":
    def tri(severity="P3"):
        return TriageResult(reason="x", severity=severity, category="email")

    def res(fit="full", clear=True, condition=False):
        return ResolutionResult(reason="x", article_id="KB-EML-001", fit=fit, ticket_clear=clear,
                                escalation_condition_met=condition, answer="x")

    cases = [
        ("blocked by the content filter", dict(triage=None, blocked=True, top_score=0.0, resolution=None), True),
        ("P1 incident", dict(triage=tri("P1"), blocked=False, top_score=3.5, resolution=res()), True),
        ("no KB article matches", dict(triage=tri(), blocked=False, top_score=1.5, resolution=res()), True),
        ("the article says a human is needed", dict(triage=tri("P2"), blocked=False, top_score=3.5,
                                                    resolution=res(condition=True)), True),
        ("the article doesn't fit", dict(triage=tri(), blocked=False, top_score=2.4, resolution=res(fit="none")), True),
        ("the ticket is too vague", dict(triage=tri(), blocked=False, top_score=2.4, resolution=res(clear=False)), True),
        ("clear ticket, full fit, strong match", dict(triage=tri(), blocked=False, top_score=3.2,
                                                      resolution=res()), False),
    ]
    for name, kwargs, expected in cases:
        escalate, reason = should_escalate(**kwargs)
        assert escalate is expected, f"{name}: expected escalate={expected}, got {escalate} ({reason})"
        assert isinstance(reason, str) and reason, f"{name}: return a reason"
    assert confidence(res(fit="none"), 3.5) == "low"
    assert confidence(res(clear=False), 3.5) == "low"
    assert confidence(res(), 3.5) == "high"
    print("All checks passed")
