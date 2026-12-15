"""SentinelDesk as a web service.

Run from the project folder:   uvicorn sentineldesk.api:app
Then open http://127.0.0.1:8000/docs to send tickets from the browser.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from pydantic import BaseModel, Field

from sentineldesk.clients import close_clients
from sentineldesk.pipeline import Pipeline


class TicketIn(BaseModel):
    text: str = Field(min_length=3, max_length=4000, description="The ticket, as the user wrote it")


class TicketOut(BaseModel):
    escalate: bool = Field(description="True = sent to a human")
    reason: str = Field(description="Why the gate decided this")
    reply: str = Field(description="What the user sees")
    severity: str | None
    category: str | None
    article_id: str | None = Field(description="The KB article the answer is based on")
    confidence: str | None
    search_query: str | None = Field(description="What retrieval actually searched for")
    seconds: dict[str, float] = Field(description="Time spent in each stage")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pipeline = Pipeline()  # agents built once at startup, reused by every request
    yield
    await close_clients()            # close the shared Azure connections on shutdown


app = FastAPI(title="SentinelDesk", description="Multi-agent IT helpdesk triage", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/tickets", response_model=TicketOut)
async def submit_ticket(ticket: TicketIn, request: Request) -> TicketOut:
    o = await request.app.state.pipeline.handle(ticket.text)
    return TicketOut(
        escalate=o.escalate,
        reason=o.reason,
        reply=o.reply,
        severity=o.triage.severity if o.triage else None,
        category=o.triage.category if o.triage else None,
        article_id=o.resolution.article_id if o.resolution else None,
        confidence=o.confidence,
        search_query=o.query,
        seconds=o.seconds,
    )
