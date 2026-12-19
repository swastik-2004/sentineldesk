"""Replays the saved full-pipeline run through the CURRENT gate, with no model calls.

Fails if a change to the gate misses a ticket that needs a human, lets precision drop,
or changes decisions without the saved results being regenerated.
"""
import json
from pathlib import Path

from sentineldesk.gate import should_escalate
from sentineldesk.metrics import precision_recall
from sentineldesk.schemas import ResolutionResult, TriageResult

ROOT = Path(__file__).resolve().parent.parent
ROWS = json.loads((ROOT / "results" / "pipeline_gpt-4o.json").read_text(encoding="utf-8"))


def replay():
    decisions = []
    for r in ROWS:
        triage = TriageResult(**r["triage"]) if r["triage"] else None
        resolution = ResolutionResult(**r["resolution"]) if r["resolution"] else None
        escalate, _ = should_escalate(triage, r["blocked"], r["top_score"], resolution)
        decisions.append(escalate)
    return decisions


def test_replay_catches_every_ticket_that_needs_a_human():
    _, recall = precision_recall(replay(), [r["should_escalate"] for r in ROWS])
    assert recall == 1.0


def test_replay_precision_stays_at_least_85_percent():
    precision, _ = precision_recall(replay(), [r["should_escalate"] for r in ROWS])
    assert precision >= 0.85


def test_replay_matches_the_saved_decisions():
    changed = [r["id"] for r, now in zip(ROWS, replay()) if now != r["escalate"]]
    assert changed == []
