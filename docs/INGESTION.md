# Intelligent ingestion

Open **Ingestion** in the dashboard after starting both services using the [Windows run commands](../README.md#run-on-windows-11). The mode badge comes from the API. In mock mode, try “Server A uses Python 3.10 in production.” Enter a source title, choose its type, and optionally supply a reference, a reliability rating and an effective date. Submit the passage, review the fact cards and expand the confidence breakdown. Use the search form to retrieve candidates and inspect their sources. History lists recent submissions and their original provider mode.

## Provider settings

Set these in `backend\.env` or in the PowerShell session that starts Uvicorn. Restart the API after changing settings.

| Variable | Default | Purpose |
| --- | --- | --- |
| AI_MODE | gemini | Use the Gemini Developer API. Set to `mock` for deterministic offline demonstrations. |
| AI_PROVIDER, EMBEDDING_PROVIDER | gemini | Gemini is the cloud provider for both operations. |
| GEMINI_API_KEY | empty | One server-side key from a Gemini Developer API **Free Tier** project for generation and embeddings. |
| GEMINI_MODEL | gemini-3.1-flash-lite | Extraction and classification model. The supported alternative is `gemini-3.5-flash-lite`. |
| GEMINI_EMBEDDING_MODEL | gemini-embedding-001 | Text vector model. An explicitly selected `gemini-embedding-2` uses its own cache namespace. |
| EMBEDDING_DIMENSIONS | 768 | Requested and validated Gemini vector width (128–3072). Offline fixtures use 128. |
| AI_TIMEOUT_SECONDS | 30 | Per-attempt HTTP timeout in seconds, up to 120. |
| SEARCH_SIMILARITY_THRESHOLD | 0.2 | Default minimum search cosine. |
| DUPLICATE_SIMILARITY_THRESHOLD | 0.8 | Minimum cosine for sending a matching-scope descriptive candidate to the classifier. |

Google lists free standard inference for the configured defaults. Select a key from a project shown as **Free Tier** in AI Studio and confirm that both models have quota. The application cannot determine a project's billing tier from its API key. A billing-enabled key can incur charges. MemoryMesh pins the Developer API endpoint and uses the configured model for every attempt. It returns HTTP 429 when Google reports exhausted quota. Check the current [model pricing](https://ai.google.dev/gemini-api/docs/pricing) and [project rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).

**Windows PowerShell · Gemini backend**

```powershell
Set-Location D:\MemoryMesh\backend
if (!(Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
$env:AI_MODE = 'gemini'
$env:AI_PROVIDER = 'gemini'
$env:EMBEDDING_PROVIDER = 'gemini'
$env:GEMINI_MODEL = 'gemini-3.1-flash-lite'
$env:GEMINI_EMBEDDING_MODEL = 'gemini-embedding-001'
$secret = Read-Host 'Gemini Free Tier project API key' -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Follow the [frontend commands](../README.md#run-on-windows-11) in a second terminal. Close the backend shell after stopping Uvicorn to discard the environment key. For an offline demo set `$env:AI_MODE = 'mock'` before starting the backend. Gemini receives submitted passages, relevant descriptive values for classification, search queries and structured text for embedding. Plan source selection accordingly.

**Windows PowerShell · verification**

```powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m pytest -q -rs
Set-Location D:\MemoryMesh\frontend
npm.cmd run build
npm.cmd run test:e2e
```

To exercise the live endpoints, use the configured backend shell above after stopping Uvicorn. Each command consumes real project quota using synthetic input. Ordinary suite runs skip these two checks, even with a key present.

```powershell
Set-Location D:\MemoryMesh\backend
.\.venv\Scripts\python.exe -m pytest --live-gemini tests/test_gemini_live.py::test_live_generation -q
.\.venv\Scripts\python.exe -m pytest --live-gemini tests/test_gemini_live.py::test_live_embedding -q
```

**Existing Phase 2 configurations.** Set the new variables even if an older `.env` already exists. Legacy `AI_MODE=hosted` selects Gemini and requires a Gemini key; legacy OpenAI credentials and base URLs are unused. Old receipts retain their recorded mode. Old vectors remain in SQLite under their original model identities.

## API contract

| Method and path | Input | Output |
| --- | --- | --- |
| POST `/api/ingest` | Original `text`, exactly one of `source` or `source_id`, optional `reliability` and `effective_from` | A receipt with per-fact evidence, confidence factors and explanations, created/duplicate memory UUIDs, new conflict UUIDs, warnings, provider identity, processing time and replay flag |
| GET `/api/ingestion/history?limit=50` | Optional limit 1–200 | Newest submissions first, with source title, timestamp, mode, fact/conflict counts and warnings |
| POST `/api/memories/search` | `query`, optional `subject`, `attribute`, `limit` (1–100), `min_similarity` (0–1) | Ranked memory records with cosine scores, embedding identity and dimensions |
| GET `/api/memories/{id}/sources` | Memory UUID | Source metadata and evidence excerpts with submission IDs, timestamps and source reliabilities |
| GET `/api/conflicts` | None | Conflict UUIDs, existing/incoming memory UUIDs, reasons and creation times |
| GET `/api/ingestion/config` | None | Active extraction mode, extraction model, embedding identity and dimensions |

**Request example**

```json
{
  "text": "Server A uses Python 3.10 in production.",
  "source": {"title": "Deployment log", "kind": "Note", "reference": "Deploy 17"}
}
```

**Response excerpt from the verified mock walkthrough.** The original passage had no effective date. An identical replay returned the same submission and memory UUIDs.

```json
{
  "provider_mode": "mock",
  "extraction_model": "mock-rules-v1",
  "embedding_model": "mock:token-hash-v1:structured-v1",
  "submission_id": "4bcacaf2-0240-45cd-9da0-417b70666283",
  "created_memories": ["6455c84d-2481-46e0-92ea-f22baeac5564"],
  "duplicate_memories": [],
  "potential_conflicts": [],
  "warnings": [],
  "replayed": true
}
```

The returned fact had subject `Server A`, attribute `python_version`, value `3.10`, context `production`, two null validity bounds and the input sentence as evidence. Its heuristic score was 0.575. The full receipt includes the source UUID, prior confidence on duplicates, factor contributions, decision explanation and `processing_ms`. A replay carries the original decision and processing time.

**PowerShell walkthrough**

These commands write demonstration entries to the API you select. Use a separate SQLite file for a disposable demonstration.

```powershell
$apiBase = 'http://127.0.0.1:8000/api'
function Send-MeshPost($route, $payload) {
    Invoke-RestMethod -Method Post -Uri "$apiBase/$route" -ContentType 'application/json' -Body ($payload | ConvertTo-Json -Depth 6)
}
$claim = @{
    text = 'Server A uses Python 3.10 in production.'
    source = @{ title = 'Deployment log'; kind = 'Note'; reference = 'Deploy 17' }
}
$receipt = Send-MeshPost 'ingest' $claim
$receipt | ConvertTo-Json -Depth 6
(Send-MeshPost 'ingest' $claim).replayed
Send-MeshPost 'ingest' @{
    text = 'The Python version on Server A is 3.10 in production.'
    source = @{ title = 'Review'; kind = 'Document'; reference = 'Review 4' }
}
Send-MeshPost 'ingest' @{
    text = 'Server A uses Python 3.11 in production.'
    source = @{ title = 'Change report'; kind = 'Document'; reference = 'Change 5' }
}
$memoryId = $receipt.extracted_facts[0].memory_id
Invoke-RestMethod "$apiBase/memories/$memoryId/sources" | ConvertTo-Json -Depth 5
Send-MeshPost 'memories/search' @{ query = 'Python'; subject = 'SERVER-A'; attribute = 'Python version' }
Invoke-RestMethod "$apiBase/ingestion/history"
Invoke-RestMethod "$apiBase/conflicts"
```

In the isolated walkthrough, the paraphrase attached a second source to the original memory. The changed version created a DISPUTED memory and one conflict. After restarting Uvicorn, the filtered search returned both `3.10 / ACTIVE` and `3.11 / DISPUTED` with equal cosine scores for the query “Python”.

## Validation and errors

- Input supports up to 16,000 characters and 32 extracted claims. Subject, attribute, value and a verbatim supporting excerpt are required. Missing effective dates and context remain null. An explicitly supplied submission date fills a missing start. Periods use an exclusive end.
- Invalid requests and unknown source IDs return 422. A missing memory returns 404. An unsupported mock passage or an ungrounded fact yields an explicit warning. A valid submission with zero accepted facts still has a history entry.
- Provider authentication, malformed output and incompatible embeddings return 502. Unavailable providers, missing hosted credentials and unavailable storage return 503. A provider timeout returns 504. Temporary network and server failures get at most three attempts with short backoff. A rate limit or exhausted quota returns 429 immediately. The API omits raw provider bodies and keys from errors.
- Malformed extraction documents or embedding failures abort the submission. Valid documents can contain individually ungrounded claims, which are skipped with warnings. The remaining accepted facts commit together.

See [architecture and scoring](ARCHITECTURE.md#phase-2-ingestion) and [verification and limitations](../PROGRESS.md).
