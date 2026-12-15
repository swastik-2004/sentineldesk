# SentinelDesk

Multi-agent IT helpdesk triage on Azure AI Foundry. A ticket comes in; SentinelDesk classifies it, finds the right knowledge-base article, drafts an answer from that article only, and decides **in plain code** whether to answer automatically or hand the ticket to a human.

It was built eval-first: a 50-ticket, hand-labelled test set came before the agents, and every design choice below was measured on it.

## Results

| Stage | Measure | Result |
| --- | --- | --- |
| Triage | Severity / category correct | 46/49 · 48/49 |
| Retrieval | Correct article in the top 3 / ranked first | 42/42 · 40/42 |
| Escalation | Recall (needed a human, got one) · precision | 19/19 · 19/21 |
| Answers | Automatic answers citing a correct article | 29/29 |
| Latency | Average time per ticket | 6.2 s |

The full breakdown by slice, with every mistake listed, is in **[EVAL_REPORT.md](EVAL_REPORT.md)**. It's generated from the saved runs in `results/` by `scripts/make_report.py`, so no number in it is typed by hand.

## How it works

```mermaid
flowchart LR
    T[Ticket] --> TR["Triage agent<br/>severity, category"]
    T --> RW["Query rewrite<br/>(LLM)"]
    RW --> S["Azure AI Search<br/>semantic ranking"]
    TR --> R["Resolution agent<br/>answer, citation, fit"]
    S --> R
    R --> G{"Escalation gate<br/>(plain code)"}
    G -->|answer| U[Reply to the user]
    G -->|escalate| H[Human, with a draft]
```

1. **Triage agent.** Returns severity (P1 to P4), category and a reason as structured output. Its rules file is also the eval's answer key, so the prompt and the test can't drift apart. The ticket is wrapped in tags and treated as data, never as instructions.
2. **Retrieval.** An LLM rewrites the ticket into knowledge-base language, keeping error codes intact, then Azure AI Search runs semantic ranking. It runs at the same time as Triage, since neither needs the other.
3. **Resolution agent.** Reads the top three articles and reports which article it used, whether it really fits (full, partial or none), whether the ticket is clear, and whether the article's own escalation condition is met. The answer is built only from that article; a citation of an article search didn't return is turned into "no fit".
4. **Escalation gate.** Plain Python, checked in this order: blocked by Azure's content filter, P1, no KB match (best score below 2.0), the article's escalation condition is met, the article doesn't fit or only partly fits, or the ticket is too vague.

## Decisions, and the numbers behind them

The full log of 20 decisions is in [DESIGN.md](DESIGN.md). The ones that mattered most:

- **Semantic ranking, not hybrid.** On plain-language tickets, hybrid search found the right article for 5 of 10 and semantic for 9 of 10. Keyword matches on filler words dragged hybrid down.
- **An LLM query rewrite.** Raised the first-ranked article from 37 to 40 of 42 for about one second per ticket.
- **Confidence from checkable signals, not a self-reported number.** The Resolution agent reports judgments that can be checked against the eval set; the confidence level is computed from them in code.
- **Escalation in code, not in an LLM.** It's auditable and replayable: `scripts/regate.py` re-scores a policy change against saved results with no model calls. Escalating medium-confidence tickets raised recall from 17/19 to 19/19, at the cost of two unneeded escalations.
- **The eval was checked for leaks.** The first paraphrase tickets shared 60% of their words with the correct article, so keyword search scored a meaningless 100% on them. They were rewritten in plain user language (now 7% overlap).
- **Prompt changes fix gaps in the rules, never individual answers.** For example, the category definitions took category accuracy from 86% to 98%; known misses like T07 are deliberately left unpatched.

## Stack

Microsoft Agent Framework (Python) · Azure AI Foundry (`gpt-4o`, `text-embedding-3-small`) · Azure AI Search (semantic ranker) · FastAPI · Pydantic. Authentication is keyless throughout: Entra ID and role assignments, no API keys.

## Run it

You need Python 3.10+, the Azure CLI, a Foundry project with `gpt-4o` and `text-embedding-3-small` deployed, and an Azure AI Search service. Your identity needs **Azure AI User** on the Foundry resource, plus **Search Service Contributor** and **Search Index Data Contributor** on the search service.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                # then fill in your endpoints
az login
python -m scripts.build_index       # embeds and indexes the 40 KB articles
uvicorn sentineldesk.api:app        # then open http://127.0.0.1:8000/docs
```

Send a ticket:

```bash
curl -X POST http://127.0.0.1:8000/tickets \
  -H "Content-Type: application/json" \
  -d '{"text": "Outlook error 0x800CCC0E, my emails are stuck in the outbox"}'
```

The response says what happened and why (reply shortened here; the real response also includes the seconds spent in each stage):

```json
{
  "escalate": false,
  "reason": "answered automatically",
  "reply": "To resolve the issue, please follow these steps: 1. Ensure Outlook is not in offline mode...",
  "severity": "P3",
  "category": "email",
  "article_id": "KB-EML-001",
  "confidence": "high",
  "search_query": "Outlook error 0x800CCC0E emails stuck in Outbox"
}
```

### Evals

| Command | What it measures |
| --- | --- |
| `python -m scripts.eval_triage` | Severity and category on all 50 tickets |
| `python -m scripts.eval_retrieval` | Keyword, vector, hybrid and semantic search: top 3 and first |
| `python -m scripts.eval_rewrite` | Raw ticket text against LLM-rewritten queries |
| `python -m scripts.eval_no_match rewrite` | The "no KB hit" cut-off |
| `python -m scripts.eval_pipeline` | The full pipeline: escalation precision and recall, citations, latency |
| `python -m scripts.regate` | Replays saved results through the current gate, with no model calls |
| `python -m scripts.make_report` | Writes EVAL_REPORT.md from the results files |

## Project layout

| Folder | What's in it |
| --- | --- |
| `sentineldesk/` | The agents, retrieval, the escalation gate, the pipeline and the API |
| `scripts/` | Index building and every eval |
| `data/` | 40 KB articles, 50 labelled eval tickets, the triage rules |
| `results/` | Saved eval runs, which EVAL_REPORT.md is generated from |

## Limitations

- **Synthetic data.** The KB articles and the tickets were written for this project, together, so they may share habits beyond the word overlap that was measured.
- **A small set, tuned on itself.** 50 tickets, and there's no separate held-out set yet. One ticket moves a slice's score by 10 to 33 points.
- **One model, far away.** Everything ran on `gpt-4o`, with the models in East US 2 and search in Central US, called from India.
- **Not deployed yet.** It runs locally.

## Next steps

- Compare a smaller model on the same eval, for cost against accuracy.
- Write a held-out set of messier, longer tickets.
- Deploy to Azure Container Apps with a managed identity, and run the gate and metric checks in CI.
