# MemoryMesh

When two sources disagree, which claim should an assistant trust, for which environment, and at what date? MemoryMesh stores claims with evidence, confidence, scope and effective intervals. Its decision engine records whether new information creates a fact, corroborates one, replaces or modifies it, coexists with it, is rejected, or needs review. Conventional passage retrieval supplies candidates. MemoryMesh also tracks what happened to each assertion and cites the applicable versions in its answer.

```mermaid
flowchart LR
    UI[React and TypeScript] --> API[FastAPI]
    API --> Extract[Gemini or deterministic mock]
    Extract --> Decide[Ground and resolve claims]
    Decide --> DB[(SQLite via SQLAlchemy)]
    DB --> Retrieve[Temporal and context filters]
    Retrieve --> Answer[Answer with citations]
    DB --> Graph[Graph and analytics]
    Answer --> UI
    Graph --> UI
```

### Recruitment submission

The executed offline evaluation scored 42/42 on structured answer correctness and 42/42 on exact citations. The lexical baseline scored 28/42 and 26/42 respectively. These figures describe the deterministic fixture. The complete regression suite passed 112 tests, with seven live tests skipped. All five Edge tests and the frontend production build passed.

[Start the seven-passage demo](DEMO.md) · [Evaluation and baseline methodology](docs/EVALUATION.md) · [Machine-readable results](backend/evaluation/results/mock.json) · [Local API guide](docs/API.md)

Future evaluation should add independently labeled paraphrases, more disputed examples and a larger multi-user load test. Free Tier Gemini tests remain opt-in and separate from the offline benchmark.

MemoryMesh ingests natural-language passages into sourced, time-scoped memories. The ingestion service attaches corroborating evidence to duplicates and records overlapping different values for review. Structured manual entry continues to create independent records. The dashboard supports both workflows and semantic search.

Phase 2 is available in **Ingestion**. The default cloud provider is Google's Gemini Developer API for extraction, semantic classification and embeddings. The deterministic mock supports offline tests and demos. For supported demo sentences, hosted configuration, API examples and a PowerShell walkthrough, see the [ingestion guide](docs/INGESTION.md).

## Run on Windows 11

Use PowerShell with Python 3.11, Node.js 22.12 or newer on the 22.x or 24.x line, and npm. The Windows browser tests use Microsoft Edge. All paths below assume the project is in `D:\MemoryMesh`.

**Terminal 1 · API**

```powershell
Set-Location D:\MemoryMesh\backend
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
$env:AI_MODE = 'gemini'
$secret = Read-Host 'Gemini Free Tier project API key' -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On first startup the API creates `backend\data\memorymesh.db`. Existing Phase 1 databases upgrade in place in a transaction. To keep an independent backup, stop the server cleanly and copy the database before upgrading. On later runs, use the final command from the backend directory. The API exposes [interactive documentation](http://127.0.0.1:8000/docs) and a [database health check](http://127.0.0.1:8000/api/health).

**Terminal 2 · Dashboard**

```powershell
Set-Location D:\MemoryMesh\frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

