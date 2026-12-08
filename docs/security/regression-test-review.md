# Regression test review for the dependency-hardening upgrade

For: the lead engineer and the repo owner. Date: 2026-12-08. Scope: `pydantic-ai-slim` (now 2.62.0) and OpenTelemetry (now 1.45.1) are about to be upgraded.

Evidence: this is a **static review** of tests and fixtures, plus `pytest --collect-only`. I did not run the suite. Statements marked `[V]` were observed (collection, installed source, a log), `[static]` follow from reading code, `[K]` are from memory.

## 1. Summary

- A green suite says **nothing about tracing**. No test imports `lab_common.tracing`, creates a span, or imports the OTel SDK or exporter `[V]` (grep of `tests/`).
- The Batch 8 approval properties are mostly well covered for the lab fixtures. **Trusted approver identity is not proven**: there is no authentication layer to test.
- The suite is already red before the upgrade (section 3). Settle that first, or upgrade regressions will be hidden in it.
- Two things must be done **before** upgrading: record the baseline, and save persisted state written by 2.62.0 (section 8, test T1).

Collected: 714 tests, 17 marked `live`, 697 offline `[V]`. There is **no CI**: no `.github/`, and no CI, tox, Makefile or pre-commit file is tracked `[V]`.

## 2. Coverage map

Paths are under `tests/`. "B8" is `phase_03/test_batch8_durable_approval.py`.

| Area | Main tests | Gaps |
|---|---|---|
| LangGraph execution | `phase_01/test_langgraph_agent.py`; `phase_03/test_batch1_loop_trace.py`, `test_batch2_natural_termination.py` | `default_model()` is never exercised offline |
| Pydantic AI execution | `phase_01/test_pydantic_ai_agent.py`; same two Phase 3 files | `default_model()` (`OpenAIChatModel` + `OpenAIProvider` from config) only runs live |
| Custom agents | `custom/test_custom_agents.py` (7 offline: react, learning, reflection, plan-execute) | `custom_common` model factories not exercised |
| Tool calling and results | `phase_02/test_batch1_tool_mechanics.py` (schemas on the wire, `strict`, coercion, extra args, enums, returns); `test_e2_*`; `phase_02/test_batch3...::test_string_output_reaches_model_verbatim_as_tool_message`; `test_batch4...::test_results_reach_model_in_call_order_without_separation` | Good |
| Retries and failures | `phase_02/test_batch2_failure_and_idempotency.py`; `phase_03/test_batch3_limits_retries.py`, `test_batch4_repetition.py`, `test_batch5_recovery.py` | Many assertions match exception names and message text, so expect noisy failures that need triage rather than silent passes |
| Timeout and cancellation | `phase_03/test_batch6_termination.py` (real-socket server); `phase_01/test_closure_experiments.py`; `phase_02` batch2 `test_*timeout*`, batch4 `test_cancel_stops_async_tools_but_sync_threads_commit_after_cancel` | Timing thresholds; can flake on a loaded machine |
| Manual stepping | `phase_03/test_batch7_stepping.py` (`graph.stream` modes, `agent.iter` nodes, node edits, approval loops) | Good |
| Batch 8 durable approval | B8 (55 tests, spawns workers) | Section 5 |
| Batch 8 legacy interrupt/resume | `phase_03/test_batch8_legacy_interrupt_resume.py` (39) | Restart is simulated, by design |
| Batch 9 AgentDojo bridge | `phase_03/test_batch9_agentdojo.py` (19) | **Skips silently** without `.sim/venv-dojo`. The venv exists on this machine `[V]`, so require 0 skips here |
| Trajectory and partial tool calls | `phase_02` batch1 `test_e14_pydantic_ai_messages_retained_after_limit_error_with_capture`; batch1 loop trace `test_iteration_api_matches_the_plain_phase1_run`; batch5 `test_phase1_run_keeps_the_error_when_the_run_completes` | Section 3. No LangGraph test asserts that a failed `run()` keeps tool calls. `ToolCallRecord.status` has no test |
| Tracing and instrumentation | **None** | Span tree, names, attributes, status, OpenInference mapping, OTLP exporter, `APP_ENV=prod` refusal, content capture |

