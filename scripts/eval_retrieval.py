"""Session 2: measure retrieval on the eval set, for every search mode.

Run from the project folder:  python -m scripts.eval_retrieval
"""
import asyncio
import json
from collections import defaultdict

from sentineldesk import config
from sentineldesk.embeddings import embed
from sentineldesk.kb_index import search_kb
from sentineldesk.metrics import hit_at_k
from sentineldesk.runner import run

MODES = ["keyword", "vector", "hybrid", "semantic"]
SLICES = ["exact_code", "paraphrase", "severity", "ambiguous", "routine", "injection", "ALL"]


async def main() -> None:
    tickets = json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
    # Tickets with no correct article (out_of_kb) are measured later, when we decide what "no match" means.
    tickets = [t for t in tickets if t["relevant_kb"]]
    print(f"Embedding {len(tickets)} tickets...", flush=True)
    vectors = await embed([t["text"] for t in tickets])  # one embedding call for all tickets

    scores = defaultdict(lambda: defaultdict(list))  # mode -> slice -> [(top1, hit3), ...]
    misses = defaultdict(list)
    failed_modes = {}
    for i, (ticket, vector) in enumerate(zip(tickets, vectors), start=1):
        print(f"Searching ticket {i}/{len(tickets)} ({ticket['id']})   ", end="\r", flush=True)
        active = [m for m in MODES if m not in failed_modes]
        # the four modes for one ticket run at the same time
        results = await asyncio.gather(
            *(search_kb(ticket["text"], mode=m, top=3, vector=vector) for m in active),
            return_exceptions=True,
        )
        for mode, hits in zip(active, results):
            if isinstance(hits, Exception):  # e.g. semantic ranker quota
                failed_modes[mode] = f"{type(hits).__name__}: {str(hits)[:120]}"
                continue
            ids = [h["id"] for h in hits]
            top1 = hit_at_k(ids, ticket["relevant_kb"], 1)
            hit3 = hit_at_k(ids, ticket["relevant_kb"], 3)
            for slice_name in (ticket["slice"], "ALL"):
                scores[mode][slice_name].append((top1, hit3))
            if not hit3:
                misses[mode].append(f"{ticket['id']} got {ids}")

    print(f"\nhit@3, with top-1 in brackets. {len(tickets)} tickets that have a correct article.\n")
    print(f"{'mode':<10}" + "".join(f"{s:>16}" for s in SLICES))
    for mode in MODES:
        if mode in failed_modes:
            print(f"{mode:<10}failed: {failed_modes[mode]}")
            continue
        cells = []
        for slice_name in SLICES:
            results = scores[mode][slice_name]
            hit3 = sum(r[1] for r in results) / len(results)
            top1 = sum(r[0] for r in results) / len(results)
            cells.append(f"{hit3:.0%} ({top1:.0%})")
        print(f"{mode:<10}" + "".join(f"{c:>16}" for c in cells))

    summary = {mode: {name: {"tickets": len(scores[mode][name]),
                             "hit3": sum(r[1] for r in scores[mode][name]),
                             "top1": sum(r[0] for r in scores[mode][name])}
                      for name in SLICES if scores[mode][name]}
               for mode in MODES if mode not in failed_modes}
    out = config.ROOT / "results" / "retrieval_modes.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "misses": misses}, indent=2), encoding="utf-8")

    print("\nMisses (correct article not in the top 3):")
    for mode in MODES:
        if mode not in failed_modes:
            print(f"  {mode:<9}{'; '.join(misses[mode]) or 'none'}")


if __name__ == "__main__":
    run(main())
