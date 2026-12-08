# MemoryMesh architecture

The React dashboard calls one FastAPI process over JSON/HTTP. FastAPI validates requests with Pydantic and supplies a SQLAlchemy session to each handler. Services own database transactions. SQLite stores all records in a single file. This fits the local hardware budget and keeps the manual write path independent of inference.

## Storage model

| Table | Responsibility |
| --- | --- |
| entities | One UUID per trimmed, case-sensitive subject name. The unique name constraint supports atomic subject reuse. |
| memories | One assertion per UUID. The entity foreign key supplies the subject. Attribute and value are text. The row holds optional context, confidence, status, validity interval and creation/update timestamps. |
| sources | A source title, type and optional caller-supplied reference. The database stores citation metadata. |
| memory_sources | Many-to-many provenance. The composite primary key prevents attaching the same source to a memory twice. |
| conflicts | Directed existing/incoming memory IDs and a reason. |
| memory_relationships | Directed, typed edges between distinct memories. The endpoints and kind identify a unique edge. |
| resolution_events | Dated actions and rationale for a particular conflict. |

Each of the six domain records has a generated UUID and a creation timestamp. SQLite foreign keys are enabled on every connection. Subject/attribute and status indexes support memory lookups. A creation-time/UUID index supports deterministic list order. Foreign-key indexes and composite keys support traversal from either end of source links and relationships.

## Phase 1 manual write and read behavior

- A manual assertion references 1–50 distinct, existing source UUIDs. A single database transaction inserts or reuses the subject, checks provenance, creates the memory and writes its source links. A failed check rolls back the transaction, including a newly inserted subject.
- Creating a source is a separate operation. It remains available if the user cancels the memory form. Submitting a memory twice creates two distinct assertions. The API offers create and read operations.
- The server assigns ACTIVE to new memories. The database also supports SUPERSEDED, DISPUTED and REJECTED. Conflict, relationship and resolution tables reserve storage for later approved phases.
- A validity interval uses an inclusive start and an exclusive end. A known end must be strictly later than a known start. A null end is open-ended. API timestamps carry offsets, SQLite stores normalized UTC, and the API returns UTC. The browser displays local times. The dashboard counts stored status values independently of validity dates.
- Confidence is a number from zero through one. Pydantic validates payloads before writes. Database checks also enforce confidence and interval bounds. Validation responses identify fields and issues and omit raw input bodies.
- Lists load related entities and source IDs eagerly. Each dashboard refresh reads the health, memory and source endpoints. Health also refreshes every 30 seconds. Totals derive from returned records. “Linked sources” counts distinct sources referenced by at least one memory.

## File responsibilities

| Files | Responsibility |
| --- | --- |
| `backend/app/main.py`, `config.py`, `database.py` | Application factory and lifespan, CORS and error handling, environment settings, engine creation and request-scoped sessions |
| `backend/app/models/records.py` | SQLAlchemy mappings, UTC conversion, constraints, indexes and status enum |
| `backend/app/schemas/records.py` | Validated request contracts and explicit public response fields |
| `backend/app/services/records.py` | Atomic manual writes, source lookup and record reads |
| `backend/app/routers/api.py` | Six HTTP endpoints, response models and HTTP status mapping |
| Backend `__init__.py` files | Python package boundaries and public model exports |
| `backend/tests/conftest.py`, `test_api.py`, `serve_browser.py` | Temporary database fixtures, API/persistence tests and the disposable browser-test API |
| `backend/.env.example`, `requirements.txt` | Local settings template and pinned direct Python dependencies |
| `frontend/src/api.ts` | Typed records, bounded HTTP requests and error presentation |
| `frontend/src/App.tsx`, `Editor.tsx` | Dashboard, sources directory, connection state, memory details and creation dialogs |
| `frontend/src/Icons.tsx`, `styles.css` | UI icons and responsive layouts |
| `frontend/index.html`, `src/main.tsx`, `tsconfig.json` | Browser entry point, React mount and TypeScript configuration |
| `frontend/package.json`, `package-lock.json` | Run scripts and resolved dependencies. Rollup uses its official WebAssembly build because Windows Application Control on the verification machine blocked the native module. |
| `frontend/playwright.config.ts`, `tests/dashboard.spec.ts` | Isolated loopback servers, Edge browser workflow, mobile layout and failure recovery checks |
| `README.md`, `AGENTS.md`, `PROGRESS.md`, `.gitignore` | Runbook, phase constraints, verification record and exclusions for local settings, data and generated outputs |

