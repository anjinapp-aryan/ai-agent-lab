# Phase 7 — Test report

All runs offline: scripted models, no `--run-live`, no API quota, no external telemetry. Machine: Windows 11, Python 3.12, `uv`.

## 1. Counts

| Run | Command | Result |
|---|---|---|
| Baseline (before any Phase 7 test; `ag-ui-protocol`/`starlette` already installed) | `uv run pytest tests -q` | **778 passed, 20 skipped, 0 failed** (702 s) |
| Phase 7 only | `uv run pytest tests/phase_07 -q` | **140 passed** (~30 s; includes 9 subprocess trace tests) |
| Full offline run 1 | `uv run pytest tests -q` | 916 passed, 20 skipped, 0 failed (wall clock 4,295 s; the other runs took ~12 min, so the extra time was not test time. Cause not investigated, likely the host sleeping) |
| Full offline run 2 | same | **916 passed, 20 skipped, 0 failed** (733 s) |
| Full offline run 3, after the review edits (fail-closed authenticator, +2 tests, test cleanups) | same | **918 passed, 20 skipped, 0 failed** (730 s) |

918 = 778 + 140. The 20 skips are the pre-existing live and venv-dependent tests (unchanged). `4 warnings` are the pre-existing LangGraph deprecation notices.

## 2. Phase 7 tests by file

| File | Tests | Covers |
|---|---|---|
| `test_approval_attacks.py` | 78 | 24 mandatory scenarios × 2 frameworks, plus binding/record/state tampering, non-boolean `approved`, partial/duplicate entries, service principal, failing authenticator |
| `test_protocol_streaming.py` | 42 | protocol validity and ordering, state, streaming, disconnect/reconnect, cancel, concurrency, privacy |
| `test_trace_correlation.py` | 9 | Phase 6 correlation (subprocess, loopback collector) |
| `test_http_transport.py` | 7 | SSE framing, status codes, approval flow over HTTP |
| `test_upstream_reproduction.py` | 4 | the upstream `editedArgs` weakness and its refusal behind the gate |

## 3. Security attack matrix

24 of 24 scenarios hold on both frameworks; independent ledger empty or single-row as expected in every case. Per-scenario table: `PHASE_7_HITL_SECURITY_ANALYSIS.md` §4.

Rejection tests also assert the rejection left the approval usable (`still_usable`), so a rejection that silently consumed or revoked it fails.

### Mutation check (does the suite notice a weakened boundary?)

Each mutation was applied to `lab7/service.py` alone, `test_approval_attacks.py` was run with `-x`, then the file was restored (byte-identical diff verified):

| Mutation | Outcome |
|---|---|
| accept any resume payload keys | caught |
| resume need not cover all pending approvals | caught |
| skip the binding/record cross-check | caught |
| any authenticated principal may decide | caught |
| allow a run id to be reused | caught |
| accept a truthy non-boolean `approved` | caught |
| skip the thread-status check | caught |

7 of 7 caught. This does not mutate the Batch 8 gate; its own regression suite (Batch 8: 55 tests + legacy) passed unchanged in all full runs, and the upstream reproduction test shows the gate refusing changed arguments even when the service layer is bypassed.

## 4. Regression coverage (all inside the full runs)

Phase 1, 2, 3 (including Batch 5 recovery, Batch 8 durable approval 55 tests, Batch 8 legacy interrupt/resume, Batch 9 AgentDojo bridge tests that do not skip), Phase 4 dependency-security tests, Phase 5 concurrency and live-gate tests, Phase 6 observability and telemetry-security tests: unchanged and passing in runs 1, 2 and 3. Live tests were not run.

## 5. Failures found and fixed during the phase

| Found by | Defect | Fix |
|---|---|---|
| first smoke test | Pydantic AI approval refused its own legitimate call (`args_mismatch`): digest of raw `5` vs validated `5.0` | bind validated arguments (DR-7-4) |
| streaming test | LangGraph safe-tool loop never hit the iteration limit (budget reset per pause); stream ended at the event cap with no terminal event | per-turn round counter; terminal events always admitted past the cap |
| streaming test | a per-run stop flag was shared across the sequential streams of one turn (stopped the second stream early) | stop flag per stream |
| review | an authenticator that raised would surface as a server error | fails closed to 401 (+2 tests) |

## 6. Not tested

Real model behavior; live provider calls; multi-process servers and restart recovery through AG-UI; load and memory growth; browsers/frontends; the official `ag-ui-langgraph` adapter inside the lab environment (probed only in isolation); TLS and rate limiting.
