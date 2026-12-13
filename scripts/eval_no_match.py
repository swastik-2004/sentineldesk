"""Session 2: can a search score tell "the KB has an answer" apart from "it doesn't"?

For every eval ticket, take the score of the top search result. If out-of-KB tickets
score clearly lower than answerable ones, a threshold on that score can power the
escalation gate's "no KB hit" check.

Run from the project folder:  python -m scripts.eval_no_match
"""
import asyncio
import json
import statistics

from sentineldesk import config
from sentineldesk.embeddings import embed
from sentineldesk.kb_index import search_kb

MODES = ["vector", "semantic"]


def best_threshold(answerable: list[float], out_of_kb: list[float]) -> tuple[float, int, int]:
    """Try every observed score as a cut-off: below it means "no match".

    Returns (threshold, out-of-KB tickets caught, answerable tickets wrongly flagged),
    choosing the threshold with the most correct decisions overall. Ties go to the higher
    cut-off: escalating a ticket the KB could answer is safer than answering one it can't.
    """
    best = (0.0, 0, 0, -1)
    for t in sorted(set(answerable + out_of_kb)):
        caught = sum(s < t for s in out_of_kb)
        wrongly_flagged = sum(s < t for s in answerable)
        correct = caught + (len(answerable) - wrongly_flagged)
        if correct >= best[3]:
            best = (t, caught, wrongly_flagged, correct)
    return best[0], best[1], best[2]


async def main() -> None:
    tickets = json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
    print(f"Embedding {len(tickets)} tickets...", flush=True)
    vectors = await embed([t["text"] for t in tickets])

    for mode in MODES:
        answerable, out_of_kb, rows = [], [], []
        for i, (ticket, vector) in enumerate(zip(tickets, vectors), start=1):
            print(f"{mode}: ticket {i}/{len(tickets)}   ", end="\r", flush=True)
            hits = await search_kb(ticket["text"], mode=mode, top=1, vector=vector)
            score = hits[0]["score"] if hits else 0.0
            (answerable if ticket["relevant_kb"] else out_of_kb).append(score)
            rows.append((score, ticket["id"], bool(ticket["relevant_kb"])))

        threshold, caught, wrong = best_threshold(answerable, out_of_kb)
        print(f"\n=== {mode}  (top-result score)")
        print(f"  answerable ({len(answerable)}): lowest {min(answerable):.3f}, median {statistics.median(answerable):.3f}")
        print(f"  out of KB  ({len(out_of_kb)}):  highest {max(out_of_kb):.3f}, median {statistics.median(out_of_kb):.3f}")
        print(f"  best cut-off {threshold:.3f}: catches {caught}/{len(out_of_kb)} out-of-KB tickets, "
              f"wrongly flags {wrong}/{len(answerable)} answerable ones")
        lowest = sorted(rows)[:12]
        print("  12 lowest scores (x = out of KB): " + ", ".join(f"{tid}{'' if ok else ' x'} {s:.2f}" for s, tid, ok in lowest))


if __name__ == "__main__":
    asyncio.run(main())