The application factory opens the database and applies the versioned migration at startup. Tests inject settings directly or start a dedicated temporary service.

## Phase 2 ingestion

1. Resolve an existing source UUID or reuse the earliest source with exactly matching title, type and reference. Hash the original text, resolved source identity, reliability and UTC effective start. A matching receipt returns immediately. The same source referenced by ID or by its matching metadata produces the same fingerprint.
2. Extract outside the SQLite writer transaction. The Gemini SDK sends system instructions and a separately encoded untrusted passage to generate_content with a JSON response schema. One request extracts all claims. The provider caches up to 32 successful extractions in process. Pydantic validates the JSON envelope and each claim. The service checks the verbatim excerpt, subject, value, context and explicit dates against the passage. An explicit submission date can fill a missing start. The original claim remains attached to the evidence. An invalid response fails the request. Unsupported claims in a valid document generate warnings.
3. Acquire a SQLite write reservation and recheck the fingerprint. Evaluate exact duplicates, deterministic aliases and potential conflicts. Only newly created records need initial vectors. The SDK groups them into synchronous embedding requests of up to 64 records. The receipt, source links, evidence, confidence, vectors and disputes commit together. A provider failure rolls back the transaction. Concurrent callers can both perform extraction before the write reservation.
4. Search filters by entity and attribute before asking for a query embedding. It lazily indexes eligible older memories, then ranks compatible vectors with Python cosine. SQLite keys each vector by memory UUID, provider/model/representation identity and dimensions. The Gemini adapter also reuses up to 128 recent text vectors per provider instance, including query vectors. Cache hits need no model call. A change of model or width gives a different vector space. During ingestion, a slow remote embedding or classification request can hold the SQLite writer reservation.

### Duplicate and conflict decisions

- Canonical entity keys case-fold and collapse whitespace. An explicit server-name convention recognizes forms such as “Server A”, “SERVER-A” and “server_a”. Other punctuation and identifier differences remain significant. Attribute keys normalize separators and a small alias vocabulary. Source identities and original claim spellings are preserved.
- Compare ACTIVE and DISPUTED assertions for the same canonical subject and attribute. A duplicate requires identical normalized context and both validity bounds. Exact literal values match directly. Known equivalent value forms yield identical canonical embedding input and can be recognized directly. For description, responsibility, purpose and work arrangement, the highest-scoring candidate with matching scope and numeric tokens can be submitted to Gemini above the cosine threshold. The classifier must confirm mutual equivalence; uncertainty keeps the different assertion for review. Supported equivalences include Postgres/PostgreSQL, version-prefix formatting, named environments and duration units. Generic values retain case sensitivity. Version components retain their precision.
- Known different contexts and disjoint half-open intervals separate assertions. Missing context or a missing temporal bound leaves overlap possible. For overlapping different values, create the incoming memory as DISPUTED and record a reason and both UUIDs for each conflicting candidate. Existing statuses and historical versions remain accessible.
- Duplicate corroboration attaches a source link if needed and records the supporting excerpt. Every committed submission keeps its original decision snapshot. The snapshot includes the prior confidence when a duplicate changes a stored score.

### Confidence

The score is a heuristic without statistical calibration. It sums a base of 0.15, 0.40 × mean source reliability, 0.30 × mean evidence quality, and a corroboration bonus. A verified excerpt that spells out the attribute gets quality 1.0. Other grounded excerpts get 0.75. Within one cited origin, repeated observations contribute the highest reliability and evidence quality once. Unreferenced sources group by source UUID. Each additional distinct nonempty reference contributes 0.05, capped at 0.15. The endpoint returns these weighted components. Distinct references are a proxy for independence and the reliability rating is caller supplied.

### Storage upgrade

