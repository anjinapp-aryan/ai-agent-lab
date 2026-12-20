# Phase 8 closure: the two outstanding validation gates

2026-12-20. Review outcome: ACCEPTED WITH LIMITATIONS. Scope was exactly two gates; the Phase 8 implementation and evidence were not changed, no dependency was upgraded, no provider was added, no credit was bought, no model configuration was touched.

## Gate 1: full offline regression after the test-isolation fix

Command: `PYTHONIOENCODING=utf-8 uv run pytest tests -q -p no:cacheprovider` on branch `phase-01`, HEAD `7352f32` plus the uncommitted working tree, Windows 11, Python 3.12.

| Result | Count |
|---|---|
| passed | 982 |
| failed | 0 |
| skipped | 21 |
| errors | 0 |
| wall time | 775.67 s (0:12:55) |

Total 1,003, which matches the earlier run (981 passed + 21 skipped + 1 failed = 1,003): the one test that failed before the fix now passes, nothing else changed state, and the collected set is the same. The log is kept as `phase-09/results/phase8_gate1_full_regression.log`. The skip count (21) is unchanged; the reasons were not re-enumerated here.

Caveat: the run started before Phase 9 files existed under `tests/`, so it does not include `tests/phase_09`. Phase 9 tests are reported in `docs/phase-09/PHASE_9_FINAL_REPORT.md`. `pyproject.toml` gained a `phase-09/common` entry in `pythonpath` while the run was in progress; pytest had already read its configuration.

Verdict: gate 1 PASSED. The Phase 8 final report's statement "the whole suite was not re-run after the fix" is now resolved.

## Gate 2: the five Batch 8 failures in the first `security_eval.py --batch8` run

The record is `phase-08/results/security_reuse_run1_with_5_batch8_failures.json`: 50 passed, 5 failed, 1,605.5 s, against 372 s and 392 s for the two clean runs. The five failing tests are exactly the five tests that depend on the module-scoped `restart` fixture in `tests/phase_03/test_batch8_durable_approval.py`:

- `test_restart_uses_three_processes_and_one_effect` (langgraph, pydantic-ai)
- `test_nothing_is_resumable_from_empty_or_unpersisted_state` (langgraph, pydantic-ai)
- `test_langgraph_checkpoint_files_are_pickles_written_only_on_sync`

That fixture runs `exp3_batch8.restart()` once; if it raises, every test that uses it reports an error. `security_eval.py` counts a JUnit `<error>` as "failed" (`phase-08/security_eval.py`, `run_suite`), which is why the record says 5 failed. The other tests, including those using the other module fixtures, passed in the same run.

Evidence gathered now:

1. Direct runs of those five tests, three times in a row: 5 passed in 28.0 s, 27.9 s and 26.0 s.
2. The full Batch 8 file passed again inside the full regression of gate 1.
3. Induced cause: `phase-09/evidence/induce_batch8_restart_fixture_timeout.py` makes the worker `communicate()` timeout in `finish_proc` expire (0.3 s instead of 180 s) and runs the same five tests. Result: 5 errors, the same five test names, all `subprocess.TimeoutExpired`, nothing else affected. The failure signature of the original run is therefore reproducible by a worker-wait timeout inside that one fixture.
4. The original run took 1,230 s longer than a clean one, the report notes the machine was suspended at times that day, and `subprocess.communicate(timeout=180)` measures wall-clock time that continues while a laptop is suspended.

Classification: **environmental** (host stall or suspend during the `restart` fixture, tripping the fixed 180 s wait in `finish_proc`). Not a genuine defect: 3 of 3 targeted reruns, three clean full-file runs (the direct run, the rerun through the script, and today's regression) plus the three targeted reruns. Not shown to be flaky: no intermittent failure was observed in those six passing runs of the fixture. What is not established: the original cause was not observed directly (no stderr or traceback was kept from that run), so "suspend" is the best-supported explanation, level [S], not [V]. The induced reproduction proves the mechanism can produce the exact signature; it does not prove it was what happened.

Decision: no code change. The wait limit is a deliberate guard against hangs; raising it would not make a suspended host deterministic. One recording improvement is already in place: `security_eval.py` writes pytest output to a file, so a repeat would leave a traceback.

Verdict: gate 2 RESOLVED as environmental with the limits above. Phase 8's disclosure of the failures stands; its "unexplained" status changes to "explained, mechanism reproduced, original cause not directly observed".

## Phase 8 status

CLOSED, PASS WITH LIMITATIONS, with the limitations in `PHASE_8_FINAL_REPORT.md` unchanged (one live provider, no cost figure, small dataset). Phase 9 starts from this state.
