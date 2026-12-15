"""The whole pipeline for one ticket: Triage -> Retrieval -> Resolution -> escalation gate."""
import asyncio
import time
from dataclasses import dataclass, field

from agent_framework.exceptions import AgentContentFilterException, ChatClientContentFilterException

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
    seconds: dict[str, float] = field(default_factory=dict)  # time per stage, plus the total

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
        started = time.perf_counter()
        seconds: dict[str, float] = {}

        # Triage and Retrieval don't need each other's results, so they run at the same time.
        (t, seconds["triage"], t_error), (found, seconds["retrieval"], r_error) = await asyncio.gather(
            _timed(triage(self.triage_agent, ticket_text)),
            _timed(retrieve(ticket_text, rewriter=self.rewriter)),
        )
        if _is_blocked(t_error) or _is_blocked(r_error):
            escalate, why = should_escalate(None, True, 0.0, None)
            seconds["total"] = _since(started)
            return Outcome(escalate=escalate, reason=why, blocked=True, seconds=seconds)
        if t_error or r_error:
            raise t_error or r_error
        query, hits = found
        top_score = hits[0]["score"] if hits else 0.0

        # Runs even when the gate will escalate, so the human gets a draft to start from.
        r, seconds["resolution"], res_error = await _timed(resolve(self.resolution_agent, ticket_text, hits))
        if _is_blocked(res_error):
            escalate, why = should_escalate(t, True, top_score, None)
            seconds["total"] = _since(started)
            return Outcome(escalate=escalate, reason=why, triage=t, blocked=True, query=query,
                           hits=hits, top_score=top_score, seconds=seconds)
        if res_error:
            raise res_error

        escalate, why = should_escalate(t, False, top_score, r)
        seconds["total"] = _since(started)
        return Outcome(escalate=escalate, reason=why, triage=t, query=query, hits=hits,
                       top_score=top_score, resolution=r, confidence=confidence(r, top_score), seconds=seconds)


def _since(started: float) -> float:
    return round(time.perf_counter() - started, 2)


async def _timed(coro):
    """Await coro and return (result, seconds, error) instead of raising."""
    started = time.perf_counter()
    try:
        return await coro, _since(started), None
    except Exception as error:
        return None, _since(started), error


def _is_blocked(error: Exception | None) -> bool:
    return isinstance(error, (BlockedByContentFilter, ChatClientContentFilterException, AgentContentFilterException))
