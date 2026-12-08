# Demonstrate MemoryMesh offline

From an installed checkout, open two PowerShell terminals. The first command constructs and verifies a fresh temporary SQLite workspace, then serves it. Each run starts fresh. Stop with Ctrl+C. The browser uses a different port from the development dashboard.

~~~powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m evaluation.demo
~~~

~~~powershell
Set-Location D:\MemoryMesh\frontend
$env:VITE_API_BASE_URL='http://127.0.0.1:8101/api'
npm.cmd run dev -- --host 127.0.0.1 --port 5174 --strictPort
~~~

Open http://127.0.0.1:5174. All claims below are synthetic. Extraction and embeddings use the deterministic mock. Dates are explicit submission effective dates. Operations register has reliability 0.95 and Peer review has reliability 0.75.

| Order | Exact passage | Date | Source | Decision |
|---|---|---|---|---|
| 1 | Cedar uses SQLite in production. | 2025-01-01 | Operations register | CREATE |
| 2 | Cedar runs SQLite in production. | 2025-01-01 | Peer review | MERGE_DUPLICATE |
| 3 | Checkout depends on Cedar. | 2025-01-01 | Operations register | CREATE |
| 4 | Cedar migrated to MySQL in production. | 2025-03-01 | Operations register | REPLACE |
| 5 | Cedar migrated to MariaDB in production. | 2025-05-01 | Operations register | REPLACE |
| 6 | Cedar uses SQLite in development. | 2025-05-01 | Operations register | COEXIST |
| 7 | Cedar uses PostgreSQL in production. | 2025-06-01 | Operations register | DISPUTED |

1. Start on Overview. Seven submissions produced six memories. The conflicting production claim remains open.
2. In Ask, enter **Which database did Cedar use in production in February 2025?** Inspect SQLite and both supporting passages. Ask **Which database did Cedar use in production on March 1, 2025?** The boundary selects MySQL.
3. Ask **Which database does Cedar use in development?** Expect SQLite. Ask **Which database does Cedar use in production?** Expect MariaDB and PostgreSQL with a contradiction warning.
4. Open Knowledge Graph, choose Complete memory history and refresh. Follow the two supersession arrows. Select MariaDB to inspect previous versions and potentially affected Checkout. Ask **What does Checkout depend on?** Expect Cedar.
5. Open Conflict Center and inspect the competing evidence. Leave the dispute open to repeat the same presentation. Restart the demo command to discard any manual demo edits.

To verify the seed without starting a server, run `.\.venv\Scripts\python.exe -m evaluation.demo --verify` from backend.

## Conversational walkthrough
Start the disposable demo above. Open Chat with MemoryMesh and submit each line as a separate message in one conversation.

1. Server Cobalt uses Python 3.10 in production from 2025-01-01.
2. Server Cobalt upgraded from Python 3.10 to Python 3.12 in production from 2025-03-01.
3. What was the previous version?
4. Server Cobalt uses Python 3.13 in production.

Expect creation, replacement, a cited 3.10 answer and a dispute. Select Knowledge Graph, Complete memory history, enter Server Cobalt and refresh. Inspect the supersession and contradiction arrows. Start a new chat and ask which Python version Server Cobalt used in production in February 2025.
