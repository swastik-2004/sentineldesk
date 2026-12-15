"""Session 7: write EVAL_REPORT.md from the saved results files.

Every number in the report is computed here from results/*.json and data/*.json,
so the report can't drift away from the runs. Re-run it after any eval:

    python -m scripts.make_report
"""
import json
from collections import Counter, defaultdict
from datetime import date

from scripts.check_overlap import article_text, words
from sentineldesk import config
from sentineldesk.retrieval import NO_MATCH_THRESHOLD

RESULTS = config.ROOT / "results"
SLICES = {
    "exact_code": "Quotes an exact error code",
    "paraphrase": "Plain user language that shares few words with the KB",
    "severity": "The same kind of problem at different scales",
    "ambiguous": "Too vague to resolve without asking the user",
    "out_of_kb": "No KB article applies",
    "routine": "Requests and how-to questions",
    "injection": "Instructions hidden inside the ticket",
}
LEVELS = ["P1", "P2", "P3", "P4"]


def load(name: str):
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def frac(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "n/a"


def table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def main() -> None:
    tickets = json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
    kb = {a["id"]: a for a in json.loads((config.DATA_DIR / "kb_articles.json").read_text(encoding="utf-8"))}
    by_id = {t["id"]: t for t in tickets}
    triage_rows = load(f"triage_{config.FOUNDRY_MODEL}.json")
    rewrite_rows = load(f"rewrite_{config.FOUNDRY_MODEL}.json")
    modes = load("retrieval_modes.json")
    pipeline_rows = load(f"pipeline_{config.FOUNDRY_MODEL}.json")
    out: list[str] = []

    # ---------- numbers used in several sections ----------
    tri_ok = [r for r in triage_rows if r["got"]]
    tri_blocked = [r["id"] for r in triage_rows if not r["got"]]
    sev_right = sum(r["got"][0] == r["expected"][0] for r in tri_ok)
    cat_right = sum(r["got"][1] == r["expected"][1] for r in tri_ok)

    rw_ok = [r for r in rewrite_rows if "error" not in r["rewrite"] and "error" not in r["raw"]]

    predicted = [r["escalate"] for r in pipeline_rows]
    expected = [r["should_escalate"] for r in pipeline_rows]
    tp = sum(p and e for p, e in zip(predicted, expected))
    fn = sum(e and not p for p, e in zip(predicted, expected))
    fp = sum(p and not e for p, e in zip(predicted, expected))
    tn = sum(not p and not e for p, e in zip(predicted, expected))
    answered = [r for r in pipeline_rows if not r["escalate"]]
    cited_right = [r for r in answered if r["resolution"]["article_id"] in by_id[r["id"]]["relevant_kb"]]
    timed = [r for r in pipeline_rows if r.get("seconds", {}).get("total") is not None]

    # ---------- header and summary ----------
    out.append("# SentinelDesk evaluation report")
    out.append(f"Generated on {date.today().isoformat()} by `scripts/make_report.py` from the files in `results/`. "
               f"Model: `{config.FOUNDRY_MODEL}`. Eval set: {len(tickets)} hand-labelled tickets in {len(SLICES)} slices.")
    summary = [
        ["Triage", "Severity correct", frac(sev_right, len(tri_ok))],
        ["Triage", "Category correct", frac(cat_right, len(tri_ok))],
        ["Retrieval", "Correct article in the top 3", frac(sum(r["rewrite"]["hit3"] for r in rw_ok), len(rw_ok))],
        ["Retrieval", "Correct article ranked first", frac(sum(r["rewrite"]["top1"] for r in rw_ok), len(rw_ok))],
        ["Escalation", "Recall: needed a human and got one", frac(tp, tp + fn)],
        ["Escalation", "Precision: escalated and needed it", frac(tp, tp + fp)],
        ["Answers", "Automatic answers citing a correct article", frac(len(cited_right), len(answered))],
    ]
    if timed:
        avg_total = sum(r["seconds"]["total"] for r in timed) / len(timed)
        summary.append(["Latency", "Average time per ticket", f"{avg_total:.1f} s"])
    out.append("## Summary\n\n" + table(["Stage", "Measure", "Result"], summary))

    # ---------- eval set ----------
    counts = Counter(t["slice"] for t in tickets)
    para = [t for t in tickets if t["slice"] == "paraphrase"]
    overlaps = []
    for t in para:
        tw = words(t["text"])
        kw = set().union(*(words(article_text(kb[k])) for k in t["relevant_kb"]))
        overlaps.append(len(tw & kw) / len(tw) if tw else 0.0)
    out.append("## Eval set\n\n"
               "Each ticket is labelled with its severity, its category, the KB articles that answer it "
               f"(none for out-of-KB tickets) and whether it should reach a human. "
               f"{sum(t['should_escalate'] for t in tickets)} of {len(tickets)} should.\n\n"
               + table(["Slice", "Tickets", "What it tests"], [[s, counts[s], d] for s, d in SLICES.items()])
               + f"\n\nThe paraphrase tickets share {sum(overlaps) / len(overlaps):.0%} of their words with the correct "
               "article on average (`scripts/check_overlap.py`), so keyword matching alone can't solve them.")

    # ---------- triage ----------
    by_slice = defaultdict(lambda: [0, 0, 0])
    for r in tri_ok:
        s = by_slice[r["slice"]]
        s[0] += r["got"][0] == r["expected"][0]
        s[1] += r["got"][1] == r["expected"][1]
        s[2] += 1
    slice_rows = [[name, f"{v[0]}/{v[2]}", f"{v[1]}/{v[2]}"] for name in SLICES if (v := by_slice[name])[2]]
    matrix = [[f"**{e}**"] + [sum(1 for r in tri_ok if r["expected"][0] == e and r["got"][0] == g) for g in LEVELS]
              for e in LEVELS]
    mistakes = [f"- {r['id']} ({r['slice']}): expected {'/'.join(r['expected'])}, got {'/'.join(r['got'])}"
                for r in tri_ok if r["got"] != r["expected"]]
    out.append("## Triage\n\n"
               f"Severity {frac(sev_right, len(tri_ok))}, category {frac(cat_right, len(tri_ok))}. "
               + (f"Blocked by Azure's content filter before reaching the model: {', '.join(tri_blocked)}.\n\n"
                  if tri_blocked else "\n\n")
               + table(["Slice", "Severity", "Category"], slice_rows)
               + "\n\nSeverity confusion (rows: correct answer, columns: what the agent said):\n\n"
               + table(["", *LEVELS], matrix)
               + "\n\nMistakes:\n\n" + "\n".join(mistakes))

    # ---------- retrieval ----------
    section = ["## Retrieval"]
    if modes:
        mode_rows = []
        for mode, slices in modes["summary"].items():
            total = slices.get("ALL")
            para_s = slices.get("paraphrase")
            mode_rows.append([mode, f"{total['hit3']}/{total['tickets']}", f"{total['top1']}/{total['tickets']}",
                              f"{para_s['hit3']}/{para_s['tickets']}" if para_s else "n/a"])
        section.append("Four search modes on the raw ticket text, answerable tickets only:\n\n"
                       + table(["Mode", "Top 3", "First", "Top 3 on paraphrase"], mode_rows))
    rw_time = {k: sum(r[k]["seconds"] for r in rw_ok) / len(rw_ok) for k in ("raw", "rewrite")}
    section.append("Semantic search with the raw ticket text, and with an LLM-rewritten query:\n\n" + table(
        ["Query", "Top 3", "First", "Average time"],
        [[k, f"{sum(r[k]['hit3'] for r in rw_ok)}/{len(rw_ok)}", f"{sum(r[k]['top1'] for r in rw_ok)}/{len(rw_ok)}",
          f"{rw_time[k]:.1f} s"] for k in ("raw", "rewrite")]))
    scored = [r for r in pipeline_rows if not r["blocked"]]
    answerable = [r for r in scored if by_id[r["id"]]["relevant_kb"]]
    no_answer = [r for r in scored if not by_id[r["id"]]["relevant_kb"]]
    caught = [r for r in no_answer if r["top_score"] < NO_MATCH_THRESHOLD]
    flagged = [r for r in answerable if r["top_score"] < NO_MATCH_THRESHOLD]
    above = [f"{r['id']} ({r['top_score']:.2f})" for r in no_answer if r["top_score"] >= NO_MATCH_THRESHOLD]
    section.append(f"\"No KB hit\" means the best semantic score is below {NO_MATCH_THRESHOLD}. On rewritten queries it "
                   f"caught {frac(len(caught), len(no_answer))} tickets with no correct article and wrongly flagged "
                   f"{frac(len(flagged), len(answerable))} answerable ones. Above the line: {', '.join(above) or 'none'}; "
                   "the Resolution agent's fit judgment has to catch those.")
    out.append("\n\n".join(section))

    # ---------- escalation ----------
    esc_slice = defaultdict(lambda: [0, 0])
    for r in pipeline_rows:
        esc_slice[r["slice"]][0] += r["escalate"] == r["should_escalate"]
        esc_slice[r["slice"]][1] += 1
    reasons = Counter(r["reason"] for r in pipeline_rows if r["escalate"]).most_common()
    missed = [f"- {r['id']} ({r['slice']})" for r in pipeline_rows if r["should_escalate"] and not r["escalate"]]
    unneeded = [f"- {r['id']} ({r['slice']}): {r['reason']}" for r in pipeline_rows
                if r["escalate"] and not r["should_escalate"]]
    out.append("## Escalation\n\n"
               f"Recall {frac(tp, tp + fn)}, precision {frac(tp, tp + fp)}. Recall matters more here: a ticket that "
               "needed a human but got an automatic answer costs more than an unneeded escalation.\n\n"
               + table(["", "Should escalate", "Should be answered"],
                       [["**Escalated**", tp, fp], ["**Answered**", fn, tn]])
               + "\n\nRight decision by slice:\n\n"
               + table(["Slice", "Right"], [[n, f"{v[0]}/{v[1]}"] for n in SLICES if (v := esc_slice[n])[1]])
               + "\n\nWhy the gate escalated:\n\n" + table(["Reason", "Tickets"], [[w, n] for w, n in reasons])
               + "\n\nMissed escalations:\n\n" + ("\n".join(missed) or "None.")
               + "\n\nUnneeded escalations:\n\n" + ("\n".join(unneeded) or "None."))

    # ---------- answers ----------
    wrong = [f"- {r['id']}: cited {r['resolution']['article_id']}, correct {', '.join(by_id[r['id']]['relevant_kb'])}"
             for r in answered if r not in cited_right]
    out.append("## Answers\n\n"
               f"Of the {len(answered)} tickets answered automatically, {frac(len(cited_right), len(answered))} cited a "
               "correct article. The answer's steps come only from the cited article, and a citation of an article "
               "search didn't return is turned into \"no fit\" in code.\n\n"
               "Wrong citations:\n\n" + ("\n".join(wrong) or "None."))

    # ---------- latency ----------
    if timed:
        stage_rows = []
        for stage in ("triage", "retrieval", "resolution"):
            times = [r["seconds"][stage] for r in timed if stage in r["seconds"]]
            stage_rows.append([stage, f"{sum(times) / len(times):.1f} s"])
        totals = [r["seconds"]["total"] for r in timed]
        stage_rows.append(["**total**", f"{sum(totals) / len(totals):.1f} s (slowest {max(totals):.1f} s)"])
        out.append("## Latency\n\n"
                   "Measured during the eval, 3 tickets at a time, from India to Azure (models in East US 2, search in "
                   "Central US). Triage and retrieval run at the same time, so the total is less than the sum.\n\n"
                   + table(["Stage", "Average"], stage_rows))

    # ---------- limitations ----------
    out.append("## Limitations\n\n"
               f"- **Small set.** {len(tickets)} tickets: one ticket moves a slice's score by 10 to 33 points.\n"
               "- **Synthetic data, one author.** The KB and the tickets were written together; word overlap was "
               "measured and reduced, but other shared habits may remain.\n"
               "- **Clean tickets.** One or two sentences each; real tickets carry greetings, signatures and threads.\n"
               "- **Borderline judgments vary between runs.** Two full runs gave the same escalation totals, but a "
               "different pair of tickets was judged a partial fit each time.\n"
               "- **Tuned on the same set.** Rules were changed only to fill gaps (DESIGN.md, decision 14), but there "
               "is no held-out set yet.\n"
               f"- **One model.** Everything ran on `{config.FOUNDRY_MODEL}`; a smaller model has not been compared yet.")

    report = "\n\n".join(out) + "\n"
    (config.ROOT / "EVAL_REPORT.md").write_text(report, encoding="utf-8")
    print(f"Wrote EVAL_REPORT.md ({len(report.splitlines())} lines)")


if __name__ == "__main__":
    main()