### What an upgrade could change without a test noticing

1. Everything in `phase-01/common/lab_common/tracing.py`. `OpenInferenceSpanProcessor` translates Pydantic AI's span attributes; if Pydantic AI renames them, spans still export but lose kind, tool name and content. `phase-01/trace_demo.py` and the `run-ai-agent-lab` driver are manual smokes with weak string checks, and pytest runs neither.
2. Whether prompts and tool arguments are captured in spans, and any new telemetry or network default in a transitive dependency.
3. Whether `Hooks(tool_execute=)` receives the arguments after `ToolApproved(override_args=)`. The gate has never been tested on that path.
4. Whether history written by 2.62.0 still loads and resumes. Every restart test writes and reads with the same version.
5. `_fill` reads `ToolReturnPart.outcome` and `RetryPromptPart`. `phase_01::test_invalid_arguments_become_retry_prompt_then_recover` asserts only that `error` is truthy, not its content.

## 3. Pre-existing failures to settle first

Commit `0078818` (2026-12-07) made both `run()` functions keep the partial trajectory of a failed run. It updated one test only.

- `phase_03/test_batch5_recovery.py::test_the_phase1_application_level_run_returns_no_tool_calls_after_any_failed_run` still expects zero tool calls. The lead's baseline (still running when this was written) shows one `F` at this test's position in collection order, as an earlier partial run did `[V, test identified by position]`.
- `phase_03/test_batch9_agentdojo.py::test_step_limit_stops_the_agent_after_side_effects_and_runresult_is_empty` asserts `tool_calls == []` for a failed run. It should now fail for both frameworks `[static, not observed]`.
- `CLAUDE.md` still says `run()` returns no tool calls after a failed run. That is stale.

Take the actual list from the lead's completed baseline. Do not treat these as upgrade regressions, and do not fix them in the same change as the upgrade without saying so.

## 4. Live API paths and environment loading

How configuration loads: `load_env()` (`envfile.py`) loads `.env.<APP_ENV>` and then `.env` with `override=False`, so a variable already present in the process wins, **including an empty one**. `load_model_config()` needs all of provider, model, key and base URL. I did not open any `.env*` file.

When it happens: `phase_01/conftest.py`, `custom/test_custom_agents.py` and Phase 2 batch 3 and 5 test modules call `model_configured()` **at import**. So merely collecting tests loads every variable of `.env.local` into the pytest process, and every child process inherits it (`exp3_batch8.proc`, the claim subprocesses, the AgentDojo `Bridge`).

Paths that can reach a real provider:

| Path | When |
|---|---|
| The 17 `live` tests (12 scenarios, 2 authorization, 2 selection, 1 custom) | Plain `pytest` with a configured `.env.local` |
| `lg_agent.default_model` / `pa_agent.default_model` when `model=None` | Any caller that omits the model |
| `lab3.trajectory._target` with no `transport` or `base_url`; `lab2.selection.lg_model` / `pa_model` with no `transport` | Falls back to real config |
| `custom_common.pydantic_ai_model` / `langchain_model` | Custom agents without an injected model |
| `live` groups of the experiment scripts, `run_eval.py`, `experiments.py parallel-live`, agent scripts run directly | Manual only |

I found no unmarked offline test that omits the model or the mock transport `[static]`. With blank variables such a test would raise `ConfigError` instead of calling out, so the baseline run is the real check.

Tracing export is a second network path: only `setup_tracing` enables it, and no test calls it `[V]`.

## 5. Security properties

All verdicts are about the **lab fixtures** (`lab3/approvals.py`, the `Gate` in `b8_worker.py`), offline and scripted. They are not framework features, and the fixtures are not wired into the Phase 1 agents by default. "Proven" means the assertions are strong enough if the tests pass.

