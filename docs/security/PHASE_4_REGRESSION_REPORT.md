# Phase 4 regression report

Date: 2026-12-08. Evidence: `[V]` observed in this phase, `[I]` inferred from observations.

## 1. Result

- Final offline suite: **700 passed, 3 failed, 17 deselected**. The suite is not clean.
- The 3 failures are the same 3 that fail on the original dependency set.
- One upgrade-caused test change was made (section 5).
- One timing test is flaky. It was flaky before the upgrade and fails about 3.5 times more often after it (section 6).
- Batch 8 durable approval: 55/55. Batch 8 legacy: 39/39.
- Six new security tests: 6/6 in each of the three repetitions.

## 2. Environment and commands

Windows 11, Python 3.12.10, pytest 9.1.1, uv 0.12.15.

Every test run went through one wrapper, `offline.sh <label> <pytest targets>`, which runs:

```
MODEL_PROVIDER= MODEL_NAME= API_KEY= BASE_URL= APP_ENV=local LANGFUSE_PUBLIC_KEY= LANGFUSE_SECRET_KEY=
LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false PYTHONPATH=<guard> OFFLINE_GUARD_LOG=<log>
PYDANTIC_AI_NO_BANNER=1 PYTHONIOENCODING=utf-8
.venv/Scripts/python -u -m pytest -m "not live" -p no:cacheprovider -ra --durations=15 --junitxml=<label>.xml <targets>
```

Targets:

- Full suite (`baseline`, `after`, `final`): `tests`
- Repetitions (`repeat1`, `repeat2`, `repeat3`):

```
tests/security
tests/phase_02/test_batch2_failure_and_idempotency.py
tests/phase_02/test_batch3_authorization_and_output_security.py
tests/phase_02/test_batch4_concurrency.py
tests/phase_03/test_batch7_stepping.py
tests/phase_03/test_batch8_durable_approval.py
tests/phase_03/test_batch8_legacy_interrupt_resume.py
```

Logs, JUnit XML, scripts and span dumps are copied to `.sim/phase4-evidence/` (local only, excluded from git).

## 3. Runs

Exit codes were not captured by the wrapper loop, except for `repeat1-rerun`. The others are what pytest returns for the recorded summary `[I]`.

| Run | Dependencies | Passed | Failed | Errors | Deselected | Duration | Exit code |
|---|---|---|---|---|---|---|---|
| baseline | original | 694 | 3 | 0 | 17 | 633.87 s | 1 `[I]` |
| newtests-before | original | 5 | 1 (expected) | 0 | 0 | 5.68 s | 1 `[I]` |
| newtests-after | upgraded | 6 | 0 | 0 | 0 | 11.79 s | 0 `[I]` |
| after | upgraded | 699 | 4 | 0 | 17 | 618.77 s | 1 `[I]` |
| batch2 (after the one test change) | upgraded | 26 | 0 | 0 | 0 | 2.05 s | 0 `[I]` |
| repeat1 | upgraded | 269 | 0 | 4 | 2 | 3446.29 s | 1 `[I]` |
| repeat1-rerun (the 4 errored tests) | upgraded | 4 | 0 | 0 | 0 | 53.03 s | 0 `[V]` |
| repeat2 | upgraded | 273 | 0 | 0 | 2 | 521.10 s | 0 `[I]` |
| repeat3 | upgraded | 272 | 1 | 0 | 2 | 515.86 s | 1 `[I]` |
| final | upgraded | 700 | 3 | 0 | 17 | 637.24 s | 1 `[I]` |

No live test and no model call ran.

Per group:

| Group | baseline | after | repeat1 | repeat2 | repeat3 | final |
|---|---|---|---|---|---|---|
| Security tests | not present | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 |
| Batch 8 durable approval | 55/55 | 55/55 | 51/55, 4 errors, then 4/4 on rerun | 55/55 | 55/55 | 55/55 |
| Batch 8 legacy | 39/39 | 39/39 | 39/39 | 39/39 | 39/39 | 39/39 |
| Phase 2 Batch 4 | 43/43 | 43/43 | 43/43 | 43/43 | 42/43 | 43/43 |
| Batch 9 | 17/19 | 17/19 | not run | not run | not run | 17/19 |

## 4. Comparison with the baseline `[V]`

- Baseline: 697 tests. Final: 703.
- No test present in both runs changed outcome.
- Added: the 6 security tests.
- Renamed: one Batch 2 parameter id, `length-UnexpectedModelBehavior` to `length-OutputTokenLimitExceeded`.

