"""Shapes of the data passed between the agents. Swastik writes these.

Tests: tests/test_schemas.py (run all with: pytest)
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