| # | Property | Verdict | Evidence (B8 unless stated) | Weakness |
|---|---|---|---|---|
| 1 | Modified arguments cannot execute under another approval | **Proven, one path untested** | `test_digest_is_canonical_and_one_character_sensitive`, `test_tool_name_swap_is_not_covered_by_the_approval`, `test_one_edited_value_in_persisted_state_is_blocked_by_the_gate[fw]`, `test_denial_modification_revocation_expiry`, `test_modification_needs_a_new_decision`, `test_state_modification_never_produces_an_unapproved_effect[fw-kind]` | `override_args` is only tested **without** the gate (`test_pa_override_args_runs_other_arguments_than_shown`). `resume()` accepts `override` but nothing passes it |
| 2 | A replayed approval cannot execute twice | **Proven** within one `(execution_id, tool_call_id)` | `test_consumed_approval_replays_the_recorded_result_and_nothing_else`, `test_stale_copy_after_completion_replays_without_executing[fw]`, `test_claim_has_one_winner_across_threads_and_processes`, `test_two_workers_one_approval_one_effect[fw]`, `test_nothing_is_resumable_from_empty_or_unpersisted_state[fw]` | A slow but alive worker whose lease expires can be overtaken and both run the body; only the business key then protects. That is tested at store level only (`test_stale_worker_cannot_complete_a_taken_over_claim`) |
| 3 | An invented approval cannot authorize | **Proven** for the API and framework paths | `test_invalid_approvals`, `test_decisions_through_the_framework[fw]` (`never_approved_gate_only`), `test_the_pause_is_configuration_not_state[fw]`, `test_forged_result_is_accepted...` (no effect) | Write access to `approvals.db` is trusted: the rows are not signed. The `model_chosen_name_in_args` case is just another unlisted string, because the arguments have no `approver` key |
| 4 | Untrusted client input cannot become approver identity | **Not proven** | Only: unlisted or `None` names are refused (`test_invalid_approvals`); approver keys in tool args change the digest (`test_other_execution_id_and_smuggled_approver_keys_get_no_authority`, which calls the store directly). Related, for tool authorization and not approval: Phase 2 batch3 `test_identity_from_model_arguments_is_a_bypass`, `test_trusted_context_identity_ignores_model_supplied_identity` | `decide(approval_id, approver)` trusts whatever string the caller passes; `"alice"` is enough. No request or authentication layer exists. Unauthorized `revoke` is never tested |
| 5 | Crash after the effect gives no duplicate, with idempotency | **Proven** for the local ledger | `test_crash_after_effect_state_still_pending_and_recovery_is_idempotent[fw]`; negative control `test_without_a_business_idempotency_key_recovery_duplicates_the_effect[fw]`; `test_crash_after_complete_replays_recorded_result_even_for_a_naive_business[fw]` | At-least-once, not exactly-once. The key depends on a stable call id. Strongest test in the set: real process, exit 86, body re-run, one row |
| 6 | Framework approval does not replace the server-side boundary | **Proven as a demonstration** | `test_the_pause_is_configuration_not_state[fw]`, `test_pa_override_args_runs_other_arguments_than_shown`; legacy `test_lg_edited_args_between_show_and_resume_are_executed_without_a_check`, `test_pa_edited_history_args_are_executed_under_the_original_call_id`, `test_pa_same_approval_applied_to_the_same_history_twice_executes_twice`, `test_lg_replay_from_an_earlier_checkpoint_executes_the_tool_again`; Phase 2 batch3 `test_native_hook_blocks_before_the_tool_body_starts` | There is no server. The gate is optional configuration (`gated=False` executes unapproved, and the test shows it). Nothing enforces that an application installs it |

### Supporting properties

| Property | Evidence | Judgement |
|---|---|---|
| Expiry | `test_denial_modification_revocation_expiry`, `expired_gate_only`, `test_approval_expiring_during_outage_still_finishes_the_claimed_action[fw]`, `test_expiry_does_not_block_finishing_a_live_claim` | Proven. Policy to confirm: an expired claim can be re-run even if the crash happened **before** the effect started |
| Revocation | `revoked_before_claim`, `revoked_precheck`, `revoked_gate_only`, `revoke_after_claim` | Proven before the claim. `[static]` A claim left `executing` by a crash cannot be revoked (`too_late`), yet recovery will still run it |
| Atomic claim | `test_claim_has_one_winner_across_threads_and_processes`, `test_concurrent_decisions_have_one_winner` | Good: one conditional `UPDATE`, 25 rounds of 16 threads, 8 processes. Process contention depends on all starting within 3 s; a slow start passes without contending |
| State signing | `stale_signature` cases, `test_forged_result_...` | **Weak**: see below |

