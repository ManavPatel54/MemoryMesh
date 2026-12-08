# MemoryMesh — Conflict-Aware and Temporal AI Memory Engine

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB) ![React](https://img.shields.io/badge/React-TypeScript-146658) ![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57)

An assistant that remembers both “the server uses SQLite” and “the server uses MySQL” needs to know whether the database changed, the statements describe different environments, or the sources disagree. MemoryMesh makes that decision explicit. It stores each claim with its source, context and effective dates, then retrieves the versions that answer the user’s question.

## Key Features

- **Conversational memory.** A single chat message can supply several facts and ask a question. Chat extracts durable user assertions, answers follow-ups, and displays memory decisions beneath the reply. Conversations persist across restarts; deleting a transcript preserves its long-term memories and evidence.
- **Semantic search and duplicate detection.** Model-compatible embeddings and cosine similarity find candidate memories. Equivalent values with matching scope can share a memory while retaining separate supporting observations.
- **Conflict resolution.** An explicit, dated change can replace a value or modify a configuration. Different contexts can coexist. Unresolved contradictions go to the Conflict Center with both claims available for review.
- **Temporal and context-aware Q&A.** Ask about current knowledge, a historical date, a period, or a particular environment. Answers include supporting passages, effective dates, confidence and dispute warnings.
- **Knowledge graph and dependency impact.** Explore entities, sources and memory versions. Follow a replacement or dependency edge to inspect which facts a change may affect.
- **Provenance and confidence.** Each ingested assertion links to its source passage. Confidence combines source reliability, evidence quality and corroboration; the dashboard summarizes memory statuses and decisions.

## System Architecture

```mermaid
flowchart TD
    UI["React interface: Chat, Ask, Ingestion, Graph and Overview"] --> API["FastAPI"]
    API --> Turn["Interpret chat turn with recent dialogue"]
    API -->|Source passage| Extract["Extract and ground user assertions"]
    Turn -->|User assertions| Extract
    Extract --> Resolve["Compare scope, values, dates and evidence"]
    DB[(SQLite)] -->|Candidate memories and cached vectors| Resolve
    Resolve -->|Versions, provenance, relationships and decisions| DB
    Turn -->|Question or follow-up| Retrieve["Filter by entity, context and effective time"]
    API -->|Direct question| Retrieve
    DB --> Retrieve
    Retrieve --> Reply["Compose answer with evidence and warnings"]
    Reply --> UI
    DB --> Views["Graph, inspector and analytics"]
    Views --> UI
```

Gemini handles hosted language and embedding tasks. Python applies the resolution and temporal rules. A deterministic mock provider supports offline demonstrations and regression tests. [Architecture](docs/ARCHITECTURE.md) · [API guide](docs/API.md)

## Technology Stack

| Layer | Implementation |
|---|---|
| Frontend | React, TypeScript, Vite, React Flow, React Markdown |
| Backend | Python 3.11, FastAPI, Pydantic, Uvicorn |
| Persistence | SQLite, SQLAlchemy, transactional schema migrations |
| Language model | Gemini Developer API via `google-genai`; template default `gemini-3.1-flash-lite` |
| Embeddings and search | Gemini embeddings; template default `gemini-embedding-001`, 768 dimensions; SQLite vector cache and Python cosine similarity |
| Testing and evaluation | Pytest, FastAPI TestClient, Playwright with Edge, deterministic mock provider |

## Installation and Setup

The commands below use Windows PowerShell. Install Git, Python 3.11 with the Windows launcher, and Node.js 22.12+ on the 22.x line or Node.js 24.x with npm. Browser tests also require Microsoft Edge.

**Clone and install** from the directory where you want the project:

```powershell
git clone https://github.com/ManavPatel54/MemortyMesh.git MemoryMesh
Set-Location MemoryMesh
py -3.11 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (!(Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
npm.cmd --prefix frontend ci
```

**Choose a provider** in `backend\.env` before starting the API:

| Mode | Settings | Use |
|---|---|---|
| Offline | `AI_MODE=mock` | Reproducible extraction, search and Q&A for supported English patterns. No API key needed. |
| Hosted | `AI_MODE=gemini` and `GEMINI_API_KEY` | Natural-language chat and hosted embeddings. Use a key from an explicitly selected Gemini Free Tier project with available quota. |

Keep the key in the ignored backend environment file or a shell environment variable. Shell variables take precedence. Hosted mode sends relevant text to Google. [Configuration template](backend/.env.example) · [Provider settings](docs/INGESTION.md)

**Start the application** in two terminals, each initially at the repository root:

```powershell
# Terminal 1
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

Open [Chat with MemoryMesh](http://127.0.0.1:5173) or the [interactive API documentation](http://127.0.0.1:8000/docs). The default database is `backend/data/memorymesh.db`.

## Application Workflow

1. **Capture.** Chat separates assertions from requests. Only user-authored passages enter extraction; assistant replies stay in the transcript. The Ingestion page also accepts passages with explicit source and reliability information.
2. **Resolve and persist.** Grounded facts are compared with stored candidates. The engine records the action, preserves source evidence, and links affected versions. A validated replacement closes the previous interval at the new version’s start.
3. **Retrieve and answer.** The query service interprets the subject, environment and date, then retrieves eligible versions. Chat uses the evidence and recent dialogue to compose a reply. The interface identifies local responses and provider failures.

## Demo and Usage

Select **mock mode**, start a new conversation, and use a fresh subject in an empty workspace. Send these messages in order:

| Message | Expected result |
|---|---|
| `Server Cobalt uses Python 3.10 in production from 2025-01-01.` | Creates the original sourced memory. |
| `Server Cobalt upgraded from Python 3.10 to Python 3.12 in production from 2025-03-01.` | Activates 3.12 and closes the 3.10 interval on March 1. |
| `Which Python version did Server Cobalt use in production in February 2025?` | Returns 3.10 with its supporting passage. |
| `Server Cobalt uses Python 3.13 in production.` | Flags a dispute with 3.12 and asks for clarification. |

Open **Knowledge Graph → Complete memory history** to inspect the replacement and contradiction edges. For a disposable workspace with seeded data and a guided presentation, follow the [demo walkthrough](DEMO.md).

## Evaluation and Benchmark Results

The saved offline run exercised the real API against temporary SQLite data: **42 synthetic submissions and questions**, producing **39 memories**. The baseline ranked the same available passages by keyword overlap.

| Scored task | MemoryMesh | Keyword baseline |
|---|---:|---:|
| Structured question answering | 42/42 | 28/42 |
| Exact supporting citations | 42/42 | 26/42 |
| Historical questions | 6/6 | 0/6 |
| Questions involving contradictions | 4/4 | 0/4 |

On this fixture, all 42 extraction and resolution decisions matched their expected outputs. Median in-process latency was **19.04 ms** for ingestion and **8.89 ms** for Q&A across 42 calls each. These measurements use mocked inference and exclude live Gemini latency. They characterize the authored scenarios and do not establish accuracy on unrestricted conversation. [Scoring methodology](docs/EVALUATION.md) · [Measured results and sample sizes](backend/evaluation/results/SUMMARY.md)

## Testing

Run from the repository root after installation. The default backend and browser suites use isolated databases and consume no Gemini quota.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.run
Pop-Location
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:e2e
```

## Project Structure

```text
backend/
  app/          API routes, schemas, persistence, providers and memory services
  tests/        API, migration, provider and memory-rule regression tests
  evaluation/   Synthetic scenarios, evaluator, baseline, demo seed and results
frontend/
  src/          Chat, ingestion, retrieval, conflict review, graph and dashboard
  tests/        Playwright browser workflows
docs/           Architecture, API, ingestion and evaluation guides
DEMO.md         Reproducible demonstration
```

## Limitations and Future Improvements

MemoryMesh targets one trusted local user and a small knowledge register. Historical answers use effective dates and the evidence available today; an unknown start cannot establish that a fact held on an earlier date. Confidence is a heuristic, and dependency impact identifies candidates for review. Future work includes independently labeled paraphrase tests, larger retrieval benchmarks, and authentication and isolation for shared deployments.

## Author

**Manav Kalavadiya** · [GitHub: ManavPatel54](https://github.com/ManavPatel54)

Developed for **SpectoV National Hackathon**.
