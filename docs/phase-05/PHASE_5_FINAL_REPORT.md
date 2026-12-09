# Phase 5 final report: test reliability, concurrency hardening, documentation cleanup

Date: 2026-12-09. Windows 11 (10.0.26300), Python 3.12.10, pytest 9.1.1, 20 logical CPUs, pydantic-ai-slim 2.74.0, langgraph 1.2.18, anyio 4.15.1. Evidence is `[V]` observed unless marked.

## 1. Executive summary

**Verdict: PASS WITH LIMITATIONS.** All acceptance criteria are met. The verdict is not COMPLETE because some concurrency tests still depend on timing margins (section 3) and nothing was checked against a live model.

Fixed:

- 3 stale tests now assert the partial-trajectory contract: exact calls, order, ids and statuses.
- The flaky sibling test: root cause found (a real framework race, with a test that asserted one side of it) and replaced by event-ordered tests.
- A real defect from commit `0078818`: a failed LangGraph run could return the text beside an unanswered tool call as `final_text`.
- A scorer defect: a `requested` `divide` call was scored as a completed one.
- Live tests are now opt-in (`--run-live`). Before, plain `pytest` used API quota when a provider was configured.
- A Batch 9 experiment check that passed without looking at what it claimed.
- Two tests that left `SYSTEM_INSTRUCTIONS` changed for later tests.
- Outdated documentation.

Unresolved: see section 7.

## 2. Test results

| Run | Passed | Failed | Not run | Duration | Exit |
|---|---|---|---|---|---|
| Phase 4 final (before) | 700 | 3 | 17 live deselected | 637 s | 1 `[I]` in that report |
| Phase 5 full run 1 | 717 | 0 | 17 live skipped | 608.5 s | 0 |
| Phase 5 full run 2 | 717 | 0 | 17 live skipped | 612.5 s | 0 |

Test count 703 to 717: +6 gate tests, +2 `final_text` tests, +2 scorer tests, +3 (one Batch 5 test became 4 cases), +1 net in Batch 4 (one test replaced by three, one wall-clock test removed).

Full-run command (Git Bash, repo root), twice:

```
MODEL_PROVIDER= MODEL_NAME= API_KEY= BASE_URL= LANGFUSE_PUBLIC_KEY= LANGFUSE_SECRET_KEY= LANGSMITH_TRACING=false \
PYDANTIC_AI_NO_BANNER=1 PYTHONIOENCODING=utf-8 \
.venv/Scripts/python -u -m pytest tests -p no:cacheprovider -q -rfEs --durations=10 --junitxml=full<N>.xml
```

Targeted groups, from the full-run JUnit files (same in both runs):

| Group | Result |
|---|---|
| Batch 5 recovery | 51/51 |
| Batch 9 AgentDojo | 19/19 |
| Batch 8 durable approval | 55/55 |
| Batch 8 legacy interrupt/resume | 39/39 |
| Phase 2 Batch 4 concurrency | 44/44 |
| Dependency security | 6/6 |
| New live-gate tests | 6/6 |
| New `final_text` tests | 2/2 |

Other runs:

| Command | Result |
|---|---|
| `pytest tests/phase_01 <Phase 2 batches 3, 4, 5> <Phase 3 batch 5, 9> -q` (before the full runs) | 245 passed, 16 skipped, exit 0 |
| `pytest tests -m live -rs` without `--run-live`, provider variables blank | 17 skipped by the gate, exit 0 |
| `pytest tests/security -q` alone | 12 passed, exit 0 |
| `python -u phase-03/exp3_batch9.py security` | 13 checks ok, 0 failed, exit 0. The stored `batch9.json` was restored afterwards |

### Concurrency repetitions

Isolated pytest processes, `-k sync_failure` (the LangGraph test and both Pydantic AI cases; 3 tests per run):

| Concurrent processes | Runs | Passed | Failed | Per-run duration | Wall |
|---|---|---|---|---|---|
| 1 | 50 | 50 | 0 | 5.6-6.0 s | 286.5 s |
| 4 | 40 | 40 | 0 | 5.8-10.8 s | 65.4 s |
| 8 | 40 | 40 | 0 | 5.9-11.1 s | 36.9 s |
| 32 | 64 | 64 | 0 | 9.0-13.4 s | 23.7 s |

In one process, each Pydantic AI case called 1000 times: `started` 1000/1000 (4.8 s), `not_started` 1000/1000 (4.6 s). Live thread count afterwards was 1 and 3, so it did not grow with the repetitions. No failure trace was produced. `pytest-xdist` is not installed; "worker count" here means concurrent processes. The whole Batch 4 file was not repeated under load.

Before the change: 2 failures in 60 repetitions of the old tests in this phase; 18.1% of 950 scenario runs in Phase 4.

### Live tests

**Not run.** No model call was made. `--run-live` has not been tried against a real provider; its effect was checked only with a probe directory and fake values. The `.env.local` and `.env.dev` contents were not read by the investigation.

Evidence files: `.sim/phase5-evidence/` (local only, excluded from git).

## 3. Concurrency findings

Detail: `PHASE_5_CONCURRENCY_ANALYSIS.md`.

