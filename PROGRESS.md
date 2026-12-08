# MemoryMesh progress

## Phase 2 · Gemini free-tier verification · 8 December 2026

Confirmed Google lists standard Free Tier inference for the configured generation and embedding defaults. A Free Tier project with available quota is required for live use. [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing/)

- Added an indexed digest of the exact embedding input to SQLite. A version 2 to 3 migration populates the index for existing structured-v1 vectors. New historical memories and matching search queries reuse compatible vectors even after restarting the API.
- The official SDK transport test recorded zero additional embedding requests for a dated resubmission and a search matching a persisted input after restart. The dated submission still created distinct historical records.
- The complete backend suite passed 51 tests. The separate live generation and embedding tests were skipped. No Gemini key was configured, so project access and live output remain unverified.
- The frontend production build and all three Playwright tests passed. A separate manual mock API walkthrough returned created, duplicate and potential-conflict decisions. Reopening its disposable database returned Python 3.10 ACTIVE and 3.11 DISPUTED, with both supporting excerpts attached to 3.10.
- Checked the project virtual environment for local model runtimes, model-download libraries and GPU dependencies. None were found to remove. Pip reported consistent dependencies. The requirements now pin the SDK transport imported by the adapter and offline transport tests.

## Phase 2 provider update · 7 December 2026

The Gemini Developer API is the sole cloud inference backend. One server-side key configures structured extraction, targeted semantic classification and hosted embeddings. The defaults are `gemini-3.1-flash-lite` and `gemini-embedding-001` with 768-dimensional vectors. The configuration accepts explicitly supported free-tier model IDs and surfaces quota exhaustion as HTTP 429. Project billing and available quota must be checked in AI Studio. Future approved QA work should reuse the Gemini generation adapter.

| Verification executed | Result |
| --- | --- |
| Complete Pytest suite | 50 passed, 2 opt-in live tests skipped. No Gemini key was configured. |
| Official SDK with simulated HTTP transport | Validated structured requests, response validation, actual model paths, a single generation and embedding request for two facts, replay, cache reuse, bounded retries, classification, quota handling and transactional failure behavior. A fresh app instance corroborated the same memories without an embedding request. |
| Frontend | TypeScript and Vite production build succeeded. All 3 Playwright tests passed through local services, covering submission, duplicate evidence, potential conflicts, and semantic search. |
| Separate manual API check | Gemini mode advertised the configured models and returned 503 for a missing key. In mock mode, ingested a synthetic deployment assertion, replayed it, added evidence and ingested a changed version. After a service restart, filtered search returned 3.10 ACTIVE and 3.11 DISPUTED. The original had two supporting excerpts and the conflict list contained one entry. |
| Project dependency audit | Installed google-genai 3.7.0 inside the backend virtual environment. Pip dependency verification succeeded. The virtual environment contained no identified local-model or GPU packages to remove. |

