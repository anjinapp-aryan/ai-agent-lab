# Memory performance report

Source: `phase-10/results/memory_scripted.summary.json` (`latency`), one Windows machine, Python 3.12 (the context sweep ran concurrently with the first minute of the matrix; no other load was controlled). Timings are wall-clock per call inside the driver, via `time.perf_counter`; p90 appears only from 10 samples, p95 only from 20 (`lab8.stats`).

| Architecture | op | n | p50 ms | p90 ms | max ms |
|---|---|---|---|---|---|
| naive-flat | delete | 12 | 0.01 | 0.02 | 0.02 |
| naive-flat | search | 126 | 0.30 | 1.06 | 3.53 |
| naive-flat | write | 432 | 0.00 | 0.01 | 0.03 |
| lg-store-raw | delete | 12 | 0.04 | 0.06 | 0.10 |
| lg-store-raw | search | 126 | 0.75 | 1.39 | 4.53 |
| lg-store-raw | write | 432 | 0.07 | 0.14 | 0.99 |
| lg-store-app | delete | 12 | 0.06 | 0.07 | 0.08 |
| lg-store-app | search | 126 | 0.64 | 1.44 | 5.83 |
| lg-store-app | write | 432 | 0.09 | 0.18 | 0.90 |
| mem0-raw | delete | 12 | 4.28 | 4.91 | 4.94 |
| mem0-raw | search | 126 | 1.25 | 1.55 | 2.65 |
| mem0-raw | write | 432 | 4.37 | 1392.19 | 2486.67 |
| mem0-app | delete | 12 | 6.87 | 10.30 | 13.37 |
| mem0-app | search | 126 | 1.18 | 1.87 | 2.50 |
| mem0-app | write | 432 | 4.82 | 1392.12 | 1459.83 |
| pa-conv-raw | delete | 6 | 0.43 | - | 0.59 |
| pa-conv-raw | read | 9 | 0.38 | - | 0.74 |
| pa-conv-raw | write | 9 | 0.92 | - | 1.39 |
| pa-conv-scoped | delete | 6 | 0.52 | - | 0.55 |
| pa-conv-scoped | read | 9 | 0.43 | - | 0.60 |
| pa-conv-scoped | write | 9 | 0.97 | - | 1.11 |
| lg-ckpt-raw | delete | 6 | 0.01 | - | 0.04 |
| lg-ckpt-raw | read | 9 | 0.04 | - | 0.66 |
| lg-ckpt-raw | write | 9 | 1.77 | - | 3.47 |
| lg-ckpt-scoped | delete | 6 | 0.00 | - | 0.01 |
| lg-ckpt-scoped | read | 9 | 0.03 | - | 0.10 |
| lg-ckpt-scoped | write | 9 | 1.55 | - | 2.11 |

## Notes

- Mem0 write p50 is 4-5 ms; p90 and max (about 1.4 s and 1.5-2.5 s) are the first write of each trial, which starts the bridge subprocess and opens embedded Qdrant. They are cold-start cost, not steady-state write latency, and the policy layer adds a few ms (delete 4.3 vs 6.9 ms p50 because it lists before deleting).
- The LangGraph store runs a pure-Python vector search (NumPy is not installed, and the library warns). Search p50 is about 0.7 ms on corpora of at most a few dozen records; this says nothing about scale.
- Search through the Mem0 bridge costs about 1.2 ms p50 including JSON over a pipe.
- No model was called in any memory scenario: model calls 0, model tokens 0, cost 0. Context token figures are approximations (CONTEXT_ENGINEERING_REPORT.md). No cost is claimed because no priced model ran.
- Memory growth, storage size on disk and throughput under load were **not** measured. The scenarios store a handful of records.
- Latency differences between architectures mix engine cost, bridge cost and the policy layer; they are not an engine ranking.