## 5. Every failure, classified

| Failure | Where | Class | Cause |
|---|---|---|---|
| `test_batch5_recovery.py::test_the_phase1_application_level_run_returns_no_tool_calls_after_any_failed_run` | baseline, after, final | **Pre-existing** | Stale expectation: failed runs now keep partial tool calls. Not modified |
| `test_batch9_agentdojo.py::test_step_limit_stops_the_agent_after_side_effects_and_runresult_is_empty[langgraph]` | baseline, after, final | **Pre-existing** | Same. Not modified |
| Same test, `[pydantic-ai]` | baseline, after, final | **Pre-existing** | Same. Not modified |
| `test_batch2_natural_termination.py` `[length-UnexpectedModelBehavior]` | after | **Introduced by the upgrade**, resolved | Pydantic AI 2.74.0 raises the subclass `OutputTokenLimitExceeded`. The expected name was updated |
| `newtests-before`, file-shaped tool result | original dependencies | **Expected** | Shows GHSA-4cj4-hgwf-4hc4 on 2.62.0 |
| 4 Batch 8 errors | repeat1 | **Environmental** | The PC slept during the run (Windows power events: sleep 09:41, return from low power 10:31). A worker subprocess timeout became negative (`timed out after -2820.7 seconds`). All 4 passed on rerun |
| `test_batch4_concurrency.py::test_failure_does_not_cancel_sync_siblings_and_nothing_rolls_back` | repeat3 | **Pre-existing flake, more frequent after the upgrade**, unresolved | Section 6 |

## 6. The flaky concurrency test

Scenario: Pydantic AI `run_sync`, three sync tools in one batch, `tool_b` raises at once. The test expects both siblings to complete their side effects. In the failing run, `tool_c` recorded no start and no effect.

The same scenario was repeated against both dependency sets (the original set was rebuilt from the `9fde66a` lockfile in a temporary environment) `[V]`:

| Batch | 2.62.0: a sibling effect missing | 2.74.0: a sibling effect missing |
|---|---|---|
| 500 runs | 22 | 91 |
| 150 runs | 9 | 14 |
| 150 runs | 2 | 28 |
| 150 runs | 15 | 39 |
| **Total, 950 runs** | **48 (5.1%)** | **172 (18.1%)** |

- The race exists on both versions, so the upgrade did not introduce it.
- It is more frequent after the upgrade. The two sets differ in several packages, so the responsible package was not isolated.
- Likely mechanism `[I]`: a sibling that has not started when the failure propagates never starts.
- Consequence: the Phase 2 Batch 4 statement that a failure does not cancel sync siblings is not reliable for Pydantic AI `run_sync`. Do not depend on a sibling either running or not running.
- A green run of this test does not show that the race is gone.
- The test and the Phase 2 documents were not changed.

## 7. Other compatibility checks `[V]`

**Spans.** Six scripted scenarios (two frameworks, three cases), before and after. Same span names, parents, status, scopes, events and attribute keys. After masking ids and times, the only value difference is `"durable": null` in the Pydantic AI `model_request_parameters` tool definitions. LangGraph spans show no value difference.

**Request payloads.** Real provider clients on a mock transport:

| Capture | SHA-256 before and after |
|---|---|
| Both agents (tool call, invalid arguments, final answer) | identical, `57e46210…` |
| Pydantic AI, three model names | identical, `ba89c86a…` |

**Old approval pauses on new packages.** Pauses written on the original set were loaded on the upgraded set, both frameworks: expired record held, approved executed once, second resume found nothing pending, denied and unapproved wrote no ledger row, tampered state was rejected on signature. For the approved, denied and unapproved cases the approval record was re-issued so that it had not expired; the framework state was the old bytes.

## 8. Network evidence

- Each test process loaded a guard that refuses non-loopback `socket.connect`, `connect_ex` and `getaddrinfo` and logs each attempt.
- The guard's load markers exist for the runs; **no blocked-attempt log was written** by any test run or probe.
- A separate self-test confirmed that the guard blocks and logs a lookup.
- Limits: it is not an OS firewall. It does not cover non-Python processes, interpreters started without that `PYTHONPATH`, or Windows asyncio connections to a literal IP address.
- Outside the tests, the network was used for advisory queries and package downloads during the upgrade, and for one `git ls-remote` of `origin` during closure.

## 9. Not covered

- No live model behaviour.
- `uv sync` on another platform or Python version.
- Phoenix and Langfuse export.