**Live verification outstanding.** Real generation and embedding smoke tests are separate and opt-in. Use a Free Tier project key and the [PowerShell commands](docs/INGESTION.md#provider-settings). These checks consume live quota. Offline tests verify the adapter contract and workflow; project authorization, model access and actual live output remain unverified.

Changes are concentrated in `backend/app/services/gemini.py`, provider configuration and selection, ingestion and search, the UI mode indicator, and `backend/tests/test_gemini*.py`. Memory vectors remain in SQLite under their existing model-specific identities. The previous implementation record below documents the earlier Phase 2 build.

## Phase 2 · Complete · 7 December 2026

Implemented natural-language ingestion, interchangeable hosted/mock extraction and embeddings, persistent compatible vector search, evidence-backed duplicate handling, heuristic confidence and unresolved conflict recording. SQLite upgrades populated Phase 1 databases transactionally. The existing dashboard includes an Ingestion page. Phase 3 requires separate approval.

### Verification record

| Check executed | Observed result |
| --- | --- |
| Phase 1 baseline before edits | 23 Pytest tests and 2 Playwright tests passed. TypeScript and the Vite production build succeeded. |
| Final backend suite | 46 passed on Python 3.11, including the original 23 tests. Covered grounded extraction, missing fields, exact and semantic duplicates, source independence, contexts, historical intervals, conflicts, concurrent retries, incompatible vectors, rollback, provider failures and persistence. |
| Database migration | Populated unversioned tables retained their UUIDs, values and foreign-key links across two startups. An intentionally invalid legacy foreign key forced a rollback and restored the original schema. |
| Final frontend build | TypeScript checking and the Vite production build succeeded. |
| Final Playwright suite | 3 passed in headless Edge. The ingestion test submitted a passage, replayed it, recorded corroboration and a dispute, searched for the memory and read its evidence. Mobile layout stayed within a 390-pixel viewport. |
| Separate manual workflow | Started Uvicorn and Vite on temporary loopback ports. Submitted “Server A uses Python 3.10 in production.” through Edge. The card showed mock mode, production context, two unspecified dates and 57.5% heuristic confidence. Replayed the request, submitted a paraphrase from a second source and submitted version 3.11. After restarting Uvicorn, history contained three submissions, one conflict remained open and the original memory had two supporting excerpts. Filtered search returned 3.10 ACTIVE and 3.11 DISPUTED. |
| Hosted integration | No configured provider key was present. No live hosted request was made. The real HTTP adapter was exercised with simulated success, timeout, rejected credentials, unavailable service, malformed JSON, missing fields and invalid embedding metadata. |

Automated tests and the separate walkthrough used isolated SQLite files and synthetic inputs. Pytest emitted the existing Starlette/HTTPX test-client deprecation warning. No benchmark was run.

### Known limitations

- Mock extraction supports a small English grammar for demos. It reports skipped passages. Hosted extraction requires an endpoint that supports JSON chat responses and embeddings; its factual interpretation still merits review. Grounding checks catch unsupported literals and dates but cannot prove entailment.
- Semantic deduplication uses a conservative attribute-specific equivalence vocabulary. Unrecognized paraphrases can remain separate or be flagged for review. A source reference approximates independence; source reliability is supplied by the caller.
- Search scans the local register and caches embeddings lazily. The first hosted search may incur indexing latency and cost. Concurrent first-time requests can repeat inference before a single database transaction commits. The local database stores submitted text in plaintext for provenance.
- The project targets a trusted local user. Authentication, large-scale indexing, conflict resolution, cross-memory temporal reasoning and benchmarks are outside this phase.

See the [Phase 2 file inventory and design decisions](docs/ARCHITECTURE.md#phase-2-file-responsibilities), [API examples](docs/INGESTION.md#api-contract) and [Windows run commands](README.md#run-on-windows-11).

## Phase 1 · Complete · 6 December 2026

The six requested API endpoints, seven relational tables (six domain models and the provenance join table), manual memory/source workflow and responsive dashboard are implemented. A repeated subject and attribute preserves each assertion and its provenance. The dashboard shows actual stored records and distinguishes an empty database from an unavailable one.

## Verification record

| Check executed on Windows | Observed result |
| --- | --- |
| Python 3.11.9 · `python -m pytest -q` in the backend virtual environment | 23 passed. Coverage includes health, CORS, source and memory creation and retrieval, input rejection, transaction rollback, missing records and reopening the database. |
| `npm.cmd run build` | TypeScript checking and Vite production build succeeded. |
| `npm.cmd run test:e2e` using Microsoft Edge | 2 passed. Created a source within a memory form, saved the memory, reloaded, inspected details, searched records and opened the source on mobile. Verified loading, failure and retry against a recovered API. |
| Manual API walkthrough using two Uvicorn processes in succession | Health returned connected and /docs returned 200. Saved different values for one subject/attribute. After restart, both UUIDs, values, ACTIVE statuses and source links matched the originals. An unknown UUID returned 404. |
| Visual inspection | Reviewed the populated desktop dashboard and 390-pixel mobile source directory. Adjusted wrapping of source types and dates. |

All verification used disposable SQLite files. See [Windows setup and verification commands](README.md#verification).

## Phase 1 limitations at handoff

- The service targets one trusted local user. Authentication, pagination and schema migrations are future work. The dashboard fetches the full register and filters in the browser.
- Conflict detection, resolution, inference and temporal retrieval await their respective phases. Manual entries start ACTIVE, including contradictory entries.
- Starlette's test client emitted one deprecation warning for its HTTPX transport. The pinned test stack passed. Revisit the transport when updating dependencies.
- No performance benchmark has been run. Phase 2 awaits approval.

## Phase 3 verification and handoff

The production build passed. The full offline backend suite completed with 58 passed and two opt-in live checks skipped using an in-process asyncio runner. Windows blocked asyncio loopback self-pipe initialization in the normal runner. The verification runner used a threading event for wakeups. Six selected storage, migration and SDK tests also passed under ordinary pytest. An independent FastAPI TestClient walkthrough returned CREATE, REPLACE, DISPUTED and manual COEXIST with four audit entries.

Playwright timed out during server setup before executing browser assertions. Both live checks were separately attempted against the confirmed Free Tier configuration and returned provider temporary unavailability. Browser and hosted acceptance remain open. The baseline build passed; the pre-change backend and browser baseline could not be established.

~~~powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m pytest -q
$env:AI_MODE = 'gemini'
.\.venv\Scripts\python.exe -m pytest -q tests/test_gemini_live.py::test_live_generation --live-gemini
.\.venv\Scripts\python.exe -m pytest -q tests/test_gemini_live.py::test_live_embedding --live-gemini
Set-Location ..\frontend
npm.cmd run build
npm.cmd run test:e2e
~~~

New backend files are services/resolution.py, routers/resolutions.py, tests/test_resolution.py and tests/test_resolution_storage.py. Existing migration, app registration, ingestion contracts and router, ingestion service, Gemini/mock providers, Gemini tests and migration tests changed. Frontend changes span src/ConflictCenter.tsx, App.tsx, Ingestion.tsx, styles.css and tests/ingestion.spec.ts. README.md, AGENTS.md and docs/ARCHITECTURE.md document the new behavior.

### Phase 3 follow-up — dated from/to migrations

Read-only inspection found Gemini receipts with matching entity, attribute and source, correct dates, differing scope spellings and an automatic COEXIST event. Normalization now accepts equivalent deployment scope phrases and optional Python value prefixes for comparison. Stored passages and structured-v1 embedding inputs retain their original conventions. A fully grounded same-source from/to migration can replace a unique eligible predecessor at default reliability. Original decisions and existing data stay intact.

New exact-passage, extraction-variation and negative regression cases are in backend/tests/test_natural_migration.py. The full suite passed 64 tests in the in-process Windows asyncio runner, with two opt-in live checks skipped. Frontend production build passed. A fresh mock API walkthrough on a disposable database returned CREATE then REPLACE. Reopening the application confirmed SUPERSEDED/ACTIVE, the March 1 boundary, SUPERSEDES and both audit events. Playwright timed out in server setup at 30 seconds.

### Phase 3 follow-up — split extraction and product identity

Stored Omega evidence contained software_version and previous_software_version for one migration. Both legacy decisions were CREATE and both submission effective dates were absent in the inspected database. Gamma's legacy second decision was COEXIST. Read-only reconciliation previews identify Gamma's dated pair and Omega's three records. No development records were rewritten.

Replaying Omega's saved validated Gemini claims under a fresh name with the reported effective dates produced one UPDATE, two database rows, the March 1 boundary, one SUPERSEDES edge and CREATE/REPLACE audit events. Full backend suite under the in-process Windows asyncio runner: 75 passed and three opt-in hosted tests skipped. Frontend production build passed. Playwright timed out in server setup. A separate fresh-entity live Gemini ingestion attempt returned HTTP 503 on extraction and left zero memories, relationships and decisions. The independent live embedding check also failed with provider temporary unavailability. Live acceptance remains open.
Titan and Rahul investigation: all four submission dates and memory starts were null. Rahul also lost the previous value during employer-suffix parsing. Read-only repair previews identified one pair each. With the actual saved extraction objects and supplied dates, an isolated API replay persisted two SUPERSEDES edges, two REPLACE events and the expected March boundaries. Full offline suite: 78 passed, four opt-in tests skipped (in-process Windows runner). Production build passed. Both separately attempted fresh live workflows returned 503. Playwright timed out during setup.
Atlas trace: two Java 17 records, one undated and one dated January 1, failed the unique-candidate gate. Isolated replay of all three saved Gemini extractions persisted CREATE, COEXIST, REPLACE, with both predecessors closed on March 1. Full in-process backend suite 79 passed, 7 opt-in tests skipped; frontend build passed. All five separately attempted hosted workflows returned HTTP 503 at first ingestion. Running desktop service identity and frontend connectivity were inaccessible from the execution environment.
Observation enrichment: verified unknown-then-dated ingestion reuses the memory ID, retains two evidence links and the original replay receipt, and permits one later SUPERSEDES edge. Reverse order retains the known date; different known starts, passages and sources stay separate. Full in-process backend suite: 83 passed, seven opt-in live tests skipped. No historical data migration.

### Phase 3 acceptance · 8 December 2026

The final Windows run used the existing backend Python 3.11 environment, temporary SQLite databases and synthetic live inputs. The normal backend suite passed 89 tests and skipped the seven opt-in cases. Separate live generation and embedding checks passed. All five live transition workflows passed in one run, covering Java replacement, Java disagreement, different environments, Python migration and employer-scoped promotion. The TypeScript/Vite production build passed and all three Edge Playwright tests passed.

Earlier runs in this verification returned successful Gemini responses with inconsistent version-property names and truncated subjects. Ingestion now grounds those observed variations in the source passage. A second extraction of an identical passage after restart could also produce a different observation. A date-only resubmission can now reuse its saved Gemini assertion and apply the ordinary grounding and decision checks. An additional employer assertion exposed a single-fact assumption in the live test. It now checks the target property, IDs, statuses, interval, relationships and audit. The browser test now selects the Decision control by its accessible combobox role.

An independent live Java walkthrough across restarts returned CREATE, MERGE_DUPLICATE and REPLACE. It retained both predecessor evidence links, one March 1 supersession edge, three audit events and the original undated receipt. Offline replay using the three saved Atlas extractions also passed. Seeding the legacy two-predecessor state closed both predecessors and produced two edges. New ingestion closed one predecessor and produced one edge. Both scenarios preserved and replayed all three receipts. Manual review returned its original event on an identical retry and HTTP 409 on an incompatible retry.

The active Gemini configuration used google-genai 3.7.0, gemini-3.5-flash-lite and gemini-embedding-001 at 768 dimensions. The earlier HTTP 503 did not recur; its historical cause remains unknown. Runtime verification used this checkout and disposable services. The existing development Atlas records were inspected read-only. They still show two active Java 17 observations and a disputed Java 21.

Phase 3 passed functional acceptance in this checkout. Local master has no commits, the index is empty, no remote is configured and PROGRESS.md is ignored. The earlier pushed baseline cannot be verified from this checkout. No commit or push was performed.

## Phase 4 · 8 December 2026

Implemented temporal and context-aware retrieval, dependency links and impact traversal, grounded question answering and the Ask MemoryMesh evidence timeline. Schema remains version 4. Verification used temporary SQLite databases. Baseline backend suite passed 89 with seven opt-in tests skipped. Final backend suite passed 98 with seven skipped. The TypeScript/Vite production build succeeded. All four Edge Playwright tests passed, including historical question submission and source display. An independent FastAPI walkthrough retrieved SQLite on February 28 and MySQL on March 1, 2025 and found the dependent of the superseded version through the successor. Phase 4 used offline verification only. See README for commands and architecture for limitations.

Ask readability follow-up. The deterministic answer formatter reports dated facts and evidenced transitions. The Ask page displays a chronological timeline, confidence and source reliability. Full backend suite passed 101 tests with seven opt-in skips. The production build and all four Edge tests passed. A disposable mock API comparison for current, historical and history questions confirmed that all response fields except answer matched with the old sentence format substituted. No live provider was used.

Phase 4 natural-language interpretation. The previous parser recognized inline ISO dates only. The new interpreter resolves register names and English calendar periods before retrieval. Ask now submits one question and displays its interpretation. The exact February 2026 Orion question returned only Python 3.10 in a disposable mock API walkthrough with a March 1 upgrade to 3.12. The final complete suite passed 109 tests with seven opt-in skips, the production build passed, and all four Edge tests passed. Live Gemini was not exercised.

## Phase 5 · Knowledge graph and analytics
Implemented read-only graph, inspector and analytics routes, a lazy-loaded React Flow explorer, dashboard summaries, activity charts and shared presentation refinements. Added @xyflow/react 13.0.3. Final backend suite passed 112 tests with seven opt-in skips. Production build passed; Vite ignored the graph library use-client directive. All five Edge browser tests passed, including selecting a memory and reading its source excerpt. A separate disposable mock API walkthrough verified the February 28 SQLite / March 1 MySQL boundary, dependency impact across replacement, three memories and three ingestions. No Gemini calls, schema changes, production data edits, commit or push. Setup instructions and graph limits are in README and architecture.

## Phase 6 · Final evaluation and handoff
Executed 42 ordered mock scenarios covering five domains, seven decision actions, temporal/context retrieval, ambiguity, dependencies and citations. All 42 passed the declared scoring rules; the lexical baseline answered 28 correctly and cited all expected origins in 26. Four expected open disputes were detected with zero false positives or false negatives. The load fixture reached 189 memories. Per-request measurements, denominators and limitations are in backend/evaluation/results/SUMMARY.md and docs/EVALUATION.md. Verified the seven-submission demo independently. Full pytest passed 112 tests with seven opt-in skips, TypeScript/Vite build passed, and all five Edge workflows passed. Live Gemini was not exercised during Phase 6. The audit found a redundant active-memory scan during dependency linking and an ignore rule excluding this progress log; both were corrected. Verified local environment and development database paths are ignored, and the Git index is empty. No private data, commit, push or external submission was part of verification.

## Conversational memory integration
Chat is the default page. Schema 5 stores transcripts separately from knowledge. Dated same-source explicit updates pass the existing resolution checks at reliability 0.5. The final complete backend run passed 121 tests with seven live checks skipped; the production build and all six Edge workflows passed. The chat browser test submitted the configuration and upgrade, asked for the previous version, introduced a dispute and verified SUPERSEDES and CONTRADICTS in the graph. A separate mock HTTP walkthrough returned 3.10 historically, identified the competing 3.12 and 3.13 values and confirmed both edges. Populated v4 upgrade and cross-conversation retrieval passed. Tests used disposable databases. No live Gemini run, commit or push.

Unified chat follow-up. Confirmed the earlier regex-only turn router and canned general response bypassed Gemini for conversational messages. Added hosted whole-turn interpretation, verbatim user-span validation, grounded composition, recent dialogue, explicit provider failures and readable committed receipts. Added transcript rename and confirmed deletion while retaining knowledge. Browser verification exposed a CORS method mismatch, fixed for configured origins. Final backend suite passed 125 tests with seven opt-in checks skipped; production build and all six Edge workflows passed. Tests used temporary databases and simulated provider responses, with no live generation or quota consumption.
