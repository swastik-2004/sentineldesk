"""The data shapes passed between agents (sentineldesk/schemas.py)."""
import json
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from sentineldesk.schemas import ResolutionResult, TriageResult

ROOT = Path(__file__).resolve().parent.parent


def test_valid_triage_result():
    ok = TriageResult(severity="P3", category="email", reason="One user, Outlook web works.")
    assert ok.severity == "P3" and ok.category == "email"


@pytest.mark.parametrize("bad", [
    {"severity": "P5", "category": "email", "reason": "x"},
    {"severity": "p3", "category": "email", "reason": "x"},
    {"severity": "P3", "category": "printer", "reason": "x"},
])
def test_triage_rejects_bad_values(bad):
    with pytest.raises(ValidationError):
        TriageResult(**bad)


def valid_resolution():
    return ResolutionResult(reason="x", article_id="KB-EML-001", fit="full", ticket_clear=True,
                            escalation_condition_met=False, answer="Turn off Work Offline.")


def test_valid_resolution_result():
    r = valid_resolution()
    assert r.fit == "full" and r.escalation_condition_met is False


@pytest.mark.parametrize("bad", [{"fit": "maybe"}, {"fit": "Full"}, {"ticket_clear": "sometimes"}])
def test_resolution_rejects_bad_values(bad):
    with pytest.raises(ValidationError):
        ResolutionResult(**{**valid_resolution().model_dump(), **bad})


def test_every_eval_category_is_a_valid_triage_category():
    """If the schema and the eval set disagree, some tickets could never be scored as correct."""
    allowed = set(get_args(TriageResult.model_fields["category"].annotation))
    tickets = json.loads((ROOT / "data" / "eval_tickets.json").read_text(encoding="utf-8"))
    assert {t["category"] for t in tickets} <= allowed
