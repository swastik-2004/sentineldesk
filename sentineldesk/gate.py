"""The escalation gate: plain code that decides whether a ticket goes to a human. Swastik writes this.

Tests: tests/test_gate.py (run all with: pytest)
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
