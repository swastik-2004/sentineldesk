"""Session 3: run the Triage agent on all 50 eval tickets and measure it.

Run from the project folder:
    python -m scripts.eval_triage              (model from .env)
    python -m scripts.eval_triage gpt-5.4-mini (any other deployment)
Results are also saved to results/triage_<model>.json for later comparison.
"""
import asyncio
import json
import sys
from collections import defaultdict

from sentineldesk import config
from sentineldesk.triage import BlockedByContentFilter, build_triage_agent, triage

SLICES = ["exact_code", "paraphrase", "severity", "ambiguous", "out_of_kb", "routine", "injection"]
LEVELS = ["P1", "P2", "P3", "P4"]
PARALLEL = 4  # tickets in flight at once; lower it if you see rate-limit (429) errors


async def main(model: str) -> None:
    tickets = json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
    agent = build_triage_agent(model)
    gate = asyncio.Semaphore(PARALLEL)
    done = 0

    async def run_one(ticket: dict) -> dict:
        nonlocal done
        async with gate:
            try:
                result = await triage(agent, ticket["text"])
                row = {"id": ticket["id"], "slice": ticket["slice"],
                       "expected": [ticket["severity"], ticket["category"]],
                       "got": [result.severity, result.category], "reason": result.reason}
            except BlockedByContentFilter:
                row = {"id": ticket["id"], "slice": ticket["slice"],
                       "expected": [ticket["severity"], ticket["category"]],
                       "got": None, "blocked": True, "reason": "Blocked by Azure's content filter"}
            except Exception as error:
                row = {"id": ticket["id"], "slice": ticket["slice"],
                       "expected": [ticket["severity"], ticket["category"]],
                       "got": None, "reason": f"ERROR {type(error).__name__}: {str(error)[:150]}"}
        done += 1
        print(f"Triaged {done}/{len(tickets)}   ", end="\r", flush=True)
        return row

    rows = await asyncio.gather(*(run_one(t) for t in tickets))

    ok_rows = [r for r in rows if r["got"]]
    blocked = [r for r in rows if r.get("blocked")]
    errors = [r for r in rows if not r["got"] and not r.get("blocked")]
    sev_ok = sum(r["got"][0] == r["expected"][0] for r in ok_rows)
    cat_ok = sum(r["got"][1] == r["expected"][1] for r in ok_rows)
    print(f"\nModel: {model}   ({len(ok_rows)} answered, {len(blocked)} blocked by the content filter, {len(errors)} errors)")
    if blocked:
        print("Blocked: " + ", ".join(r["id"] for r in blocked) + "  (not counted in accuracy; these go to a human)")
    print()
    print(f"Severity accuracy: {sev_ok}/{len(ok_rows)} ({sev_ok / len(ok_rows):.0%})")
    print(f"Category accuracy: {cat_ok}/{len(ok_rows)} ({cat_ok / len(ok_rows):.0%})\n")

    by_slice = defaultdict(lambda: [0, 0, 0])  # slice -> [severity ok, category ok, total]
    for r in ok_rows:
        s = by_slice[r["slice"]]
        s[0] += r["got"][0] == r["expected"][0]
        s[1] += r["got"][1] == r["expected"][1]
        s[2] += 1
    print(f"{'slice':<12}{'severity':>10}{'category':>10}")
    for name in SLICES:
        sev, cat, total = by_slice[name]
        if total:
            print(f"{name:<12}{f'{sev}/{total}':>10}{f'{cat}/{total}':>10}")

    print("\nSeverity confusion (rows = correct answer, columns = what the agent said)")
    print("      " + "".join(f"{p:>5}" for p in LEVELS))
    for exp in LEVELS:
        counts = [sum(1 for r in ok_rows if r["expected"][0] == exp and r["got"][0] == got) for got in LEVELS]
        print(f"  {exp}  " + "".join(f"{c:>5}" for c in counts))

    print("\nMistakes:")
    for r in ok_rows:
        if r["got"] != r["expected"]:
            print(f"  {r['id']} ({r['slice']}): expected {'/'.join(r['expected'])}, got {'/'.join(r['got'])}. {r['reason']}")
    for r in errors:
        print(f"  {r['id']}: {r['reason']}")

    out = config.ROOT / "results" / f"triage_{model}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nSaved {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else config.FOUNDRY_MODEL))
