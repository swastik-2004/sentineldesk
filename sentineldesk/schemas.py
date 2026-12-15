"""Shapes of the data passed between the agents. Swastik writes these.

Check your work with:  python -m sentineldesk.schemas
"""
from typing import Literal
from pydantic import BaseModel


class TriageResult(BaseModel):
    reason: str
    severity: Literal["P1", "P2", "P3", "P4"]
    category: Literal["network", "email", "identity", "hardware", "printing", "software","collaboration", "security", "endpoint", "business_apps", "other"]

class ResolutionResult(BaseModel):
    reason: str
    article_id: str
    fit: Literal["full", "partial", "none"]
    ticket_clear:bool
    escalation_condition_met: bool
    answer: str



if __name__ == "__main__":
    from pydantic import ValidationError

    ok = TriageResult(severity="P3", category="email", reason="One user, Outlook web works.")
    assert ok.severity == "P3" and ok.category == "email"
    for bad in ({"severity": "P5", "category": "email", "reason": "x"},
                {"severity": "p3", "category": "email", "reason": "x"},
                {"severity": "P3", "category": "printer", "reason": "x"}):
        try:
            TriageResult(**bad)
        except ValidationError:
            continue
        raise AssertionError(f"Should have been rejected: {bad}")

    r = ResolutionResult(reason="x", article_id="KB-EML-001", fit="full", ticket_clear=True,
                         escalation_condition_met=False, answer="Turn off Work Offline.")
    assert r.fit == "full" and r.escalation_condition_met is False
    for bad in ({"fit": "maybe"}, {"fit": "Full"}, {"ticket_clear": "sometimes"}):
        try:
            ResolutionResult(**{**r.model_dump(), **bad})
        except ValidationError:
            continue
        raise AssertionError(f"Should have been rejected: {bad}")
    print("All checks passed")
