"""Check how many of a ticket's words also appear in its correct KB article.

High overlap means keyword search can find the article by matching words, so the
ticket isn't really testing paraphrase. Run from the project folder:
    python -m scripts.check_overlap              (paraphrase slice)
    python -m scripts.check_overlap exact_code   (any other slice)
"""
import json
import re
import sys

from sentineldesk import config

STOPWORDS = set("""
a an the and or but if so to of in on at for from with by as is are was were be been am it its it's
i i'm i've me my we our you your he she they them this that these those there here not no can can't
cant don't dont do does did have has had just like some any all every when then than into out up down
over again still also very really now since about after before while what which who how why get got
will would should could it'll won't isn't doesn't didn't
""".split())


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 1}


def article_text(article: dict) -> str:
    return " ".join([article["title"], article["symptoms"], " ".join(article["steps"]), " ".join(article["error_codes"])])


def main(slice_name: str) -> None:
    kb = {a["id"]: a for a in json.loads((config.DATA_DIR / "kb_articles.json").read_text(encoding="utf-8"))}
    tickets = json.loads((config.DATA_DIR / "eval_tickets.json").read_text(encoding="utf-8"))
    rows = []
    for t in tickets:
        if t["slice"] != slice_name or not t["relevant_kb"]:
            continue
        ticket_words = words(t["text"])
        kb_words = set().union(*(words(article_text(kb[k])) for k in t["relevant_kb"]))
        shared = sorted(ticket_words & kb_words)
        share = len(shared) / len(ticket_words) if ticket_words else 0.0
        rows.append(share)
        print(f"{t['id']}  {share:4.0%}  shared: {', '.join(shared) or '-'}")
    if rows:
        print(f"\nAverage overlap for '{slice_name}': {sum(rows) / len(rows):.0%} of each ticket's words")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "paraphrase")