SQLite schema version 2 adds `ingestion_submissions`, `memory_evidence` and `memory_embeddings`. Phase 1 required a non-null start, so the migration copies every existing memory column into a replacement table with a nullable start. It retains UUIDs, recreates indexes and user-defined triggers, checks foreign keys and advances SQLite's user version in the same explicit transaction. A failure rolls back the changes. Existing links keep their original UUIDs. The manual API still defaults its start to the current time. Source excerpts and complete input passages reside in the local database, with full input omitted from history and conflict responses.

### Phase 2 file responsibilities

Schema version 3 indexes the SHA-256 digest of each canonical embedding input with its model identity and dimensions. The upgrade derives these digests from existing structured-v1 records in batches inside the migration transaction. It reads no vectors into an inference runtime and makes no cloud calls. Older, unrecognized representation formats retain their original vectors outside the digest index lookup. Different validity intervals can therefore retain separate memory IDs while sharing a compatible embedding result. Search also checks SQLite for an identical input before embedding a query. Other recent queries use the provider's bounded in-memory cache.

| Change | Files and responsibilities |
| --- | --- |
| Created · storage | `backend/app/migrations.py` upgrades SQLite. `models/ingestion.py` maps submissions, evidence and vectors. |
| Created · contracts and endpoints | `backend/app/schemas/ingestion.py` validates requests, facts and response shapes. `routers/ingestion.py` exposes ingestion, history, configuration, search, provenance and conflicts. |
| Created · providers | `backend/app/services/providers.py` defines the extraction/classification and embedding interfaces. `gemini.py` uses the official SDK, a fixed Developer API endpoint and separate caches. Generation and classification share a Pydantic-validated JSON generation method that can be reused by a future approved QA phase. `mock_ai.py` implements deterministic extraction and token hashing. |
| Created · decisions | `backend/app/services/normalization.py` canonicalizes comparison keys. `semantic.py` validates, caches and ranks vectors. `ingestion.py` grounds claims, computes confidence, compares assertions and owns the transaction. |
| Modified · backend integration | `backend/.env.example`, `app/config.py` configure the providers. `app/main.py` connects migrations, providers, routes and error handling. `app/models/records.py` and `app/schemas/records.py` support an unknown effective start. |
| Created and modified · frontend | New `frontend/src/Ingestion.tsx` contains submission, fact review, search and history. Existing `App.tsx`, `api.ts` and `styles.css` integrate navigation, unknown dates, request timeouts and layout. |
| Created · verification | `backend/tests/test_ingestion.py`, `backend/tests/test_migration.py` and `frontend/tests/ingestion.spec.ts` cover provider contracts, business rules, migration and browser behavior. |
| Created and modified · documentation | New `docs/INGESTION.md` supplies settings, API examples and the walkthrough. Updated `README.md`, `AGENTS.md`, `PROGRESS.md` and this architecture document describe the running system and handoff. |

## Phase 3 conflict decisions

The ingestion transaction acquires the SQLite writer lock, rechecks the fingerprint and compares normalized subject/attribute candidates. Effective intervals include their start and exclude their end. Unknown bounds remain open for overlap checks. Recorded time describes observation order.

| Priority | Rule |
| --- | --- |
| 1 | Reject an integer TCP/UDP port outside 0 through 65535. Keep its provenance. |
| 2 | Merge equivalent values at identical scope and interval. Descriptive candidates may use Gemini structured classification with grounded quotes at the configured similarity threshold. Classification failure leaves the pair uncertain. |
| 3 | Create an independent record for a new subject/attribute pair. |
| 4 | Allow distinct contexts, separate intervals, equal values with differing validity and known multivalued attributes (tag, skill, language_spoken). Unknown context can overlap a known context. |
| 5 | Automatically replace database/Python versions or modify a JSON configuration only on explicit dated change language, one matching active predecessor, matching known context, open ends, same source and incoming reliability at least 0.8 for a target-only update. A complete dated same-source transition naming both the stored predecessor and the incoming target can qualify at default reliability (0.5). The latter rule verifies the environment, effective day and both attribute-specific values against the passage. An open dispute blocks automatic supersession. Configuration patches copy unaffected fields recursively and record changes. |
| 6 | Mark other overlapping different values disputed and record a conflict for each competing pair. |

Confidence uses the Phase 2 heuristic above. Reliability is caller-supplied. Source continuity serves as an authority proxy. Corroboration and confidence remain review evidence. A late observation inside a matching historical version can inherit its established end and link to it with SUPPORTS.

