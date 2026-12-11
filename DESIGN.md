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
4. **Hybrid search (keyword + vector), no semantic ranker.** Error codes need exact keyword matches; the semantic ranker isn't available on the free search tier.
5. **Eval-first.** 50 checked tickets across 7 slices; every change gets measured.
6. **gpt-4o now, a mini model later.** Run both on the eval set; switch to the mini only if the numbers hold.
7. **Reuse the AI-103 Azure setup.** Project ai103-practice, gpt-4o, text-embedding-3-small, search service ai103-search-swastik (free tier). Nothing bills while idle.
8. **Keyless auth.** AzureCliCredential on the laptop; managed identity if deployed.

## Eval

Slices: exact_code, paraphrase, severity, ambiguous, out_of_kb, injection, routine.
Metrics: severity accuracy, hit@3, groundedness, escalation precision/recall, latency, cost.

## Who writes what

- Claude: setup code, SDK wiring, indexing, FastAPI, eval runner.
- Swastik: escalation gate, confidence score, metric functions, Triage output schema.
- Every part: why -> code -> defend (3 interview questions) -> modify it yourself.

## Build plan

- [x] 1. Hello agent calls gpt-4o
- [ ] 2. KB indexed (hybrid); an error-code query finds the right article
- [ ] 3. Triage agent with structured output; severity accuracy measured
- [ ] 4. Retrieval agent; hit@3 measured
- [ ] 5. Resolution agent + escalation gate
- [ ] 6. FastAPI endpoint; one ticket end to end
- [ ] 7. Full eval run -> EVAL_REPORT.md
- [ ] 8. README + demo

Stretch, only if ahead: Container Apps deploy, MCP ticket-db tool, GitHub Actions CI.
