# Evaluation protocol

Run from backend using the existing Python environment.

~~~powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m evaluation.run
~~~

[Dataset](../backend/evaluation/scenarios.json) · [Measured summary](../backend/evaluation/results/SUMMARY.md) · [Per-scenario JSON](../backend/evaluation/results/mock.json) · [CSV](../backend/evaluation/results/mock.csv)

The ordered fixture contains 42 scored submissions and questions across infrastructure, employee roles, policy, products and operational dependencies. Each question sees only submissions available at that step. Each row declares normalized fact fields, passage, citation origin, date, source reliability, action, expected supporting submission keys and answer values. Scenarios share state intentionally. The runner uses FastAPI TestClient, production handlers, SQLite and deterministic mock providers in a temporary directory.

| Measure | Scoring rule |
|---|---|
| Extraction | Exactly one returned fact, expected subject, attribute, value, context, exact supporting passage and effective day. This measures the supported mock grammar. |
| Contradiction detection | A submission expected to produce an open dispute is positive. Compare that label to actual potential-conflict IDs. Explicit updates are resolution cases rather than open-dispute positives. |
| Resolution | Exact decision action across all seven supported actions. Duplicate accuracy uses the expected merge subset. |
| Temporal and context retrieval | Exact returned value set and exact supporting submission set. Half-open validity determines the gold answers. |
| Question answering | Exact evidence value set, expected values present in answer text and correct warning presence. Empty expectations require an abstention or clarification. This is structured correctness, not a human fluency rating. |
| Citations | Exact gold submission set, matching source ID/title and verbatim passage, and equality between cited memory IDs and evidence IDs. Empty abstentions count as correct empty citations. |
| Unsupported-answer rate | Fraction of questions with an extra value, an extra origin or an ungrounded cited passage. This does not detect arbitrary unsupported prose outside structured evidence. |

**Baseline.** For each question, rank the identical submissions seen so far by unique keyword overlap with the passage. Use the newest on ties and abstain on zero overlap. Return the observed extracted value of the top passage and cite that passage. Both systems receive the same passages, questions and extracted literal values. The baseline has no version intervals, conflict warnings, merged corroboration or dependency traversal. Both use exact expected value sets and warning requirements for Q&A and exact origin sets for citation comparison. Baseline citation pointers resolve directly to the original corpus. It is a simple lexical comparator, not an evaluation of every RAG design.

**Timing.** Sequential, in-process wall time includes HTTP serialization, validation and SQLite work. Decision policy timing instruments the actual decision function; ingestion including resolution also includes evidence and vector writes. After scoring, 150 synthetic nodes expand the register from 39 to 189 memories. Ten repeated search, graph and dashboard requests exercise this register. The analytics timing also includes two count checks. Median and nearest-rank p95 describe this run only. Cache warming, machine load, transport and model latency can change results.

**Audit.** Regression tests cover SDK transport errors, quota 429, transient 503, timeout, invalid model JSON, rollback, input validation, empty stores, graph truncation, unavailable backend, stale reviews, disputed answers and citations. Dependency linking previously loaded every active sourced memory on each new assertion, including when no dependency could match. The narrowed candidate read avoids that work on unrelated ingestions. Existing dependency regressions and the seeded upgrade verify behavior. No before/after speedup is claimed.

**Limits.** Small hand-authored scenarios reuse patterns and include only four positive contradiction cases. The evaluation is neither blinded nor representative of unrestricted language. No live Gemini measurements are included. For an optional quota-conscious check on an explicitly selected Free Tier project, use the separate generation and embedding test commands in README. No paid fallback exists.
