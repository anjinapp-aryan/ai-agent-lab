# Phase 5 documentation changelog (Agent C: consistency review)

> Status after integration: R1-R10, D1, D2, D4, T1-T8, B1, B2, V1-V10 and S1-S10 applied (wording adjusted where the source fix or the verified mechanism changed it). D3 not applied. T9: the marker text was changed; `.env.*.example` files were not. S11 and S12 were done as test changes. F2 is outdated: the LangGraph `final_text` difference at an unanswered tool call is fixed. F4 stands: the Phase 4 reports were not edited.

Date: 2026-12-09. Branch `phase-01`, HEAD `0d567c9`, clean tree when reviewed.

Status: **proposed edits only.** This file is the only one written by this review; the lead applies the rest. No tests were run, no env files read.

Evidence: `[V]` read in current source, lock file or installed package; `[D]` taken from a committed report, not re-run; `[I]` inference.

Rules applied: history is kept (add "superseded" notes, delete nothing); `docs/security/PHASE_4_*.md` are not edited.

Line numbers are for HEAD `0d567c9`.

## 1. Source facts the edits rest on

| # | Fact | Evidence |
|---|---|---|
| F1 | `run()` keeps partial tool-call evidence after a failed run (commit `0078818`). LangGraph: `graph.stream(stream_mode="values")`, last state seen is passed to `_fill` (`phase-01/langgraph-agent/lg_agent.py:75-83`). Pydantic AI: `capture_run_messages`, `_fill(result, list(captured))` (`phase-01/pydantic-ai-agent/pa_agent.py:42-49`). `ToolCallRecord.status` is `completed`, `failed` or `requested` (`phase-01/common/lab_common/dataset.py:13-17`) | `[V]`; also asserted by `tests/security/test_dependency_security.py` (`test_a_failed_run_keeps_the_tool_calls_made_before_the_failure`) |
| F2 | Limits of F1: `requested` is not proof of non-execution (`dataset.py` docstring). LangGraph keeps the last completed super-step only. LangGraph `_fill` also sets `final_text` when the last retained message is an `AIMessage`, so a failed run can carry text; Pydantic AI leaves `final_text` empty on failure | `[V]` source; the `final_text` difference is read from source, not run `[I]` |
| F3 | No automatic repeated-call, oscillation or no-progress detection by default in either agent. Count limits only | `[V]` Batch 4; a case-insensitive search of installed `pydantic_ai` 2.74.0, `pydantic_graph` and `langgraph` for loop-detection names found no detector |
| F4 | `DetectLoops` / `ToolBudgets`, cited from release notes in `docs/security/dependency-compatibility-review.md:141` and `PHASE_4_DEPENDENCY_COMPATIBILITY.md:55` as `[S]`, were **not found** in the installed `pydantic-ai-slim` 2.74.0. They may live in a separate package `[I]`. Do not state that the installed framework ships them | `[V]` search of `.venv/Lib/site-packages/pydantic_ai` |
| F5 | Lab-controlled detection from Batch 4 is `phase-03/common/lab3/patterns.py` `classify()`: offline labels over recorded executions (3+ identical consecutive calls, 2 exact A,B cycles). It never runs during a run and cannot stop or block (DR-3.1-1). Syntactic only: false alarms on polling, misses reworded no-progress. No later batch added runtime detection | `[V]` |
| F6 | Duplicate effects are prevented only by the business layer (unique idempotency key, atomic guard), e.g. `lab3/approvals.py` `Business.post` | `[V]` |
| F7 | Every `@live` test also has `pytest.mark.live`; there are 17 (12 Phase 1 scenarios, 2 + 2 Phase 2, 1 custom). Today they run whenever a provider is configured (skip is `not model_configured()` only) | `[V]` marks; count 17 `[D]` Phase 4 |
| F8 | Locked now: langgraph 1.2.18, langgraph-checkpoint 4.3.1, langchain-core 1.7.0, langchain-openai 1.7.3, **pydantic-ai-slim 2.74.0**, **pydantic 2.14.2**, **openai 3.50.0**, **opentelemetry-sdk 1.45.2**, httpx 0.28.1, **httpx2 2.18.0**, **websockets 17.4**, anyio 4.15.1 | `[V]` `uv.lock` |
| F9 | `anyio` 4.15.1 is in the range of GHSA-g36m-r6gw-cj73 (high, no fixed release at the 2026-12-08 scan). Documented only in security documents | `[V]` lock; advisory status `[D]` |
| F10 | Last recorded offline suite: 700 passed, 3 failed, 17 deselected. The 3 failures are the stale "failed run keeps no tool calls" assertions | `[D]` `PHASE_4_REGRESSION_REPORT.md` |

