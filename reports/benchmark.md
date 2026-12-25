# Live-path benchmark

Measured 2026-12-26 01:13 IST on Windows-11-10.0.22631-SP0, Python 3.12.3, 8 logical CPUs. Synthetic input.

Internal time only: queued -> parsed -> decided -> simulated order. Source, network and AI time are excluded.
**These are laptop numbers. A free 0.1-CPU host will be slower; rerun this there before quoting it.**

## steady

47457 events at 30521/s, 72% of one core, max queue depth 20, dropped news 0, dropped quotes 0, stale 129, duplicates 378, errors 0

| Stage | p50 ms | p95 ms | p99 ms | n |
|---|---|---|---|---|
| queue | 0.207 | 1.069 | 1.725 | 1950 |
| parse | 0.127 | 0.243 | 0.306 | 1950 |
| decide | 0.058 | 0.117 | 0.135 | 1950 |
| order | 0.023 | 0.068 | 0.084 | 1950 |
| total | 0.464 | 1.356 | 2.032 | 1950 |

## overload (bursts bigger than the queue)

47457 events at 34306/s, 93% of one core, max queue depth 500, dropped news 655, dropped quotes 12801, stale 93, duplicates 277, errors 0

| Stage | p50 ms | p95 ms | p99 ms | n |
|---|---|---|---|---|
| queue | 9.69 | 19.233 | 23.05 | 1432 |
| parse | 0.206 | 0.274 | 0.348 | 1432 |
| decide | 0.096 | 0.123 | 0.143 | 1432 |
| order | 0.03 | 0.074 | 0.092 | 1432 |
| total | 10.007 | 19.58 | 23.456 | 1432 |

Peak process memory, including the benchmark's own fixtures: 61 MB.
Target p50 < 100 ms and p99 < 250 ms (steady): **met** on this machine.