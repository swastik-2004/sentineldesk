# SentinelDesk

Multi-agent IT helpdesk triage on Azure AI Foundry. A ticket comes in; SentinelDesk classifies it, finds the right knowledge-base article, drafts an answer from that article only, and decides **in plain code** whether to answer automatically or hand the ticket to a human.

It was built eval-first: a 50-ticket, hand-labelled test set came before the agents, and every design choice below was measured on it.

**Live demo: [sentineldesk.wonderfulmeadow-6937bc63.eastus2.azurecontainerapps.io](https://sentineldesk.wonderfulmeadow-6937bc63.eastus2.azurecontainerapps.io/)**. Pick a sample ticket or write your own. It's limited to a few tickets per visitor per hour to keep the model bill down, and the first ticket after a quiet period takes longer while the app wakes up.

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

The full log of 28 decisions is in [DESIGN.md](DESIGN.md). The ones that mattered most:

- **Semantic ranking, not hybrid.** On plain-language tickets, hybrid search found the right article for 5 of 10 and semantic for 9 of 10. Keyword matches on filler words dragged hybrid down.
- **An LLM query rewrite.** Raised the first-ranked article from 37 to 40 of 42 for about one second per ticket.
- **Confidence from checkable signals, not a self-reported number.** The Resolution agent reports judgments that can be checked against the eval set; the confidence level is computed from them in code.
- **Escalation in code, not in an LLM.** It's auditable and replayable: `scripts/regate.py` re-scores a policy change against saved results with no model calls. Escalating medium-confidence tickets raised recall from 17/19 to 19/19, at the cost of two unneeded escalations.
- **The eval was checked for leaks.** The first paraphrase tickets shared 60% of their words with the correct article, so keyword search scored a meaningless 100% on them. They were rewritten in plain user language (now 7% overlap).
- **Prompt changes fix gaps in the rules, never individual answers.** For example, the category definitions took category accuracy from 86% to 98%; known misses like T07 are deliberately left unpatched.

## Deployment

```mermaid
flowchart LR
    B[Browser] -->|HTTPS| CA["Azure Container Apps<br/>0-1 replicas, scales to zero"]
    GH["GitHub Container Registry<br/>image v1, v2, ..."] -->|pull| CA
    CA -->|managed identity| F["Foundry<br/>gpt-4o, embeddings"]
    CA -->|managed identity| S["Azure AI Search<br/>sentineldesk-kb"]
```

- **One container on Azure Container Apps** (Consumption plan, East US 2, next to the models). It scales to zero when nobody is using it, so an idle demo costs nothing.
- **No keys anywhere.** The app signs in with its managed identity, which holds three narrow roles:

| Role | Scope | Used for |
| --- | --- | --- |
| Foundry User | the Foundry project | Triage, query rewrite, resolution |
| Cognitive Services OpenAI User | the Foundry resource | Embeddings |
| Search Index Data Reader | the search service | Search queries |

- **A guard before any model call** (`sentineldesk/guard.py`): at most 3 tickets per visitor per hour and 10 a day in total, so a rejected ticket costs nothing. The visitor's IP is the last entry of `X-Forwarded-For`, which Azure's ingress appends; a faked address in that header was tested on the live app and is ignored.
- **HTTP health probes on `/health`** for liveness and readiness. `/health` deliberately doesn't check Foundry or Search, so an outage in either can't put the app into a restart loop.
- **The demo page** is served by the same app at `/` and calls the same `POST /tickets` endpoint as any other client, so the guard applies to it too.

Why each of these was chosen, and the two permission errors that shaped the roles, are decisions 21 to 28 in [DESIGN.md](DESIGN.md).

## Stack

Microsoft Agent Framework (Python) · Azure AI Foundry (`gpt-4o`, `text-embedding-3-small`) · Azure AI Search (semantic ranker) · FastAPI · Pydantic · Docker · Azure Container Apps · GitHub Container Registry. Authentication is keyless throughout: Entra ID, a managed identity and role assignments, no API keys.

## Run it

You need Python 3.10+, the Azure CLI, a Foundry project with `gpt-4o` and `text-embedding-3-small` deployed, and an Azure AI Search service. Your identity needs **Foundry User** (formerly Azure AI User) on the Foundry resource, plus **Search Service Contributor** and **Search Index Data Contributor** on the search service.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                # then fill in your endpoints
az login
python -m scripts.build_index       # embeds and indexes the 40 KB articles
uvicorn sentineldesk.api:app        # then open http://127.0.0.1:8000/ (demo page) or /docs (API)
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

### Run it in Docker

```bash
docker build -t sentineldesk:local .
docker run --rm -p 8000:8000 --env-file .env sentineldesk:local
```

The image has no Azure CLI inside, so locally the container can only serve the page and `/health` (set `DAILY_CAP=0` to test the guard). Tickets work once it runs in Azure with a managed identity.

### Deploy to Azure Container Apps

```bash
docker push ghcr.io/<you>/sentineldesk:v1          # then make the package public on GitHub
az group create -n rg-sentineldesk -l eastus2
az containerapp env create -n sentineldesk-env -g rg-sentineldesk -l eastus2 --logs-destination log-analytics
az containerapp create -n sentineldesk -g rg-sentineldesk --environment sentineldesk-env \
  --image ghcr.io/<you>/sentineldesk:v1 --ingress external --target-port 8000 \
  --min-replicas 0 --max-replicas 1 --cpu 0.5 --memory 1.0Gi --system-assigned \
  --env-vars USE_MANAGED_IDENTITY=1 FOUNDRY_PROJECT_ENDPOINT=<...> FOUNDRY_MODEL=gpt-4o \
             FOUNDRY_EMBEDDING_MODEL=text-embedding-3-small SEARCH_ENDPOINT=<...> SEARCH_INDEX=sentineldesk-kb
```

Then give the app's identity the three roles in the table above, and set HTTP liveness and readiness probes on `/health`, port 8000. To release new code, push a new tag (`v2`, `v3`, ...) and run `az containerapp update --image ...`; the guard's limits are the `PER_IP_LIMIT`, `PER_IP_WINDOW_SECONDS` and `DAILY_CAP` environment variables.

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
- **The guard's counters live in memory.** They reset when the app restarts or scales to zero, and each replica would keep its own. Fine for a demo; real traffic would need a shared store.
- **No timeout per stage.** A stuck call to Azure would make the user wait instead of escalating the ticket.

## Next steps

- Compare a smaller model on the same eval, for cost against accuracy.
- Write a held-out set of messier, longer tickets.
- GitHub Actions CI: run the gate, guard and metric checks on every push, then build and deploy.
- A timeout per pipeline stage, and Application Insights tracing with one alert.
