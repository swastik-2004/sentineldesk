"""The whole pipeline for one ticket: Triage -> Retrieval -> Resolution -> escalation gate."""
from dataclasses import dataclass, field

from sentineldesk.gate import confidence, should_escalate
from sentineldesk.resolution import build_resolution_agent, resolve
from sentineldesk.retrieval import build_rewriter, retrieve
from sentineldesk.schemas import ResolutionResult, TriageResult
from sentineldesk.triage import BlockedByContentFilter, build_triage_agent, triage


@dataclass
class Outcome:
    escalate: bool
    reason: str                      # the gate's reason, for the human
    triage: TriageResult | None = None
    blocked: bool = False
    query: str | None = None         # what retrieval actually searched
    hits: list[dict] = field(default_factory=list)
    top_score: float = 0.0
    resolution: ResolutionResult | None = None
    confidence: str | None = None

    @property
    def reply(self) -> str:
        """What the user sees."""
        if self.escalate:
            return "Thanks, a technician will pick up your ticket."
        return self.resolution.answer


class Pipeline:
    """Builds the agents once and reuses them for every ticket."""

    def __init__(self, model: str | None = None) -> None:
        self.triage_agent = build_triage_agent(model)
        self.rewriter = build_rewriter(model)
        self.resolution_agent = build_resolution_agent(model)

    async def handle(self, ticket_text: str) -> Outcome:
        try:
            t = await triage(self.triage_agent, ticket_text)
        except BlockedByContentFilter:
            escalate, why = should_escalate(None, True, 0.0, None)
            return Outcome(escalate=escalate, reason=why, blocked=True)

        query, hits = await retrieve(ticket_text, rewriter=self.rewriter)
        top_score = hits[0]["score"] if hits else 0.0

        try:
            # Runs even when the gate will escalate, so the human gets a draft to start from.
            r = await resolve(self.resolution_agent, ticket_text, hits)
        except BlockedByContentFilter:
            escalate, why = should_escalate(t, True, top_score, None)
            return Outcome(escalate=escalate, reason=why, triage=t, blocked=True, query=query,
                           hits=hits, top_score=top_score)

        escalate, why = should_escalate(t, False, top_score, r)
        return Outcome(escalate=escalate, reason=why, triage=t, query=query, hits=hits,
                       top_score=top_score, resolution=r, confidence=confidence(r, top_score))
