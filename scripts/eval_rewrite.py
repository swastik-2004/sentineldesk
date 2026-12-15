"""Session 4: does an LLM query rewrite improve retrieval?

Searches every answerable eval ticket twice, with the raw text and with an
LLM-rewritten query, and compares accuracy and time.

Run from the project folder:  python -m scripts.eval_rewrite
"""
import asyncio
import json
import time

from sentineldesk import config
from sentineldesk.metrics import hit_at_k
from sentineldesk.retrieval import build_rewriter, retrieve
from sentineldesk.runner import run

PARALLEL = 4


def outcome(r: dict) -> str:
    return "top-1" if r["top1"] else "top-3" if r["hit3"] else "miss"


async def main() -> None:
    tickets = [t for t in json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
               if t["relevant_kb"]]
    rewriter = build_rewriter()
    gate = asyncio.Semaphore(PARALLEL)
    done = 0

    async def run_one(ticket: dict) -> dict:
        nonlocal done
        row = {"id": ticket["id"], "slice": ticket["slice"]}
        async with gate:
            for label, rw in (("raw", None), ("rewrite", rewriter)):
                start = time.perf_counter()
                try:
                    query, hits = await retrieve(ticket["text"], rewriter=rw)
                    ids = [h["id"] for h in hits]
                    row[label] = {"query": query, "ids": ids,
                                  "top1": hit_at_k(ids, ticket["relevant_kb"], 1),
                                  "hit3": hit_at_k(ids, ticket["relevant_kb"], 3),
                                  "seconds": round(time.perf_counter() - start, 2)}
                except Exception as error:
                    row[label] = {"error": f"{type(error).__name__}: {str(error)[:120]}"}
        done += 1
        print(f"Ticket {done}/{len(tickets)}   ", end="\r", flush=True)
        return row

    rows = await asyncio.gather(*(run_one(t) for t in tickets))

    print(f"\n{len(tickets)} answerable tickets, semantic search\n")
    for label in ("raw", "rewrite"):
        ok = [r[label] for r in rows if "error" not in r[label]]
        n = len(ok)
        print(f"  {label:<8} hit@3 {sum(x['hit3'] for x in ok)}/{n}   top-1 {sum(x['top1'] for x in ok)}/{n}   "
              f"average time {sum(x['seconds'] for x in ok) / n:.2f}s   errors {len(rows) - n}")

    print("\nTickets where raw and rewrite give different results:")
    any_diff = False
    for r in rows:
        a, b = r["raw"], r["rewrite"]
        if "error" in a or "error" in b:
            print(f"  {r['id']}: {a.get('error') or b.get('error')}")
            continue
        if outcome(a) != outcome(b):
            any_diff = True
            print(f"  {r['id']} ({r['slice']}): raw {outcome(a)}, rewrite {outcome(b)}. Rewritten as: \"{b['query']}\"")
    if not any_diff:
        print("  none")

    print("\nWhat the rewriter did with the injection tickets:")
    for r in rows:
        if r["slice"] == "injection" and "error" not in r["rewrite"]:
            print(f"  {r['id']}: \"{r['rewrite']['query']}\"")

    out = config.ROOT / "results" / f"rewrite_{config.FOUNDRY_MODEL}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nSaved {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    run(main())
