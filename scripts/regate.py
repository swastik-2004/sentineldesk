"""Replay saved pipeline results through the CURRENT gate, without calling any model.

The gate is plain code and every signal it reads is saved, so a policy change
(for example "medium confidence escalates") can be measured in a second.

Run from the project folder:  python -m scripts.regate
"""
import json

from sentineldesk import config
from sentineldesk.gate import should_escalate
from sentineldesk.metrics import precision_recall
from sentineldesk.schemas import ResolutionResult, TriageResult


def main() -> None:
    path = config.ROOT / "results" / f"pipeline_{config.FOUNDRY_MODEL}.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    predicted, expected, changed, missed, unneeded = [], [], [], [], []
    for r in rows:
        triage = TriageResult(**r["triage"]) if r["triage"] else None
        resolution = ResolutionResult(**r["resolution"]) if r["resolution"] else None
        escalate, why = should_escalate(triage, r["blocked"], r["top_score"], resolution)
        predicted.append(escalate)
        expected.append(r["should_escalate"])
        if escalate != r["escalate"]:
            changed.append(f"  {r['id']}: {'escalate' if r['escalate'] else 'answer'} -> "
                           f"{'escalate' if escalate else 'answer'} ({why})")
        if r["should_escalate"] and not escalate:
            missed.append(f"  {r['id']} ({r['slice']})")
        if escalate and not r["should_escalate"]:
            unneeded.append(f"  {r['id']} ({r['slice']}): {why}")

    precision, recall = precision_recall(predicted, expected)
    print(f"Replayed {len(rows)} saved tickets through the current gate (no model calls)\n")
    print(f"Escalation precision {precision:.0%}   recall {recall:.0%}")
    print("\nDecisions that changed compared with the saved run:")
    print("\n".join(changed) or "  none")
    print("\nMissed escalations:")
    print("\n".join(missed) or "  none")
    print("\nUnneeded escalations:")
    print("\n".join(unneeded) or "  none")


if __name__ == "__main__":
    main()