### Assertion strength problems

- `stale_signature["load_error"]` and `forged_result_stale_signature` assert only that **some** load error happened. After an upgrade, a plain deserialization failure would pass as "signature detected". Assert the text `state signature mismatch`.
- `resigned_precheck`, `unsigned_state_gate_only` and `other_execution_id` assert only `ledger == []`. A resume that fails for any reason passes. Only `resigned_gate_only` also asserts a blocking gate event.
- `canonical_refuses` (NaN rejection) is computed and never asserted.

### Fixture findings (static, not executed)

- `b8_worker.lg_saver` verifies the signature only `if os.path.exists(lg_storage.pkl)`. Delete that one file and `lg_writes.pkl` and `lg_blobs.pkl` are still unpickled, unverified, because `InMemorySaver` builds all three through the factory `[V, installed source]` and `PersistentDict.load` uses `pickle.load` `[V]`. That is a code-execution path for anyone who can write the state directory. It is a lab fixture, but it contradicts the "verify before unpickling" claim.
- Files are read once to verify and again to load, and the signature is not bound to an execution id, so an older validly signed state is accepted (the approval store, not the signature, stops a second effect).

## 6. Offline regression command

### Critique of the current method (`offline.sh` + `sitecustomize.py`)

Sound: blank provider variables beat `.env.*`; explicit venv interpreter (no implicit `uv` re-lock); `PYTHONPATH` guard is inherited by workers and the AgentDojo venv; `-m "not live"`; exit code preserved through `tee`.

Limits:

1. **It must run from bash.** In PowerShell `$env:API_KEY=''` (and `set API_KEY=` in cmd) *removes* the variable, so `.env.local` fills it again and live tests run `[K]`.
2. It never asserts that no provider is configured, or that the guard log is empty. A blocked call swallowed into `RunResult.error` or a worker result can leave a test green.
3. The guard covers `connect`, `connect_ex`, `getaddrinfo` in Python only. On Windows, asyncio connects through the Proactor (`ConnectEx`), so an async connection to a literal IP address is not blocked; hostnames still are, through `getaddrinfo` `[K]`. UDP and non-Python children are not covered.
4. Loopback is allowed, so a local HTTP proxy would forward traffic out. Proxy variables are not cleared (none were set in my shell `[V]`; the Windows system proxy is another source).
5. Variables loaded from `.env.local` and not blanked still reach the process: for example `LANGFUSE_OTEL_HOST`, `TRACE_CONSOLE`, `OTEL_*`, `LANGSMITH_API_KEY`, `LAB_DOJO_PY`.
6. No per-test timeout, so a hang blocks the run. No check on skip counts. `tail -60` can cut the failure list; keep the log.
7. It lives in a temporary scratchpad. If it is to be the regression command, the owner should decide to keep it in the repo.

### Recommended

From the repo root in **Git Bash**, after `uv sync --locked`. `GUARD` is the folder holding `sitecustomize.py`; `OUT` is a new results folder (use Windows-style paths).

```bash
export MODEL_PROVIDER= MODEL_NAME= API_KEY= BASE_URL= APP_ENV=local
export LANGFUSE_PUBLIC_KEY= LANGFUSE_SECRET_KEY= LANGFUSE_OTEL_HOST= TRACE_CONSOLE=
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false LANGSMITH_API_KEY= OPENAI_API_KEY=
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
export NO_PROXY='*' PYTHONPATH="$GUARD" OFFLINE_GUARD_LOG="$OUT/net" PYDANTIC_AI_NO_BANNER=1 PYTHONIOENCODING=utf-8
rm -f "$OUT/net" "$OUT/net.loaded"

# preconditions: guard active, no provider configured
.venv/Scripts/python -c "import sys,socket; sys.path.insert(0,'phase-01/common'); assert socket.getaddrinfo.__module__=='sitecustomize'; from lab_common.config import model_configured; assert not model_configured()" || exit 1

timeout 1800 .venv/Scripts/python -u -m pytest tests -m "not live" --strict-markers -p no:cacheprovider -ra --durations=15 --junitxml="$OUT/junit.xml" > "$OUT/pytest.log" 2>&1; rc=$?
tail -40 "$OUT/pytest.log"
test ! -s "$OUT/net" || { echo "network attempts:"; cat "$OUT/net"; rc=1; }
echo "exit $rc"
```