The ingestion service owns the transaction, evidence and vector generation. services/resolution.py executes policy and maps decision_events. Automatic replacement closes the predecessor, marks it SUPERSEDED and activates the new version. Manual review can activate or reject a disputed claim. SUPERSEDES, MODIFIES, COEXISTS_WITH, CONTRADICTS and SUPPORTS edges retain their directions. Duplicate evidence attaches to the existing memory without a self-edge.

Schema 4 adds the decision table and update/delete protection. The migration retains legacy records and receipts. Earlier submissions have no fabricated decision events. routers/resolutions.py supplies review, history and audit APIs. ConflictCenter.tsx supplies conflict review and version display. The ingestion view displays the new action while continuing to understand legacy receipts.

### Transition extraction and legacy evidence

The Pydantic claim carries operation, previous_value, value, validity bounds and supporting excerpt. Gemini is instructed to emit one target claim per transition. The ingestion service grounds provider literals, retains the full validated extraction in the local submission JSON under _provider_facts, and sends normalized decisions to clients. Legacy fingerprints and receipts retain their existing replay behavior. Historical mentions are retained for inspection even when they produce no active record.

services/transitions.py interprets grounded direction, environment and product identity. A named product qualifies a generic version attribute. A bare ambiguous version stays generic. Candidate retrieval is scoped by entity. For unresolved property aliases with a grounded predecessor, a compatible embedding shortlist and a separate property equivalence check supply additional candidates. Direction, context, ordered effective dates, unique predecessor, same source and minimum reliability are independently checked before replacing. A new target may be created without a predecessor; no historical start is synthesized. Ambiguous overlapping transitions require review.

The Python logger app.services.transitions emits JSON records at DEBUG for validated extraction, normalization, candidate keys, overlap and final resolution. Sensitive literals are represented by hashes. Exact validated fields are available locally in submission evidence. The original HTTP response envelope is not archived. The read-only app.reconcile module prints candidate IDs, duplicate historical mentions, missing bounds and proposed actions. Applying a repair requires a separate approved operation.
Employer-scoped promotions recognize an at-clause grounded in the extracted employer context. The phase3.explicit_transition policy records the same boolean checks used to select the action, including date availability, strict temporal ordering, source continuity and reliability. The receipt and immutable event carry the checks.
A dated resubmission and undated observations may share one predecessor decision when their normalized values, known scope, sole source and exact single evidence passage match. Exactly one predecessor must have an effective start. The ordinary explicit-transition checks and open-dispute guard still apply. Replacement closes and links every validated predecessor in one transaction.
An exact same-source assertion may enrich the start of a single active observation with identical evidence, value, scope and end. The original receipt and both evidence links survive. The decision records the changed start and uses phase3.same_observation. Another known start or ambiguous history stays separate.

For Gemini assertions, a change between a missing and a supplied submission date can reuse the validated extraction across process restarts. Ingestion looks for exactly one opposite-date-presence receipt with the same original passage, source ID, reliability, mode and extraction model. It validates the saved assertion objects again, grounds them in the passage, and applies the incoming submission date before running the ordinary decision rules. Legacy receipts without usable extraction objects fall back to provider extraction. Fingerprints and stored historical receipts retain their original semantics.

The transition normalizer recognizes Java and Python product/version literals in language and runtime fields, including grounded deployment prefixes. It keeps unversioned language values separate. When a direct assertion begins with the acting subject, the normalizer can restore a literal “Server” prefix or a hexadecimal identifier containing a digit that the extractor omitted. The provider claim remains in the original evidence. Live workflow tests follow the target property and memory IDs because a promotion can also supply an independent employer assertion.

## Phase 4 retrieval and dependencies

services/temporal.py checks effective time using [start, end). A requested calendar day means midnight UTC. Current queries use the current UTC instant and may include undated active assertions. Historical queries require a known start and include superseded versions within their established interval. Disputes carry a warning. Rejected records are available in history. Submission and creation timestamps remain provenance, independent of validity.

