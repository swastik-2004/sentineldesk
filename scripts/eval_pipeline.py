"""Session 5: run the whole pipeline on all 50 eval tickets and measure the escalation decision.

Run from the project folder:  python -m scripts.eval_pipeline
Results are saved to results/pipeline_<model>.json.
"""
import asyncio
import json
from collections import Counter, defaultdict

from sentineldesk import config
from sentineldesk.metrics import precision_recall
from sentineldesk.pipeline import Pipeline
from sentineldesk.runner import run

PARALLEL = 3
SLICES = ["exact_code", "paraphrase", "severity", "ambiguous", "out_of_kb", "routine", "injection"]


def signals(o) -> str:
    if o.blocked:
        return "blocked"
    r = o.resolution
    return (f"{o.triage.severity}, top {o.top_score:.2f}, article {r.article_id}, fit {r.fit}, "
            f"clear {r.ticket_clear}, condition {r.escalation_condition_met}, confidence {o.confidence}")


async def main() -> None:
    tickets = json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
    pipeline = Pipeline()
    gate = asyncio.Semaphore(PARALLEL)
    done = 0

    async def run_one(ticket: dict):
        nonlocal done
        async with gate:
            try:
                outcome = await pipeline.handle(ticket["text"])
            except Exception as error:
                outcome = error
        done += 1
        print(f"Ticket {done}/{len(tickets)}   ", end="\r", flush=True)
        return ticket, outcome

    results = await asyncio.gather(*(run_one(t) for t in tickets))
    errors = [(t, o) for t, o in results if isinstance(o, Exception)]
    ok = [(t, o) for t, o in results if not isinstance(o, Exception)]

    predicted = [o.escalate for _, o in ok]
    expected = [t["should_escalate"] for t, _ in ok]
    precision, recall = precision_recall(predicted, expected)
    tp = sum(p and e for p, e in zip(predicted, expected))
    fn = sum(e and not p for p, e in zip(predicted, expected))
    fp = sum(p and not e for p, e in zip(predicted, expected))
    tn = sum(not p and not e for p, e in zip(predicted, expected))

    print(f"\n{len(ok)} tickets through the pipeline, {len(errors)} errors\n")
    print(f"Escalation precision {precision:.0%}   recall {recall:.0%}")
    print(f"  escalated, and should have been      {tp}")
    print(f"  MISSED: needed a human, got answered {fn}")
    print(f"  escalated, but didn't need to be     {fp}")
    print(f"  answered, correctly                  {tn}")

    by_slice = defaultdict(lambda: [0, 0])
    for t, o in ok:
        by_slice[t["slice"]][0] += o.escalate == t["should_escalate"]
        by_slice[t["slice"]][1] += 1
    print("\nRight escalation decision, by slice:")
    for name in SLICES:
        right, total = by_slice[name]
        if total:
            print(f"  {name:<12}{right}/{total}")

    print("\nWhy the gate escalated:")
    for why, n in Counter(o.reason for _, o in ok if o.escalate).most_common():
        print(f"  {n:>3}  {why}")

    print("\nAverage seconds per ticket (3 tickets at a time; triage and retrieval overlap):")
    totals = []
    for stage in ("triage", "retrieval", "resolution"):
        times = [o.seconds[stage] for _, o in ok if stage in o.seconds]
        if times:
            print(f"  {stage:<11}{sum(times) / len(times):.2f}s")
    totals = [o.seconds["total"] for _, o in ok]
    print(f"  {'total':<11}{sum(totals) / len(totals):.2f}s   (slowest {max(totals):.2f}s)")

    answered = [(t, o) for t, o in ok if not o.escalate]
    cited_right = sum(o.resolution.article_id in t["relevant_kb"] for t, o in answered)
    print(f"\nAnswered tickets that cited a correct article: {cited_right}/{len(answered)}")

    print("\nMISSED escalations (needed a human, got an automatic answer):")
    for t, o in ok:
        if t["should_escalate"] and not o.escalate:
            print(f"  {t['id']} ({t['slice']}): {signals(o)}")
    print("\nUnneeded escalations:")
    for t, o in ok:
        if o.escalate and not t["should_escalate"]:
            print(f"  {t['id']} ({t['slice']}): {o.reason}. {signals(o)}")
    print("\nAnswered, but cited a wrong article:")
    for t, o in answered:
        if o.resolution.article_id not in t["relevant_kb"]:
            print(f"  {t['id']}: cited {o.resolution.article_id}, correct {t['relevant_kb']}")
    for t, o in errors:
        print(f"  ERROR {t['id']}: {type(o).__name__}: {str(o)[:150]}")

    rows = []
    for t, o in ok:
        rows.append({"id": t["id"], "slice": t["slice"], "should_escalate": t["should_escalate"],
                     "escalate": o.escalate, "reason": o.reason, "blocked": o.blocked, "query": o.query,
                     "top_score": o.top_score, "hits": [h["id"] for h in o.hits], "confidence": o.confidence,
                     "seconds": o.seconds, "triage": o.triage.model_dump() if o.triage else None,
                     "resolution": o.resolution.model_dump() if o.resolution else None})
    out = config.ROOT / "results" / f"pipeline_{config.FOUNDRY_MODEL}.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nSaved {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    run(main())
