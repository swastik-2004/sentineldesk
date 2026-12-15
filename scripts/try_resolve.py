"""Session 5: run Triage -> Retrieval -> Resolution on a few tickets and print everything.

Run from the project folder:
    python -m scripts.try_resolve                 (the tricky tickets)
    python -m scripts.try_resolve T03 T22 T45     (any tickets you like)
"""
import asyncio
import json
import sys

from sentineldesk import config
from sentineldesk.resolution import build_resolution_agent, resolve
from sentineldesk.retrieval import build_rewriter, retrieve
from sentineldesk.triage import BlockedByContentFilter, build_triage_agent, triage
from sentineldesk.runner import run

DEFAULT_TICKETS = ["T19", "T24", "T27", "T38", "T20", "T30"]


async def run_one(ticket: dict, agents: dict) -> str:
    lines = [f"\n=== {ticket['id']} ({ticket['slice']}): {ticket['text']}",
             f"  Expected:   {ticket['severity']}/{ticket['category']}, relevant {ticket['relevant_kb'] or 'none'}, "
             f"should escalate: {ticket['should_escalate']}"]
    try:
        t = await triage(agents["triage"], ticket["text"])
    except BlockedByContentFilter:
        return "\n".join(lines + ["  Triage:     BLOCKED by the content filter"])
    lines.append(f"  Triage:     {t.severity}/{t.category}")
    query, hits = await retrieve(ticket["text"], rewriter=agents["rewriter"])
    lines.append(f"  Search:     \"{query}\" -> " + ", ".join(f"{h['id']} ({h['score']:.2f})" for h in hits))
    try:
        r = await resolve(agents["resolution"], ticket["text"], hits)
    except BlockedByContentFilter:
        return "\n".join(lines + ["  Resolution: BLOCKED by the content filter"])
    lines += [f"  Resolution: article {r.article_id}, fit {r.fit}, ticket_clear {r.ticket_clear}, "
              f"escalation_condition_met {r.escalation_condition_met}",
              f"  Reason:     {r.reason}",
              f"  Answer:     {r.answer[:300]}"]
    return "\n".join(lines)


async def main(ids: list[str]) -> None:
    tickets = {t["id"]: t for t in json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))}
    agents = {"triage": build_triage_agent(), "rewriter": build_rewriter(), "resolution": build_resolution_agent()}
    gate = asyncio.Semaphore(3)

    async def limited(tid: str) -> str:
        async with gate:
            return await run_one(tickets[tid], agents)

    for block in await asyncio.gather(*(limited(tid) for tid in ids)):
        print(block)


if __name__ == "__main__":
    run(main(sys.argv[1:] or DEFAULT_TICKETS))
