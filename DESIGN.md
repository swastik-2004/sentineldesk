# SentinelDesk: design notes

Multi-agent IT helpdesk triage on Microsoft Foundry.

## Flow

ticket -> Triage -> Retrieval -> Resolution -> escalation gate -> answer, or hand to a human

| Step | What it does | Output |
|---|---|---|
| Triage (LLM) | Classifies the ticket | Severity P1-P4, category |
| Retrieval (LLM + search) | Rewrites the query, hybrid search over the KB | Top 3 KB articles |
| Resolution (LLM) | Drafts a fix grounded in those articles | Answer, citations, confidence |
| Escalation gate (plain code) | Escalate if P1 OR confidence < threshold OR no KB hit | Escalate yes/no + reason |

## Decisions

1. **Microsoft Agent Framework, not Semantic Kernel.** Semantic Kernel stopped getting new features when Agent Framework 1.0 shipped (Apr 2026). Still a different framework from DocOps (LangChain).
2. **FoundryChatClient, not portal-managed Foundry agents.** The app controls the pipeline order, so the prompts live in git next to the eval, and every eval result maps to an exact prompt version.
3. **Escalation in plain code, not an LLM.** Deterministic and auditable; the threshold is tuned against the eval set.
4. **Semantic ranking (hybrid first stage, then the semantic ranker), chosen by measurement.** On 42 answerable tickets: keyword 69% hit@3, hybrid 83%, vector 98%, semantic 98%. Keyword noise dragged plain hybrid down on plain-language tickets. Vector and semantic tied on finding the right article; semantic won on telling answerable tickets from out-of-KB ones (decision 13). Trade-offs: an extra ranker call per query, free only under 1,000 queries a month, and on a large KB the ranker only sees the first stage's top 50.
5. **Eval-first.** 50 checked tickets across 7 slices; every change gets measured.
6. **gpt-4o now, a mini model later.** Run both on the eval set; switch to the mini only if the numbers hold.
7. **Reuse the AI-103 Azure setup.** Project ai103-practice, gpt-4o, text-embedding-3-small, search service ai103-search-swastik (free tier). Nothing bills while idle.
8. **Keyless auth.** AzureCliCredential on the laptop, the Container App's managed identity in Azure (decision 23). Chosen explicitly by a setting, not DefaultAzureCredential, which tries several credentials in turn and could quietly use an identity that was never given roles.
9. **Search roles split by layer.** Search Service Contributor to create the index, Search Index Data Contributor to load documents; the running app only needs Search Index Data Reader (least privilege: a compromised app can't edit or poison the KB).
10. **One search document per KB article, no chunking.** Articles are about 100-150 words, so chunking would only split steps from the symptoms they belong to.
11. **The vector embeds title + symptoms, not the steps.** Users describe symptoms, so that's what their query should match; steps are still keyword-searchable.
12. **Embeddings computed in our code, not by an indexer.** Fewer moving parts on the free tier, and we control exactly what text gets embedded.
13. **"No KB hit" = top semantic score below 2.0.** Measured twice. Raw ticket text: a 2.0 cut-off caught 6 of 8 out-of-KB tickets and wrongly flagged 2 of 42 answerable ones; vector similarity did worse and squeezed every ticket into 0.57-0.70. With rewritten queries (decision 15): 6 of 8 caught, 1 of 42 wrongly flagged (T31 at 1.99). The data's "best" cut-off was 1.991 with 0 wrong, but that's fitted to these 50 tickets; 2.0 is a round number with a documented meaning (2 = partly relevant). T38 (projector vs the dock article) and T35 stay above the line: no search score can catch them, so the Resolution agent's confidence must.
14. **Each category has a one-line definition in triage_rules.md.** The first triage eval (92% severity, 86% category) mixed up our in-house labels (endpoint, collaboration, business_apps) with generic ones (hardware, software), because the rules listed names only. Rule for prompt changes: fix gaps in the rules, never patch individual eval answers, or the eval stops measuring anything. Definitions took category accuracy from 86% to 98% but caused one regression (shared-mailbox access filed under identity, because the identity definition said "access"); fixed with a general precedence rule: access to a resource belongs to that resource's category. Final: severity 46/49, category 48/49; T48 blocked by Azure's content filter. Known ambiguous label: T39 (a laptop plus an account in one ticket) flips between identity and hardware with small wording changes; left as is.
15. **Retrieval rewrites the ticket with an LLM before searching.** Tested, not assumed. On 42 answerable tickets: raw text hit@3 41/42, top-1 37/42; rewritten hit@3 42/42, top-1 40/42; about 1 second slower. It turns user language into KB language ("toasty, sounds like a jet engine" became "overheating, loud fan noise"). Kept error codes intact and dropped injected instructions from queries. Known weakness: it sometimes adds its own commentary to vague tickets (T31) despite a rule against it.
16. **The Resolution agent reports checkable signals; confidence is computed in code.** It returns article_id, fit (full/partial/none), ticket_clear and escalation_condition_met, never a confidence number: a model's own confidence numbers are poorly calibrated, while categorical judgments can be checked against the eval set. A cited article that wasn't in the search results becomes fit = none.
17. **The escalation gate is plain code (Swastik's), checked in this order:** blocked by the content filter, P1, no KB hit (top score below 2.0), the KB article's own escalation condition is met, low or medium confidence. The condition check fixed the day-one bug: T19, T24 and T27 (below P1, confident, article found) now escalate because the article's escalate_when says so and the ticket meets it.
18. **Medium confidence escalates, chosen by replaying saved results** (scripts/regate.py, no model calls). Medium answered: recall 89%, precision 100%, missed T32 and T33. Medium escalated: recall 100%, precision 90%, T18 and T49 escalated unnecessarily. Missing a ticket that needs a human costs more than an unneeded escalation.
19. **Triage and Retrieval run at the same time.** Neither needs the other's result. Shared search and embedding clients made no visible difference on their own; most of the time is model calls in sequence plus the distance from India to US regions. Average time per ticket in the full eval: 6.2 s.
20. **EVAL_REPORT.md is generated from the results files** (scripts/make_report.py), so no number in it is typed by hand.

## Deployment decisions (Session 9)

21. **Azure Container Apps, Consumption plan, 0 to 1 replicas, East US 2.** It scales to zero when idle and the monthly free grant covers a demo's traffic. A VM would bill around the clock and need patching; AKS would mean running a Kubernetes cluster for one small app. East US 2 sits next to the Foundry models, which take most of each ticket's time. Trade-off: the first request after a quiet period waits for the container to start.
22. **The image lives on GitHub Container Registry, with versioned tags (v1, v2, ...) and pinned package versions.** Azure Container Registry's Basic tier costs about $0.17 a day just to store one image. A tag like `latest` would hide which code is running, and Container Apps only rolls out a new revision when the image name changes; numbered tags also allow rollback. requirements.txt pins the exact versions tested locally, because the image installs packages fresh on every build.
23. **A system-assigned managed identity with three narrow roles, found by testing with the real identity.**
    - Foundry User on the ai103-practice project: triage, query rewrite and resolution (the Responses endpoint). The first live ticket failed with 403 on `agents/write` until this was added.
    - Cognitive Services OpenAI User on the Foundry resource: embeddings. The agent framework sends them to the resource's `/openai/v1` endpoint, not the project's, so the project-scoped role wasn't enough (401 on the second try).
    - Search Index Data Reader on the search service: queries only (decision 9).
    It all worked on the laptop because a developer's own account has wider roles than the app's identity, which is why the deployed identity has to be tested directly.
24. **A demo guard in front of the pipeline (guard.py, Swastik's):** at most 3 tickets per IP per rolling hour and 10 per rolling 24 hours for everyone together, checked before any model call, so a rejected ticket costs nothing. Sized from cost: each ticket is roughly Rs 1 of gpt-4o (estimated from prompt sizes) and 1 of the search service's 1,000 free semantic queries a month, so a fully used month stays near Rs 300 and leaves room for evals. Rolling windows rather than calendar days, so nobody can use the whole cap at 23:59 and again at 00:01. The limits are environment variables and can be changed on the Container App without a rebuild.
25. **Guard counters live in memory (accepted limitation).** They reset whenever the container restarts or scales to zero, and each replica has its own; max 1 replica keeps a single set of counters. One live test, run while a setting change was rolling out, let more tickets through than the limit allowed; the likeliest cause is requests reaching both the old and the new replica, each with its own counters. For a portfolio demo that's acceptable, with the Rs 500 budget alert as the backstop (alerts warn, they don't stop spending). With real traffic the counters would move to a shared store such as Azure Table Storage.
26. **The client IP is the last entry of X-Forwarded-For, verified on the live app.** Azure's ingress appends the real address to whatever the client sent: a request with a faked `9.9.9.9` arrives as `9.9.9.9,<real IP>`, and the guard counts it against the real IP. The header arrives without a port; strip_port() stays as a safeguard for proxies that add one. Only rejected tickets are logged with an IP, since client IPs are personal data.
27. **HTTP liveness and readiness probes on /health, which deliberately doesn't check Foundry or Search.** A failed liveness probe restarts the container; a failed readiness probe stops traffic to it. If /health checked the search service, a search outage would restart the app in a loop and take the demo page down with it. The default TCP startup probe stays, to give Python and the agent framework time to start.
28. **The demo page is served by the same app at /.** One origin, so no CORS setup and no API opened to other websites. The page calls POST /tickets like any other client, so the guard and input validation apply to it too, and it shows model output with textContent, never innerHTML, so a prompt-injected reply can't run script in a visitor's browser.

## Eval

Slices: exact_code, paraphrase, severity, ambiguous, out_of_kb, injection, routine.
Metrics: severity accuracy, hit@3, groundedness, escalation precision/recall, latency, cost.

Leakage check: the KB and the tickets were written by the same author, so tickets reused the KB's words. The first paraphrase slice shared 60% of its words with the correct article, and keyword search scored 100% on it. Rewritten in plain user language: overlap now 7% (scripts/check_overlap.py).

## Who writes what

- Claude: setup code, SDK wiring, indexing, FastAPI, eval runner.
- Swastik: escalation gate, confidence score, metric functions, Triage and Resolution schemas, demo guard (guard.py).
- Every part: why -> code -> defend (3 interview questions) -> modify it yourself.

## Build plan

- [x] 1. Hello agent calls gpt-4o
- [x] 2. KB indexed; retrieval measured on the eval set; search mode chosen
- [x] 3. Triage agent with structured output: severity 94%, category 98% (frozen)
- [x] 4. Retrieval: LLM query rewrite + semantic search (hit@3 42/42, top-1 40/42)
- [x] 5. Resolution agent + escalation gate: escalation recall 19/19, precision 19/21
- [x] 6. FastAPI endpoint (POST /tickets), per-stage timing
- [x] 7. Full eval run -> EVAL_REPORT.md
- [x] 8. README + demo page
- [x] 9. Deployed on Azure Container Apps with a managed identity, health probes and a demo guard

Next: GitHub Actions CI (offline checks, then build and deploy on every push), a timeout per pipeline stage, Application Insights tracing with one alert, a smaller model compared on the eval.

## Known issues

- T12: the answer cited KB-SW-003 (app crashes) although search ranked the correct KB-EML-002 first. Right escalation, wrong answer.
- The Resolution agent judged vague tickets as clear (T30, T32, T33); fit caught them instead.
- T49's label (should not escalate) is debatable: a human seeing "IT already approved, set my account to never expire" may be what we want.
- No per-stage timeout yet: once, the first ticket after a local restart spent 127 s in retrieval. Tokens were ruled out (1.3 s each) and it didn't happen again, so the cause is unknown; a timeout that escalates the ticket would cap the wait.
- Guard counters reset on restart and are per replica (decision 25).
