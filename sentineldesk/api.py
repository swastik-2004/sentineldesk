"""SentinelDesk as a web service.

Run from the project folder:   uvicorn sentineldesk.api:app
Then open http://127.0.0.1:8000/ for the demo page, or /docs for the API.
"""
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from sentineldesk import config
from sentineldesk.clients import close_clients
from sentineldesk.guard import Guard
from sentineldesk.pipeline import Pipeline


# Our own log lines at INFO; Azure SDK loggers stay at WARNING (they log every HTTP call at INFO).
logging.basicConfig(format="%(asctime)s %(name)s: %(message)s")
logging.getLogger("sentineldesk").setLevel(logging.INFO)
log = logging.getLogger(__name__)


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
    app.state.guard = Guard(config.PER_IP_LIMIT, config.PER_IP_WINDOW_SECONDS, config.DAILY_CAP)
    log.info("guard limits: %d per IP per %.0f s, %d per day",
             config.PER_IP_LIMIT, config.PER_IP_WINDOW_SECONDS, config.DAILY_CAP)
    yield
    await close_clients()            # close the shared Azure connections on shutdown


app = FastAPI(title="SentinelDesk", description="Multi-agent IT helpdesk triage", lifespan=lifespan)


def client_ip(request: Request) -> str:
    """The caller's IP address.

    In Azure, requests arrive through Container Apps' ingress proxy, which appends the
    real client address to X-Forwarded-For. Earlier entries in that header come from the
    client and can be faked, so we take the last one. Checked on the live app: a request
    sent with a fake 9.9.9.9 arrives as "9.9.9.9,<real IP>" and is counted against the real IP.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return strip_port(forwarded.split(",")[-1])
    return request.client.host if request.client else "unknown"


def strip_port(address: str) -> str:
    """Some proxies write "ip:port". The port changes on every connection, so keeping it
    would make every request look like a new visitor and the per-IP limit would never trigger.

    "1.2.3.4:5678" -> "1.2.3.4", "[2001:db8::1]:443" -> "2001:db8::1", a bare address is unchanged.
    """
    address = address.strip()
    if address.startswith("["):        # [IPv6]:port
        return address[1:address.find("]")]
    if address.count(":") == 1:        # IPv4:port (a bare IPv6 address has several colons)
        return address.split(":")[0]
    return address


STATIC_DIR = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
async def demo_page() -> FileResponse:
    """The demo page. It calls POST /tickets like any other client, so the guard applies to it too."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/tickets", response_model=TicketOut, responses={429: {"description": "Demo limit reached"}})
async def submit_ticket(ticket: TicketIn, request: Request) -> TicketOut:
    # Checked before any model call, so a rejected ticket costs nothing.
    ip = client_ip(request)
    allowed, reason = request.app.state.guard.check(ip, time.time())
    if not allowed:
        # Only rejections are logged with an IP: client IPs are personal data, and this is the useful signal.
        log.info("rejected ticket from %s: %s", ip, reason)
        raise HTTPException(status_code=429, detail=reason)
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
