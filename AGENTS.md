# MemoryMesh development instructions

## Scope

Build a conflict-aware long-term AI memory engine over six approved phases. Read README.md, PROGRESS.md and docs/ARCHITECTURE.md before changing the project. Establish the current approved phase from the user's instructions. Implement only that phase. Ask for scope when the next phase has not been approved.

1. Project foundation and database architecture
2. Intelligent memory ingestion
3. Conflict detection and resolution
4. Temporal reasoning, dependency tracking and context-aware retrieval
5. Frontend and complete integration
6. Testing, benchmarking and submission

## Engineering

- Target Windows 11, Python 3.11, FastAPI, SQLAlchemy, SQLite, Pydantic and React with Vite and TypeScript. Design for 8 GB of RAM and a 4 GB GPU.
- Keep HTTP routing, validation, persistence and business rules modular. Reuse working code and keep changes proportional to the requested phase.
- Preserve historical memory versions, source links, confidence, context and validity intervals. Record evidence, action and rationale when a later phase introduces conflict resolution.
- Use the official google-genai SDK and one free-tier Gemini Developer API key for all real inference, including any future approved question answering. Keep the models configurable within verified free-tier options. Preserve the quota-error path and bounded retries. Exclude local inference runtimes, model downloads and GPU dependencies. Check exact duplicates and compatible cached vectors before requesting embeddings. Run automated workflows in deterministic mock mode and label the actual mode in responses and UI. Keep credentials outside source control. Minimize private source data in responses, logs, test fixtures and screenshots.
- Preserve Phase 2 submission fingerprints, original passages, decision receipts and per-source evidence. Use versioned transactional migrations and exercise upgrades with populated legacy data. Compare embeddings only within the same model identity and dimension.
- Reuse a stored vector only for the exact embedding input, model/representation identity and width. Keep separate memory records when validity differs. Run live generation and embedding checks separately using an explicitly selected Free Tier project.
- Keep unknown effective dates explicit. A similarity score supplies a candidate. Duplicate decisions also require matching scope and equivalent values. Phase 2 leaves potential conflicts open for a separately approved resolution phase.
- Use actual API data in the frontend. Report only measurements from benchmarks that were executed.

## Verification and handoff

- Add tests for new business rules and regressions. Isolate test databases from development data.
- Run relevant tests after every change and fix regressions before continuing. Run the full Pytest and Playwright suites and the frontend build before closing a phase.
- Perform manual verification through the public entry points. Record precisely what ran, what passed and anything blocked. Claim a passing result only after executing the check.
- Maintain README.md and PROGRESS.md. Record important decisions and file responsibilities in docs/ARCHITECTURE.md. Include exact Windows PowerShell commands, outstanding bugs and limitations.
- Close a phase only when the requested features work, tests pass, manual verification succeeds and documentation is current.
Phase 3 uses the policies in docs/ARCHITECTURE.md. Preserve append-only decisions, legacy receipts and half-open validity intervals. Exercise manual replay and stale review requests when changing resolution rules.
