# Local API guide

Run the backend and open http://127.0.0.1:8000/docs for executable contracts, validation rules and response schemas. Use http://127.0.0.1:8101/docs for the isolated demo. All application routes below use the /api prefix.

| Operation | Routes | Result |
|---|---|---|
| Health and mode | GET /health, /ingestion/config | SQLite availability and actual provider mode/model metadata |
| Sources | POST or GET /sources | Create or list citation sources |
| Manual memory | POST or GET /memories, GET /memories/{id} | Store or retrieve structured facts |
| Ingestion | POST /ingest, GET /ingestion/history | Validated claims, per-fact action, IDs, warnings, replay status |
| Search | POST /memories/search | Ranked compatible vectors and memory metadata |
| Provenance | GET /memories/{id}/sources | Linked sources, passages and reliability |
| Conflicts | GET /conflicts, GET /conflicts/{id}, POST /conflicts/{id}/resolve | Inspect claims or submit action and rationale; incompatible retry returns 409 |
| Versions and decisions | GET /memories/{id}/history, /memories/{id}/relationships, /resolutions | Time intervals, directed edges and audit events |
| Dependencies | POST /memories/{id}/dependencies, GET /memories/{id}/impact | Evidence-backed link or potentially affected IDs |
| Questions | POST /query | Natural-language answer, evidence, interpretation, warnings and provider availability |
| Graph | GET /graph, /graph/memories/{id} | Bounded graph and detailed inspector |
| Analytics | GET /analytics | Aggregate statuses, conflicts, outcomes and activity |

~~~powershell
$api='http://127.0.0.1:8101/api'
$body=@{question='Which database did Cedar use in production in February 2025?'} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$api/query" -ContentType 'application/json' -Body $body
Invoke-RestMethod "$api/graph?mode=historical&as_of=2025-03-01"
~~~

Missing or invalid fields return 422. Gemini generation failures can surface as 429, 502, 503 or 504. Retrieval can return a labeled deterministic fallback. Keep credentials server-side. The application assumes a single trusted loopback user. Source excerpts and graph inspector results can contain private text.
