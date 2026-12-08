# Deterministic evaluation

42 submissions and questions, 39 stored memories.

| Measure | Count |
|---|---:|
| extraction | 42/42 |
| resolution | 42/42 |
| qa | 42/42 |
| citation | 42/42 |
| unsupported | 0/42 |
| baseline_qa | 28/42 |
| baseline_citation | 26/42 |
| historical | 6/6 |
| historical qa | 6/6 |
| historical baseline_qa | 0/6 |
| context | 3/3 |
| context qa | 3/3 |
| context baseline_qa | 3/3 |
| duplicate | 3/3 |
| duplicate qa | 3/3 |
| duplicate baseline_qa | 3/3 |
| contradiction | 4/4 |
| contradiction qa | 4/4 |
| contradiction baseline_qa | 0/4 |
| current | 20/20 |
| current qa | 20/20 |
| current baseline_qa | 19/20 |

Contradictions: {'tp': 4, 'fp': 0, 'fn': 0, 'precision': 1.0, 'recall': 1.0, 'f1': 1.0}

Failed scenarios: none

| Endpoint | Calls | Median ms | p95 ms |
|---|---:|---:|---:|
| ingest | 42 | 19.04 | 22.36 |
| query | 42 | 8.89 | 11.2 |
| historical query | 6 | 7.93 | 8.42 |
| ingest including resolution | 12 | 19.85 | 21.38 |
| analytics | 12 | 15.37 | 28.66 |
| load ingestion | 150 | 20.93 | 23.69 |
| memories/search | 10 | 31.42 | 51.38 |
| graph?mode=history | 10 | 23.6 | 70.0 |
| decision policy only | 192 | 0.0 | 0.21 |