services/questions.py applies scope before relevance ranking. Named subjects, attributes and recognized environments constrain eligibility. Explicit fields take precedence. Scoped answers read structured records directly. Ambiguous queries use existing model-specific persisted vectors and cosine similarity, token overlap, confidence and maximum recorded source reliability. An embedding error leaves keyword retrieval available. Gemini can select relevant IDs from up to 20 candidates; the server checks every ID and renders sentences from stored rows. Missing credentials, quota, timeouts, service errors and invalid selections use the provider adapter's bounded failure path. The response labels the actual retrieval and provider state. Source excerpts come from stored ingestion evidence.

services/dependencies.py writes DEPENDS_ON in the existing relationship table during ingestion for an explicit “A depends on B” excerpt when B has one compatible active fact. An explicit endpoint can select a target for an evidenced assertion. Database uniqueness, self-reference checks and visited IDs protect graph operations. Impact follows incoming dependency edges and checks predecessor versions. It reports review candidates without changing their status. There is no backfill or new schema version.

Limitations include English intent patterns, exact normalized subject/context filters, snapshot status labels and in-memory candidate scans intended for a small local register. History describes effective versions using present-day knowledge, not what the system knew at a past ingestion time. Dependency impact is conservative and does not compute historical impact at a requested time. Complex questions can require explicit filters. Manual entries can have sources without excerpts. Live Gemini answer selection has not been verified in this phase.

services/interpretation.py resolves query intent, register names, attributes, contexts and UTC calendar constraints before ranking. Calendar months and years use half-open overlap tests with known starts. Explicit API fields override inferred scope. Gemini may select an ambiguous property from an allowlist; period bounds and citation validation remain local. The Ask form sends only the question.

Phase 5 adds routers/explorer.py with three read-only projections. Namespaced UUIDs identify records. Entity ownership and source associations generate directed membership and provenance edges; stored conflict pairs and typed relationships provide inter-memory edges. Filtering uses the Phase 4 temporal predicate before the memory cap. Returned edges always have two visible endpoints. An inspector can show history or potential impact beyond the filtered graph. Analytics groups persisted statuses, submissions and decision events. Open conflicts lack a recorded review decision. The recent ingestion chart covers the last seven days with submissions. No schema migration or historical backfill is required.

Explorer.tsx lazy-loads React Flow, arranges nodes in three columns and loads inspector evidence on demand. Analytics.tsx refreshes when the overview register refreshes. Graph filters bound the visible neighborhood; dense graphs may need a narrower entity search. Node positions last for the current view. Historical views show effective validity with present-day evidence and review metadata.

## Phase 6 evaluation and demonstration
The evaluation package is outside the running application. evaluation/scenarios.json supplies ordered synthetic passages, source identities, eligibility labels, expected evidence and answer values. evaluation/run.py runs the real routes in a fresh temporary SQLite workspace, applies the lexical baseline to the same observation prefix, instruments the policy function and exports measurements to evaluation/results. evaluation/demo.py seeds a new temporary mock workspace each time and verifies its seven-step narrative before serving it. Dependency linking first checks whether any active dependency could concern the new records, then loads candidate targets only when needed. Neither runner selects a development database or reads a cloud credential for inference.

## Conversation orchestration
Schema 5 adds conversations and chat_messages under the existing transactional migration. User turns are saved before processing, assistant turns after processing. Action receipts reference ingestion submission IDs. The chat stores its own transcript separately from durable evidence. A conversation-scoped Chat message source permits source continuity across an upgrade. Chat reliability 0.5 is the existing default for an unverified user assertion. Mixed turns route individual exact user passages through validated intent segments. Only assertions enter the existing ingestion transaction. Questions reuse the existing filtered retrieval path; previous-version references follow stored supersession or modification edges. Assistant output never feeds extraction. Known credential patterns are rejected. Storage is local and intended for one trusted user. In Gemini mode a structured turn plan identifies verbatim spans of the current user message and proposes a retrieval question. The service checks the spans, processes durable assertions first, retrieves evidence and composes the response with the configured Gemini model. Up to twelve preceding messages supply conversational context. Only current user spans enter ingestion. Local responses and provider failures are labeled explicitly. Confirmed transcript deletion removes only conversation and message rows. Chat does not implement physical deletion. Review conflicting claims in Conflict Center. A provider failure may leave earlier successful assertions from the same multi-assertion turn committed; receipts identify them.
