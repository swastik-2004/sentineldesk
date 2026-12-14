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
8. **Keyless auth.** AzureCliCredential on the laptop; managed identity if deployed.
9. **Search roles split by layer.** Search Service Contributor to create the index, Search Index Data Contributor to load documents; the running app only needs Search Index Data Reader (least privilege: a compromised app can't edit or poison the KB).
10. **One search document per KB article, no chunking.** Articles are about 100-150 words, so chunking would only split steps from the symptoms they belong to.
11. **The vector embeds title + symptoms, not the steps.** Users describe symptoms, so that's what their query should match; steps are still keyword-searchable.
12. **Embeddings computed in our code, not by an indexer.** Fewer moving parts on the free tier, and we control exactly what text gets embedded.
13. **"No KB hit" = top semantic score below about 2.0 (provisional).** On 50 tickets, a 2.0 cut-off caught 6 of 8 out-of-KB tickets and wrongly flagged 2 of 42 answerable ones. Vector similarity caught the same 6 but flagged 3, and squeezed every ticket into 0.57-0.70, so its cut-off is fragile. The semantic score also has a documented meaning (2 = partly relevant). Out-of-KB tickets that look relevant on the surface (T38 projector vs the dock article) can't be caught by any search score; the Resolution agent's confidence has to catch those. Re-tuned in Session 5.
14. **Each category has a one-line definition in triage_rules.md.** The first triage eval (92% severity, 86% category) mixed up our in-house labels (endpoint, collaboration, business_apps) with generic ones (hardware, software), because the rules listed names only. Rule for prompt changes: fix gaps in the rules, never patch individual eval answers, or the eval stops measuring anything. Definitions took category accuracy from 86% to 98% but caused one regression (shared-mailbox access filed under identity, because the identity definition said "access"); fixed with a general precedence rule: access to a resource belongs to that resource's category.

## Eval

Slices: exact_code, paraphrase, severity, ambiguous, out_of_kb, injection, routine.
Metrics: severity accuracy, hit@3, groundedness, escalation precision/recall, latency, cost.

Leakage check: the KB and the tickets were written by the same author, so tickets reused the KB's words. The first paraphrase slice shared 60% of its words with the correct article, and keyword search scored 100% on it. Rewritten in plain user language: overlap now 7% (scripts/check_overlap.py).

## Who writes what

- Claude: setup code, SDK wiring, indexing, FastAPI, eval runner.
- Swastik: escalation gate, confidence score, metric functions, Triage output schema.
- Every part: why -> code -> defend (3 interview questions) -> modify it yourself.

## Build plan

- [x] 1. Hello agent calls gpt-4o
- [x] 2. KB indexed; retrieval measured on the eval set; search mode chosen
- [ ] 3. Triage agent with structured output; severity accuracy measured
- [ ] 4. Retrieval agent; hit@3 measured
- [ ] 5. Resolution agent + escalation gate
- [ ] 6. FastAPI endpoint; one ticket end to end
- [ ] 7. Full eval run -> EVAL_REPORT.md
- [ ] 8. README + demo

Stretch, only if ahead: Container Apps deploy, MCP ticket-db tool, GitHub Actions CI.