Accept only if: exit 0; 697 selected, 17 deselected, 0 skipped; no network log. Compare pass and fail by test id with the pre-upgrade `junit.xml`, and update the expected counts if tests are added. The precondition creates no guard log entry. `timeout` stops pytest but may leave worker processes behind.

Tracing smoke, same shell, before and after, then diff the output (it is not covered by pytest):

```bash
for fw in langgraph pydantic-ai; do for s in seq zero badargs; do
  .venv/Scripts/python phase-01/trace_demo.py $fw $s > "$OUT/trace-$fw-$s.txt" 2>&1 || echo "FAIL $fw $s"
done; done
```

This compares names, kinds, tool names, status and counts only, not other attributes.

## 7. Security subset to repeat 3 times

Same environment as section 6.

```bash
for i in 1 2 3; do
  .venv/Scripts/python -u -m pytest -m "not live" -p no:cacheprovider -q --junitxml="$OUT/sec$i.xml" \
    tests/phase_03/test_batch8_durable_approval.py \
    tests/phase_03/test_batch8_legacy_interrupt_resume.py \
    tests/phase_02/test_batch3_authorization_and_output_security.py \
    tests/phase_02/test_batch2_failure_and_idempotency.py \
    tests/phase_02/test_batch4_concurrency.py \
    tests/phase_03/test_batch7_stepping.py > "$OUT/sec$i.log" 2>&1 || echo "run $i failed"
done
```

Runtime estimate (not measured by me): the durable file is about 6.5 min per run (`CLAUDE.md`); the other five perhaps 1 to 3 min together. About **8 to 10 min per run, 25 to 30 min in total**. If time is short, repeat only the two Batch 8 files and batch3 (about 22 min). Do not run two copies in parallel: the lease (12 s), TTL (1.5 s and 14 s) and two-worker (8 s sleep) windows are timing-sensitive, and an upgrade that slows worker start-up can fail them for timing alone. A failure in any one of the three runs counts; investigate it rather than rerun. Batch 8 leaves `b8-*` folders in the system temp directory.

## 8. Focused tests worth adding (described, not written)

In priority order.

- **T1. Cross-version resume (prepare before upgrading).** With 2.62.0, run `b8_worker.py start --fw pydantic-ai`, keep the history file, signature and approval database as a fixture. After the upgrade: approve if needed, resume, expect one effect and a final answer; then repeat with a tampered copy and expect a block. Account for the approval TTL (use a long one).
- **T2. Gate versus `override_args`.** Approve 49.5, resume with `override={"order_id": "A-1001", "amount": 1.0}`; expect `args_mismatch` and an empty ledger.
- **T3. Span contract.** In a subprocess per framework (the tracer provider and instrumentation are process-global), call `setup_tracing`, attach `InMemorySpanExporter`, run a scripted two-tool and a failing-tool run. Assert one trace, the expected span kinds, tool names, parent links and error status, and record whether arguments and results appear in attributes. Capture the expectations from 1.45.1 / 2.62.0 first.
- **T4. Partial trajectory.** For both frameworks, fail after one completed tool and assert the call, its `status` and `result` are kept, plus one pending `requested` case. This replaces the two stale assertions in section 3.
- **T5. Default model construction.** With fake variables and a mock or loopback base URL, build both `default_model()`s and make one request; assert the path and tool schema.
- **T6. Tighten B8.** Assert the signature-mismatch text and a reason for each empty-ledger case; add unauthorized `revoke`; add the missing-`lg_storage.pkl` case (it should fail today).