## 2. Proposed edits: partial evidence after a failed run (F1, F2)

| ID | File:line | Old text | New text |
|---|---|---|---|
| R1 | `CLAUDE.md:67` | ``- `run()` returns no tool calls after any failed run in either framework. To keep partial state, use `graph.stream` or `agent.iter`.`` | ``- After a failed run (`error` set), `run()` keeps the tool calls the framework had retained (since `0078818`): the trajectory is partial. `ToolCallRecord.status` `requested` is not proof the tool did not run. For side effects, read the business system.`` |
| R2 | `phases/phase-03/experiments.md:637` (H5.8, a hypothesis; keep) | ``so its `RunResult` keeps no tool calls in either framework.`` | ``so its `RunResult` keeps no tool calls in either framework. [Superseded by `0078818`: `run()` now keeps the retained partial trajectory.]`` |
| R3 | `phases/phase-03/experiments.md:690` | ``because its `_fill` is skipped when an exception escapes.`` | ``because its `_fill` is skipped when an exception escapes. **Superseded (2026-12-07, `0078818`):** true when measured; `run()` now fills `tool_calls` from the retained state after a failure. The "Phase 1 `run()`" column in the table above is historical too.`` |
| R4 | `phases/phase-03/batch6-gap-analysis.md:37` | ``Phase 1 `run()` keeps no tool calls after a failed run`` | ``Phase 1 `run()` kept no tool calls after a failed run at that time; superseded by `0078818` `` |
| R5 | `phases/phase-03/batch9-results.md:121` | ``(documented lab behavior after a failed run). Anything that measures side effects must read the simulator, not `RunResult`.`` | ``(documented lab behavior after a failed run). Anything that measures side effects must read the simulator, not `RunResult`. *Superseded in part (`0078818`): `RunResult` now keeps the retained partial calls. The advice to read the simulator still holds.*`` |
| R6 | `phases/phase-03/batch9-gap-analysis.md:20` | ``Use simulator-side counts.`` | ``Use simulator-side counts. *Superseded in part (`0078818`): `tool_calls` is no longer emptied on failure; it is still partial, so simulator-side counts remain the authority.*`` |
| R7 | `phases/phase-02/experiments.md:78` | ``the run result carries no partial state. A checkpointer was not tested.`` | ``the run result carries no partial state. A checkpointer was not tested. [Superseded by `0078818`: the lab's `run()` now keeps partial tool calls.]`` |
| R8 | `phases/phase-02/tool-selection.md:29` | ``its message history is lost.`` | ``its message history is lost (to the lab's `run()` at that time; since `0078818` it keeps the retained calls).`` |
| R9 | `phases/phase-02/tool-selection.md:122` and `phases/phase-02/comparison.md:73` | table cells ``history lost`` | leave the cells; add one line under each table: ``Note: "history lost" describes the lab's `run()` before `0078818`.`` |
| R10 | `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md:55` (only after R1) | ``The note is stale. It was not edited.`` | ``The note is stale. It was not edited. (Corrected in Phase 5.)`` |

Not outdated: `phases/phase-03/agent-loop-mental-model.md:64,91` describe native `invoke`, which still returns no state. `phase-03/exp3_batch3.py:5-6` compares its runners with Batch 1's, not with `run()`.

Tests and comments that still assert the old behaviour (lead's decision, not documentation): `tests/phase_03/test_batch5_recovery.py:173-176`; `tests/phase_03/test_batch9_agentdojo.py:118-122`. If they are changed, update `batch9-results.md` section 8 with a dated note instead of rewriting counts.

## 3. Proposed edits: repeated-call and no-progress detection (F3-F6)

| ID | File:line | Old text | New text |
|---|---|---|---|
| D1 | `CLAUDE.md:134` | ``- Neither framework detects repeated calls, oscillation or lack of progress.`` | ``- By default neither framework does automatic semantic repeated-call, oscillation or no-progress detection; only count limits. Lab detection is offline measurement only (`lab3.patterns.classify`, DR-3.1-1; never runs during a run). Duplicate side effects are the business layer's job (idempotency key).`` |
| D2 | `phases/phase-03/README.md:22` | ``- **No framework detects repeated calls, oscillation or lack of progress.** Only count caps exist.`` | ``- **No audited framework detects repeated calls, oscillation or lack of progress by default** (Phase 3.0, versions of that date). Only count caps were found. Batch 4 added offline labels only (`lab3/patterns.py`); duplicate effects need business-layer idempotency.`` |
| D3 | `phases/phase-03/agent-loop-mental-model.md` (after the failure modes table, about line 86) | (add) | ``Note: "none found" means no automatic detection by default at the audited versions. Batch 4 results: experiments.md.`` |
| D4 | `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md:68,217` | ``Neither lab framework has this`` / ``none in either framework`` | ``Neither lab framework does this by default`` / ``none by default in either framework`` |

Leave as dated evidence: `experiments.md:578-580`, `reuse-audit.md:43,77`, `source-evidence.md:97`.

## 4. Proposed edits: test commands and live-test opt-in (F7, F10)

`<OPT-IN>` is the lead's final mechanism (flag or variable). Apply T1-T6 only after it exists. Do not publish a command that has not been run.

| ID | File:line | Old text | New text |
|---|---|---|---|
| T1 | `CLAUDE.md:29` | ``# offline; live tests auto-skip without a model key`` | ``# offline; live tests run only with explicit opt-in`` (today the old comment is wrong when a key is configured) |
| T2 | `CLAUDE.md:31` | ``uv run pytest tests -m live                              # real model, 6 scenarios x 2 frameworks`` | ``<OPT-IN> uv run pytest tests -m live                    # real model, 17 tests, uses API quota`` |
| T3 | `CLAUDE.md:44` | ``Live tests run whenever the active `.env.<APP_ENV>` has a provider configured, so plain `pytest` then uses real API quota.`` | ``Live tests need explicit opt-in (<OPT-IN>) and a configured provider; plain `pytest` uses no API quota.`` Also `CLAUDE.md` Testing bullet: ``- `@live` tests are skipped when no provider is configured`` to ``- `@live` tests are skipped unless opted in (<OPT-IN>) and a provider is configured`` |
| T4 | `phases/phase-01/README.md:39-40` | ``# offline mechanics + scorer; live tests auto-skip without .env`` and ``uv run pytest tests -m live    # real model, all 6 scenarios x 2 frameworks`` | ``# offline mechanics + scorer; no live calls without opt-in`` and ``<OPT-IN> uv run pytest tests -m live    # real model, all live tests (17); uses API quota`` |
| T5 | `phases/phase-02/README.md:34` | ``uv run pytest                                   # everything (Phase 1 live tests use Groq quota)`` | ``uv run pytest                                   # everything offline; live tests need <OPT-IN>`` |
| T6 | `custom/agent/README.md:26` | ``uv run pytest tests/custom -m live       # one real-model check; uses API quota`` | ``<OPT-IN> uv run pytest tests/custom -m live   # one real-model check; uses API quota`` |
| T7 | `.claude/skills/run-ai-agent-lab/SKILL.md:31` | ``plain `pytest tests` also runs live tests when a key exists, so use `-m "not live"` to stay offline.`` | ``live tests need explicit opt-in (<OPT-IN>); `-m "not live"` also keeps them out.`` Skill file: lead to confirm it may be edited |
| T8 | `.claude/skills/run-ai-agent-lab/SKILL.md:19` | ``(~4 min, 577 passed)`` | ``(~10 min; count changes by phase, see the latest regression report)`` |
| T9 | `.env.*.example`, `pyproject.toml:30` marker text | ``live: needs a real model provider configured in .env (skipped otherwise)`` | Code/config, lead's change: say that opt-in is also needed |

Historical, keep unchanged: `batch7-results.md:106`, `batch8-results.md:138-140`, `batch9-results.md` section 10, `phase-1-decision.md:26`. They report what ran then.

## 5. Flaky sibling claim: every place it appears

Corrected statement, from `PHASE_4_REGRESSION_REPORT.md` section 6 `[D]`: with Pydantic AI `run_sync`, when one call in a batch raises, a sync sibling usually finishes and commits (possibly after the run has returned), but sometimes never takes effect: 48 of 950 runs (5.1%) on 2.62.0, 172 of 950 (18.1%) on 2.74.0. Do not depend on a sibling either running or not running. Likely cause `[I]`: a sibling not yet started never starts. The LangGraph observation (waits, siblings finish) and the cancellation results (4.17, tools already running) were not shown to be affected.

Short note to reuse (N): ``Superseded for Pydantic AI `run_sync` (Phase 4): a sync sibling sometimes never takes effect; neither outcome is guaranteed. See docs/security/PHASE_4_REGRESSION_REPORT.md section 6.``

| ID | File:line | Old text | New text |
|---|---|---|---|
| S1 | `phases/phase-02/README.md:53` | ``sync siblings always finish and commit, sometimes after the run has returned.`` | ``sync siblings that have started finish and commit, sometimes after the run has returned; with Pydantic AI `run_sync` a sibling sometimes never takes effect (Phase 4 correction; the earlier "always" is superseded).`` |
| S2 | `phases/phase-02/observations.md:94` | ``Sync siblings always finish and commit; async siblings are cancelled when the failure escapes.`` | ``Sync siblings are not cancelled once running, but are not guaranteed to run (Pydantic AI `run_sync`; supersedes "always finish"); async siblings are cancelled when the failure escapes.`` |
| S3 | `phases/phase-02/observations.md:110` | ``while the other sync tools committed effects later.`` | same, then append (N) |
| S4 | `phases/phase-02/partial-failure.md:4` | ``Pydantic AI `run_sync` returns after ~9 ms while siblings keep running.`` | ``Pydantic AI `run_sync` returns after ~9 ms while started siblings keep running.`` |
| S5 | `phases/phase-02/partial-failure.md:5` | ``Sync siblings: never; they finish and commit their side effects, even after the run has already returned (Pydantic AI `run_sync`).`` | ``Sync siblings: a running one is not stopped and can commit after the run has returned. It is not guaranteed to run: with Pydantic AI `run_sync` a sibling sometimes never takes effect (supersedes "never ... they finish").`` |
| S6 | `phases/phase-02/comparison.md:56` | ``returns at once; siblings finish later`` | ``returns at once; siblings usually finish later, not guaranteed`` |
| S7 | `phases/phase-02/experiments.md:320` (H8, hypothesis) | ``(they finish, side effects stay, nothing is rolled back)`` | keep; append ``[Not reliable for Pydantic AI `run_sync`; see note under Batch 4 results.]`` |
| S8 | `phases/phase-02/experiments.md:333` | finding 2 | append (N) |
| S9 | `phases/phase-02/experiments.md:349` | ``sync siblings finish **after** the run returned`` | ``sync siblings usually finish **after** the run returned (not guaranteed, see Phase 4)`` |
| S10 | `phases/phase-02/experiments.md:408` (and the timeline block below the table) | ``ok, ok (finished after return)`` | keep as the observed run; add (N) below the table |
| S11 | `tests/phase_02/test_batch4_concurrency.py:163-167` | test `test_failure_does_not_cancel_sync_siblings_and_nothing_rolls_back` | lead's change; its name and the Pydantic AI case assert the claim |
| S12 | `tests/phase_02/test_batch4_concurrency.py:170-172` | `test_pydantic_ai_sync_returns_before_siblings_finish` | check docstring/name for the same assumption; it asserts timing only `[V]` |

Related but not the same claim, no edit proposed: `CLAUDE.md:120-121`, `concurrency.md:18`, `comparison.md:58`, `experiments.md` 4.17 rows (timeout or cancel of running tools).

After the lead's test fix, add one `CLAUDE.md` gotcha: ``- Pydantic AI `run_sync`: after one batched sync tool raises, a sibling may or may not run. Assert neither.``

## 6. Status, version and advisory statements

| ID | File:line | Problem | Old text | New text |
|---|---|---|---|---|
| V1 | `ROADMAP.md:8` | Batches 1-9 exist | ``3.1 experiments not started \| 3.0 GO WITH LIMITATIONS`` | ``3.1 Batches 1-9 done (Batch 10 not started) \| 3.0 GO WITH LIMITATIONS; Batch 8 and 9 PASS WITH LIMITATIONS`` |
| V2 | `ROADMAP.md` (below the table) | "Phase 4" names two things: MCP row, and the dependency-security work in `docs/security/PHASE_4_*` | (add) | ``Note: `docs/security/PHASE_4_*` is a dependency-security phase run on 2026-12-08, not roadmap row 4. This documentation and test-hygiene pass is Phase 5 in `docs/phase-05/`, not roadmap row 5.`` |
| V3 | `README.md:9` | Batch 9 and security phase missing | ``Phase 3.1 Batches 1-8 done.`` | ``Phase 3.1 Batches 1-9 done (Batch 9: AgentDojo banking, scripted only; tau2-bench blocked). Dependency security: [docs/security/PHASE_4_FINAL_REPORT.md](docs/security/PHASE_4_FINAL_REPORT.md), PASS WITH LIMITATIONS.`` |
| V4 | `CLAUDE.md:149` | contradicts line 151 | ``Batches 1 to 8 are done;`` | ``Batches 1 to 9 are done;`` |
| V5 | `CLAUDE.md` State (after line 152) | Phase 4 and the open advisory absent (F8, F9) | (add) | ``- **Dependency security (2026-12-08):** PASS WITH LIMITATIONS, `docs/security/PHASE_4_FINAL_REPORT.md`. Locked pydantic-ai-slim 2.74.0 (Phase 1-3 results were measured on 2.62.0). Open: `anyio` 4.15.1, GHSA-g36m-r6gw-cj73 (high, no fix at scan date; no path found in the lab). Never pass a `PathLike` single command to `anyio.run_process`/`open_process`; recheck for a fix.`` |
| V6 | `phases/phase-03/README.md:3` | stale | ``Work since the last commit stays uncommitted until the Phase 3.1 gate.`` | ``(Earlier note "work stays uncommitted until the gate" is superseded: the batch work is committed.)`` |
| V7 | `phases/phase-01/README.md:28` | versions presented as current | ``key ones: langgraph 1.2.18, pydantic-ai-slim 2.62.0,`` ... ``opentelemetry-sdk 1.45.1.`` | ``key ones: langgraph 1.2.18, pydantic-ai-slim 2.74.0, langchain-openai 1.7.3, openinference-instrumentation-langchain 0.1.80, openinference-instrumentation-pydantic-ai 0.1.30, opentelemetry-sdk 1.45.2. (Phase 1 results were measured on pydantic-ai-slim 2.62.0 and opentelemetry-sdk 1.45.1.)`` |
| V8 | `phases/phase-01/README.md:24,56` | contradicts `phase-1-decision.md` (live Groq runs done) | ``Main one: live-model runs and the Langfuse export were not executed in the session that built this (no credentials available).`` | ``Superseded: live-model runs were later done on Groq. Main open one: Langfuse export is unverified (no credentials).`` For line 24 append: ``(Groq was used in later live runs; other providers remain unverified.)`` |
| V9 | `phases/phase-03/batch8-results.md:15` | versions now differ | after ``No dependency added.`` | append ``Later upgrade: Pydantic AI 2.74.0, pydantic 2.14.2; Phase 4 re-ran the Batch 8 tests (55/55 and 39/39).`` |
| V10 | `phases/phase-03/batch9-results.md:149` (and line 48 "the lab locks") | versions now differ | after the versions line | add ``Later (Phase 4) the lab lock moved to pydantic-ai-slim 2.74.0, pydantic 2.14.2, openai 3.50.0; the figures above are as run.`` |

Per-experiment "LangGraph 1.2.18 / Pydantic AI 2.62.0" headers elsewhere are correct records of what was measured. Leave them.

## 7. Batch 8 and Batch 9 guarantees and limitations

Batch 8 summary in `CLAUDE.md:128-131` matches `lab3/approvals.py` and `b8_worker.py` `[V]` (single conditional UPDATE claim, claim-holder-only completion, gate on the arguments about to be passed, allow-list of safe tools, business unique key).

| ID | File | Gap | Proposed addition |
|---|---|---|---|
| B1 | `CLAUDE.md` after line 131 | scope limits of the guarantee are not stated | ``- Batch 8 scope: single-host sqlite fixture, `PersistentDict` pickle instead of a durable saver, scripted only. A claim in `executing` cannot be revoked, and after its lease it can be re-claimed even if the approval has expired.`` `[V]` `revoke()` updates only `pending`/`approved`; `claim()` checks `expires_at` only for `approved` |
| B2 | `CLAUDE.md:151` | two Batch 9 limitations missing | after ``always report the call trace with them.`` add ``The native security check reads final state only and can miss an executed attack. All Batch 9 verdicts are from scripted models; the bridge depends on a private AgentDojo method at the pinned commit.`` `[D]` `batch9-gap-analysis.md` items 3, 6, 7 |

Counts left as recorded `[D]`: Batch 8 82 checks and 55 tests; legacy 39; Batch 9 44 checks and 19 tests (19 matches the parametrization in the test file `[V]`).

## 8. To record when the lead's changes land

- [ ] Live opt-in mechanism: exact name, T1-T9, and one command verified to skip all 17 live tests by default with a key configured.
- [ ] Sibling-claim correction: S1-S12 and the new test name or assertion.
- [ ] Final offline suite counts, if the 3 stale tests are updated (current record: 700 passed, 3 failed, 17 deselected).
- [ ] Note for the Phase 4 reports (do not edit them): `DetectLoops`/`ToolBudgets` were not found in the installed package (F4).
- [ ] Applied/rejected status for each ID above.
