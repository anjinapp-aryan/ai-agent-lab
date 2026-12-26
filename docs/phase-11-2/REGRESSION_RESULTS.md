# Regression results

Windows 11, Python 3.12.10, lab virtual environment, 2026-12-26. Runner: `phase-11-2/regression.py`, which is the Phase 11.1 runner with its own result folder.

**Final code, all offline tests, 5 parallel shards, 279 s: 1,596 passed, 0 failed, 0 errors, 25 skipped, 0 blocked.**

| Suite | Passed | Skipped |
|---|---|---|
| Phase 11.2 (new) | 221 | 0 |
| Phase 11.1 security | 254 | 0 |
| Batch 8 durable approval | 55 | 0 |
| Phase 7 AG-UI | 140 | 0 |
| Phase 3 without Batch 8 | 371 | 0 |
| Phase 1, 2 | 35, 237 | 12, 4 |
| Phase 6, 8 | 61, 64 | 3, 1 |
| Phase 9, 10, 11 | 22, 45, 72 | 0, 0, 4 |
| Custom, security | 7, 12 | 1, 0 |

- **Compared with Phase 11.1:** all 1,400 earlier tests are present with the same outcome. No new and no old failure.
- **Skipped:** the same 25 as in Phase 11.1. They need a live provider (18), a Phoenix server (3) or local models (4).
- **Changed test support:** `tests/phase_07/p7_support.py` passes the ledger to the service. No Phase 7 test was edited.
- **Order:** new unit and integration tests, protocol, streaming, memory, authorization and idempotency tests ran during development; Phase 7 with each change; the full run once at the end.
- **A serial full run was not repeated.** Phase 11.1 compared serial and sharded runs of the same suite.

Record: `phase-11-2/results/regression_final.json`. Logs: `.sim/p11_2/reg/final/` (git-excluded).

## Failures during development

| Failure | Cause |
|---|---|
| 7 of 186 in the first run of the new tests | the tests: an attack text equal to the start of the user's question, a labelled lookup result read as a status, and a cancel that came before the tool body started. Corrected; the rules they check were kept |
| state `unknown` for a moment between `executing` and `completed` (seen in the demo) | the service: it read the ledger and the record in the wrong order. Fixed, with a test |

## The unexplained Mem0 failure of Phase 11.1

In one earlier sharded run, bytes of a deleted embedding were still found after `VACUUM`. The probe was run ten more times, alone:

| Mode | Runs | Failures | Time per run |
|---|---|---|---|
| serial | 2 | 0 | 16 s |
| four at a time | 8 | 0 | 12 to 31 s |

It also passed in the full run. **Not reproduced and still not explained.** The probe imports nothing that this phase changed.

```
uv run python -u phase-11-2/regression.py --jobs 5 --name final
```