Open the [dashboard](http://127.0.0.1:5173). Use **New memory**, enter a subject, attribute and value, and select **Add source**. Save the source, enter a confidence percentage, then select **Save memory**. Select the subject in the register to inspect its provenance and validity. A saved source can be reused across memories. The **Sources** view also accepts independent source entries.

## Configuration

| Setting | Meaning |
| --- | --- |
| `DATABASE_URL` | SQLite URL. Relative file paths resolve from the backend directory. |
| `CORS_ORIGINS` | Comma-separated browser origins. The default allows localhost and 127.0.0.1 on port 5173. |
| `VITE_API_BASE_URL` | Dashboard API base, including `/api`. Defaults to `http://127.0.0.1:8000/api`. Set in the frontend shell before starting Vite or building. |

Backend environment variables take precedence over `backend\.env`. Ingestion stores the original text locally. Use short citations or locators as references. The application targets a single trusted user on loopback. Gemini mode sends passages, classification inputs and embedding inputs to Google. See the [provider settings](docs/INGESTION.md#provider-settings).

## API

| Method | Route | Behavior |
| --- | --- | --- |
| GET | `/api/health` | Check API and database connectivity |
| POST | `/api/sources` | Save a title, kind and optional reference, returning 201 |
| GET | `/api/sources` | List source metadata, newest first |
| POST | `/api/memories` | Create one ACTIVE assertion with one or more existing sources, returning 201 |
| GET | `/api/memories` | List stored versions, newest first |
| GET | `/api/memories/{id}` | Read a memory by UUID, returning 404 if missing |
| POST | `/api/ingest` | Extract facts and return a transactional decision receipt |
| GET | `/api/ingestion/config` | Read provider mode and model metadata |
| GET | `/api/ingestion/history` | List submission summaries |
| POST | `/api/memories/search` | Rank compatible embeddings with optional subject and attribute filters |
| GET | `/api/memories/{id}/sources` | Read linked sources and their supporting excerpts |
| GET | `/api/conflicts` | List potential conflicts and their paired memory IDs |

For example, run these commands against the local development API to add an entry. Each invocation creates real records.

```powershell
$apiBase = 'http://127.0.0.1:8000/api'
$sourceBody = @{ title = 'Design meeting'; kind = 'Note'; reference = 'Agenda item 2' } | ConvertTo-Json
$source = Invoke-RestMethod -Method Post -Uri "$apiBase/sources" -ContentType 'application/json' -Body $sourceBody
$memoryBody = @{
    subject = 'MemoryMesh'
    attribute = 'database'
    value = 'SQLite'
    confidence = 0.95
    source_ids = @($source.id)
} | ConvertTo-Json
$memory = Invoke-RestMethod -Method Post -Uri "$apiBase/memories" -ContentType 'application/json' -Body $memoryBody
Invoke-RestMethod -Uri "$apiBase/memories/$($memory.id)"
```

The manual API accepts confidence in the range 0–1. The UI uses percentages. Supply manual timestamps with an offset or `Z`. Omitting `valid_from` in manual entry uses the current UTC time. Ingestion preserves a missing effective start as null. Omitting `valid_until` leaves the validity interval open. Invalid fields, intervals and source references return 422 with a description. Database availability errors return 503.

The cloud configuration uses `AI_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.1-flash-lite` and `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`. Use an unbilled Free Tier project key for both model calls. Eligibility and quotas depend on the Google project. See [provider configuration and the two real-provider smoke commands](docs/INGESTION.md#provider-settings).

## Verification

Google lists both default models for standard Free Tier use. Use an unbilled project key with available quota. MemoryMesh reports a quota failure as HTTP 429 and retries temporary service errors at most twice. The SQLite cache also reuses vectors across restarts when two historical memories have identical embedding inputs. [Google model pricing](https://ai.google.dev/gemini-api/docs/pricing/) · [PowerShell configuration and separate live tests](docs/INGESTION.md#provider-settings)

Run after installing both projects. The browser suite starts its own servers on ports 8101 and 5174 and uses a temporary database. Leave those ports free. Pytest also creates temporary databases.

```powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m pytest -q
Set-Location D:\MemoryMesh\frontend
npm.cmd run build
npm.cmd run test:e2e
```

For a manual persistence check, create a sourced memory, record its UUID, stop the API with Ctrl+C, then start it again using the same database URL. Refresh the dashboard, open the subject and compare its UUID, value and sources. Submit a different value for the same subject and attribute and check that both entries remain visible.

[Architecture and file responsibilities](docs/ARCHITECTURE.md) · [Verification results and limitations](PROGRESS.md) · [Contributor instructions](AGENTS.md)

## Phase 3 walkthrough

Open **Conflict Center** to review both claims and record a decision. Open **Memory details** in the register for version history. Startup applies schema version 4 automatically. Use the existing Windows setup commands above. To try the workflow with a disposable mock database, start these commands in separate PowerShell terminals.

~~~powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m tests.serve_browser
~~~

~~~powershell
Set-Location D:\MemoryMesh\frontend
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8101/api'
npm.cmd run dev -- --host 127.0.0.1 --port 5174
~~~

At http://127.0.0.1:5174 submit these passages with the same source and reliability 0.95.

| Passage | Expected decision |
| --- | --- |
| Server A uses SQLite in production from 2025-01-01. | CREATE |
| Server A migrated to MySQL in production from 2025-03-01. | REPLACE. The SQLite version ends on March 1. |
| Server A uses PostgreSQL. | DISPUTED. Context and effective start are unknown. |

If a reviewer confirms a separate deployment, select COEXIST and enter the evidence in the rationale. The audit now has four decisions. Manual review is a trusted local demo feature without authentication.

| API | Contract |
| --- | --- |
| GET /api/conflicts | Summary with resolved flag |
| GET /api/conflicts/{id} | Pair of claims with sources, reliability and evidence |
| POST /api/conflicts/{id}/resolve | Accepts action (COEXIST, REJECT, REPLACE) and rationale. Identical retries return the original event. Incompatible requests return 409. |
| GET /api/resolutions | Phase 3 events, latest first |
| GET /api/memories/{id}/history | Connected replacement and modification versions |
| GET /api/memories/{id}/relationships | Typed incoming and outgoing edges |
| POST /api/ingest | Each new decision includes resolution_action and affected_ids |
For a dated migration at default reliability, use the same source and name both endpoints, for example “Node Cedar migrated from Python 3.10 to Python 3.12 in production, effective March 1, 2026.” The predecessor must already match that environment and earlier version. An identical submission replays its original receipt.

### Reviewing a migration

Submit the observation and migration separately, select the same source, and set the effective date on each submission. Check **Valid from** on the returned fact. A migration can carry its old value as transition evidence. Inspect the register and version history to see the two stored versions. The API keeps effective time separate from submission time.

To preview repairs for existing records and run the opt-in hosted workflow, use PowerShell. The preview opens the selected database read-only. The hosted test uses a new disposable database and requires the configured Free Tier key.

~~~powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m app.reconcile --database data/memorymesh.db --subject 'Server Omega'
.\.venv\Scripts\python.exe -m app.reconcile --database data/memorymesh.db --subject 'Server Gamma'
$env:AI_MODE = 'gemini'
.\.venv\Scripts\python.exe -m pytest -q tests/test_gemini_live.py::test_live_transition_workflow --live-gemini
~~~
The ingestion form previews its submitted effective date. For a disputed transition, inspect the decision checks in Conflict Center. Unknown dates remain explicit.
Resubmitting the exact same observation with its missing effective date can fill the existing memory start. Both submission receipts remain available. After a restart, a matching saved Gemini extraction can supply the original claims when the submission date changes between unknown and known. A different known start, source or passage can identify a separate observation.

To start the already-configured checkout, use two PowerShell terminals. The backend loads its existing settings from `backend\.env`.

~~~powershell
Set-Location D:\MemoryMesh\backend
$env:AI_MODE = 'gemini'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

~~~powershell
Set-Location D:\MemoryMesh\frontend
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000/api'
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
~~~

## Phase 4 · Ask MemoryMesh

Use the two startup commands above. Open **Ask MemoryMesh**, enter the subject, context and time directly in your question. For a disposable demo, use the two Phase 3 walkthrough commands on ports 8101 and 5174. Ingest the two dated Server A database passages in that walkthrough at reliability 0.95. Ask “Which database?” for subject Server A and context production on February 28 and March 1, 2025. Expect SQLite then MySQL. Ask “Show the database history for Server A in production” to inspect both versions and their supersession edge.

~~~powershell
$body = @{question='Which database?'; subject='Server A'; context='production'; as_of='2025-02-28'} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8101/api/query' -ContentType 'application/json' -Body $body
~~~

A query with no matching evidence returns the following JSON in mock mode for a structured lookup.

~~~json
{"answer":"There isn’t enough evidence in the stored memories to answer this question.","memory_ids":[],"evidence":[],"warnings":[],"retrieval_mode":"structured","answer_mode":"deterministic","provider_mode":"mock","provider_status":"not_requested","relationships":[]}
~~~

Successful answers carry memory IDs, stored facts, confidence, status, effective bounds, linked sources and available excerpts with submission times and reliability. Manual records can lack passages or reliability. Search also accepts optional context and as_of. GET /api/memories/{id}/history follows replacement and modification links. POST /api/memories/{id}/dependencies accepts {"target_id":"<memory UUID>"} for an evidenced dependency. GET /api/memories/{id}/impact returns potentially affected memory IDs, including dependents of earlier versions.

Run the backend pytest, production build and Edge suite using the Verification commands above. Default tests use disposable databases and offline providers. In Gemini mode an ambiguous question can send the question and candidate fact fields to the configured provider.

Ask accepts questions such as “Which database did Server A use in production in February 2026?” The interpretation below the answer shows the recognized scope. Months and years include every intersecting known-start validity interval. An exact date uses midnight UTC, and last month uses the preceding UTC calendar month. Before excludes the named period and after begins at its exclusive end. Previously without a date prompts for clarification. Optional API fields still take precedence. Ambiguous property wording may use Gemini to select from stored attribute names; Python resolves dates and applies all filters.

## Phase 5 · Knowledge Graph and analytics

Start the existing API and dashboard with the Windows commands above. Overview displays counts, confidence, decision outcomes, recent ingestion days and changes. Refresh records to reload the statistics. Choose Knowledge Graph in the sidebar, select a view and use Refresh graph to apply filters. Drag nodes or pan the canvas, use the zoom and fit controls, or reset the layout.

For an isolated walkthrough, use the two disposable mock server commands in the Phase 3 walkthrough. Submit the two dated Server A passages there, then open Complete memory history, search for Server A and refresh. Select MySQL to inspect its sources, effective dates and replacement history. Compare the historical views on February 28 and March 1, 2025. Click an entity for its visible timeline or a source for the memories it supports.

GET /api/graph accepts mode=current|history|historical, as_of (UTC date), entity (substring), context (exact), status and limit (1–200 memories, default 80). GET /api/graph/memories/{id} returns local inspector details. GET /api/analytics returns whole-register counts and recent activity. Graph and analytics requests perform no inference.
