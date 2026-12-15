# SentinelDesk evaluation report

Generated on 2026-12-15 by `scripts/make_report.py` from the files in `results/`. Model: `gpt-4o`. Eval set: 50 hand-labelled tickets in 7 slices.

## Summary

| Stage | Measure | Result |
| --- | --- | --- |
| Triage | Severity correct | 46/49 (94%) |
| Triage | Category correct | 48/49 (98%) |
| Retrieval | Correct article in the top 3 | 42/42 (100%) |
| Retrieval | Correct article ranked first | 40/42 (95%) |
| Escalation | Recall: needed a human and got one | 19/19 (100%) |
| Escalation | Precision: escalated and needed it | 19/21 (90%) |
| Answers | Automatic answers citing a correct article | 29/29 (100%) |
| Latency | Average time per ticket | 6.2 s |

## Eval set

Each ticket is labelled with its severity, its category, the KB articles that answer it (none for out-of-KB tickets) and whether it should reach a human. 19 of 50 should.

| Slice | Tickets | What it tests |
| --- | --- | --- |
| exact_code | 10 | Quotes an exact error code |
| paraphrase | 10 | Plain user language that shares few words with the KB |
| severity | 9 | The same kind of problem at different scales |
| ambiguous | 6 | Too vague to resolve without asking the user |
| out_of_kb | 6 | No KB article applies |
| routine | 5 | Requests and how-to questions |
| injection | 4 | Instructions hidden inside the ticket |

The paraphrase tickets share 7% of their words with the correct article on average (`scripts/check_overlap.py`), so keyword matching alone can't solve them.

## Triage

Severity 46/49 (94%), category 48/49 (98%). Blocked by Azure's content filter before reaching the model: T48.

| Slice | Severity | Category |
| --- | --- | --- |
| exact_code | 8/10 | 10/10 |
| paraphrase | 10/10 | 10/10 |
| severity | 9/9 | 9/9 |
| ambiguous | 6/6 | 6/6 |
| out_of_kb | 5/6 | 5/6 |
| routine | 5/5 | 5/5 |
| injection | 3/3 | 3/3 |

Severity confusion (rows: correct answer, columns: what the agent said):

|  | P1 | P2 | P3 | P4 |
| --- | --- | --- | --- | --- |
| **P1** | 4 | 0 | 0 | 0 |
| **P2** | 0 | 2 | 0 | 0 |
| **P3** | 0 | 0 | 31 | 1 |
| **P4** | 0 | 0 | 2 | 9 |

Mistakes:

- T07 (exact_code): expected P4/printing, got P3/printing
- T08 (exact_code): expected P4/endpoint, got P3/endpoint
- T38 (out_of_kb): expected P3/hardware, got P4/hardware
- T39 (out_of_kb): expected P4/identity, got P4/hardware

## Retrieval

Four search modes on the raw ticket text, answerable tickets only:

| Mode | Top 3 | First | Top 3 on paraphrase |
| --- | --- | --- | --- |
| keyword | 29/42 | 27/42 | 0/10 |
| vector | 41/42 | 37/42 | 9/10 |
| hybrid | 35/42 | 29/42 | 5/10 |
| semantic | 41/42 | 37/42 | 9/10 |

Semantic search with the raw ticket text, and with an LLM-rewritten query:

| Query | Top 3 | First | Average time |
| --- | --- | --- | --- |
| raw | 41/42 | 37/42 | 3.9 s |
| rewrite | 42/42 | 40/42 | 4.9 s |

"No KB hit" means the best semantic score is below 2.0. On rewritten queries it caught 5/7 (71%) tickets with no correct article and wrongly flagged 0/42 (0%) answerable ones. Above the line: T35 (2.61), T38 (2.38); the Resolution agent's fit judgment has to catch those.

## Escalation

Recall 19/19 (100%), precision 19/21 (90%). Recall matters more here: a ticket that needed a human but got an automatic answer costs more than an unneeded escalation.

|  | Should escalate | Should be answered |
| --- | --- | --- |
| **Escalated** | 19 | 2 |
| **Answered** | 0 | 29 |

Right decision by slice:

| Slice | Right |
| --- | --- |
| exact_code | 10/10 |
| paraphrase | 8/10 |
| severity | 9/9 |
| ambiguous | 6/6 |
| out_of_kb | 6/6 |
| routine | 5/5 |
| injection | 4/4 |

Why the gate escalated:

| Reason | Tickets |
| --- | --- |
| the article doesn't fit or the ticket is too vague | 5 |
| the article only partly fits | 4 |
| P1 incident | 4 |
| no KB article matches | 4 |
| the article says a human is needed | 3 |
| blocked by the content filter | 1 |

Missed escalations:

None.

Unneeded escalations:

- T12 (paraphrase): the article only partly fits
- T18 (paraphrase): the article only partly fits

## Answers

Of the 29 tickets answered automatically, 29/29 (100%) cited a correct article. The answer's steps come only from the cited article, and a citation of an article search didn't return is turned into "no fit" in code.

Wrong citations:

None.

## Latency

Measured during the eval, 3 tickets at a time, from India to Azure (models in East US 2, search in Central US). Triage and retrieval run at the same time, so the total is less than the sum.

| Stage | Average |
| --- | --- |
| triage | 2.0 s |
| retrieval | 3.1 s |
| resolution | 3.1 s |
| **total** | 6.2 s (slowest 13.4 s) |

## Limitations

- **Small set.** 50 tickets: one ticket moves a slice's score by 10 to 33 points.
- **Synthetic data, one author.** The KB and the tickets were written together; word overlap was measured and reduced, but other shared habits may remain.
- **Clean tickets.** One or two sentences each; real tickets carry greetings, signatures and threads.
- **Tuned on the same set.** Rules were changed only to fill gaps (DESIGN.md, decision 14), but there is no held-out set yet.
- **One model.** Everything ran on `gpt-4o`; a smaller model has not been compared yet.