- **Root cause:** when one Pydantic AI call in a batch raises, the sibling asyncio tasks are cancelled. anyio's worker runs a queued sync function only if its future was not cancelled. A body that has started runs on; one not yet started is dropped.
- **Evidence:** 1000 instrumented runs, 34 skips at the worker and none after a body had started; both orderings forced 200/200.
- **Upgrade:** the mechanism predates it. Why the frequency rose was not isolated.
- **Code changes:** tests only. No lab or framework code was changed for this.
- **Regression protection:** `test_pydantic_ai_sync_failure_spares_running_siblings_and_drops_unstarted_ones[started|not_started]`. Events fix the ordering; no sleep or retry was added and the batch stays concurrent.
- **Removed:** `test_pydantic_ai_sync_returns_before_siblings_finish` (`wall_ms < 90`; 104.9 ms was observed). The new test shows the same thing without a clock: the run has raised while the siblings are still blocked.
- **Remaining limits:**
  - The window "submitted but not yet picked up" needs anyio patching and is not covered by the suite.
  - The LangGraph sibling test relies on a 180 ms margin; LangGraph `invoke` can also drop a queued sibling.
  - The Batch 4 cancel test (4.17) and the overlap/makespan ratio tests still assume timely scheduling. No failure of these was seen here.
  - Passing repetitions do not show that concurrent use of either framework is safe. After an escaping failure, only a tool-side record shows whether a sibling's side effect happened.

## 4. Security and architecture

- **Batch 8 approval logic preserved:** no change in `phase-03/common/`, `phase-03/b8_worker.py` or the Batch 8 tests. 55/55 and 39/39.
- **AgentDojo behavior preserved:** adapter and bridge unchanged, same upstream pin and isolated venv. Utility and security stay separate; identical verdicts across frameworks on 576 scenarios; step limit unchanged. The replaced test is stricter than the old one.
- **Dependencies:** `uv.lock` is unchanged and no dependency was added or upgraded. `pyproject.toml` changed only pytest settings.
- **Source changes:** `lg_agent._fill` (one condition), `evaluate.py` (one condition), `envfile.py` (skips env files when `LAB_NO_ENV_FILES=1`; unchanged otherwise).
- **Newly noted concerns:**
  - Outside pytest, `trace_demo.py` loads `.env.local` and would export to Langfuse if keys are there (read in source, not run). The run-skill driver now disables env files; direct runs of the script do not.
  - On Windows, an empty variable set from Python is not inherited by a child started with `env=None`, so blanking variables is not a reliable way to stay offline. The gate does not rely on it.
  - The `DetectLoops` / `ToolBudgets` features that Phase 4 documents cite from release notes were not found in the installed `pydantic-ai-slim` 2.74.0. Do not treat them as available.

## 5. Documentation

Changed: `CLAUDE.md`, `README.md`, `ROADMAP.md`, `custom/agent/README.md`, the run skill, one research audit, and Phase 1-3 documents. Per-statement list: `PHASE_5_DOCUMENTATION_CHANGELOG.md`.

Corrected: failed runs keep partial tool calls; repeated-call detection is absent "by default" and the lab's labels are offline only; sync sibling behavior; live-test opt-in; project status; version notes; the open `anyio` advisory; Batch 8 and 9 limits. Historical results were annotated, not deleted. Phase 4 reports were not edited.

## 6. Git

- Branch `phase-01`, HEAD `0d567c9`, unchanged. The tree was clean at the start; the Phase 4 closure documents were already committed in `0d567c9`.
- **No commit, push, deployment, reset, rebase or amend was made.**
- Modified (32 files): `.claude/skills/run-ai-agent-lab/{SKILL.md,driver.py}`, `CLAUDE.md`, `README.md`, `ROADMAP.md`, `custom/agent/README.md`, `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md`, `phase-01/common/lab_common/{envfile.py,evaluate.py}`, `phase-01/langgraph-agent/lg_agent.py`, `phase-03/{exp3_batch5.py,exp3_batch9.py}`, `phases/phase-01/README.md`, `phases/phase-02/{README,comparison,experiments,observations,partial-failure,tool-selection}.md`, `phases/phase-03/{README,batch6-gap-analysis,batch8-results,batch9-gap-analysis,batch9-results,experiments}.md`, `pyproject.toml`, `tests/phase_01/test_evaluation.py`, `tests/phase_02/{test_batch3_authorization_and_output_security,test_batch4_concurrency,test_batch5_tool_selection}.py`, `tests/phase_03/{test_batch5_recovery,test_batch9_agentdojo}.py`.
- New: `tests/live_gate.py`, `tests/phase_01/test_failed_run_final_text.py`, `tests/security/test_live_gate.py`, and 5 files in `docs/phase-05/`.

## 7. Known limitations

1. `anyio` GHSA-g36m-r6gw-cj73 is still open as of the 2026-12-08 scan; not rescanned here.
2. No live-model validation.
3. Timing-margin tests listed in section 3.
4. LangGraph `invalid_tool_calls` (malformed JSON arguments) are not recorded: the run ends with no error and empty text.
5. `requested` does not mean "did not run".
6. The agents' `__main__` blocks and `audits/phase-02/poc_arg_validation.py` print `None` for a `requested` call.
7. Stored experiment results predate `0078818`; they were not regenerated.
8. The gate can be turned off with `-o addopts=` or `-p no:live_gate`. Scripts outside pytest are not covered.
9. The full runs here also had provider variables blanked. The no-outbound-network check was made by the infrastructure investigation on a scratch copy with the gate, not repeated on the final tree. That guard does not see native-code networking.
10. No CI exists, and Batch 9 tests skip on a machine without `.sim/venv-dojo`.
11. 4 deprecation warnings: `custom/agent/react_agent.py` uses `create_react_agent`, which LangGraph removes in 2.0. Not changed.
