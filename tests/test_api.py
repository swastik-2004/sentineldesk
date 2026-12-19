"""The web service (sentineldesk/api.py), with a fake pipeline: no Azure calls, no cost."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from sentineldesk import api
from sentineldesk.guard import Guard

TICKET = {"text": "Outlook shows error 0x800CCC0E and my emails are stuck in the Outbox"}


class FakePipeline:
    """Stands in for the real pipeline and counts how often it was called."""

    def __init__(self):
        self.calls = 0

    async def handle(self, text):
        self.calls += 1
        return SimpleNamespace(
            escalate=False, reason="answered automatically", reply="Turn off Work Offline.",
            triage=SimpleNamespace(severity="P3", category="email"),
            resolution=SimpleNamespace(article_id="KB-EML-001"),
            confidence="high", query="Outlook error 0x800CCC0E", seconds={"total": 0.1},
        )


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "Pipeline", FakePipeline)
    with TestClient(api.app) as c:
        c.app.state.guard = Guard(per_ip_limit=1, window_seconds=60, daily_cap=10)
        yield c


def calls(client):
    return client.app.state.pipeline.calls


def test_health_needs_no_azure(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert calls(client) == 0


def test_demo_page_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "SentinelDesk" in r.text


def test_ticket_returns_the_pipeline_result(client):
    r = client.post("/tickets", json=TICKET)
    assert r.status_code == 200
    body = r.json()
    assert body["escalate"] is False and body["article_id"] == "KB-EML-001" and body["severity"] == "P3"


def test_too_short_ticket_is_rejected_and_uses_no_quota(client):
    assert client.post("/tickets", json={"text": "x"}).status_code == 422
    assert calls(client) == 0
    assert client.post("/tickets", json=TICKET).status_code == 200  # the 422 didn't use the one allowed ticket


def test_over_the_limit_gets_429_before_any_model_call(client):
    assert client.post("/tickets", json=TICKET).status_code == 200
    r = client.post("/tickets", json=TICKET)
    assert r.status_code == 429 and "your IP" in r.json()["detail"]
    assert calls(client) == 1


def test_faked_forwarded_for_counts_against_the_real_ip(client):
    """Azure's ingress appends the real address, so the last entry is the one to trust."""
    assert client.post("/tickets", json=TICKET, headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 200
    faked = client.post("/tickets", json=TICKET, headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.7"})
    assert faked.status_code == 429


@pytest.mark.parametrize("address, expected", [
    ("1.2.3.4", "1.2.3.4"),
    (" 1.2.3.4 ", "1.2.3.4"),
    ("1.2.3.4:5678", "1.2.3.4"),
    ("[2001:db8::1]:443", "2001:db8::1"),
    ("2001:db8::1", "2001:db8::1"),
])
def test_strip_port(address, expected):
    assert api.strip_port(address) == expected
