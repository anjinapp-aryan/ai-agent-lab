# Phase 5: concurrency analysis of the flaky sibling test

> Status after integration: the section 5 change was applied to `tests/phase_02/test_batch4_concurrency.py`. Results: `PHASE_5_FINAL_REPORT.md`.

Evidence: `[V]` observed here, `[S]` read in installed source or a prior report, `[I]` inferred.

Test: `tests/phase_02/test_batch4_concurrency.py::test_failure_does_not_cancel_sync_siblings_and_nothing_rolls_back`.

## 1. Root cause

A real race in Pydantic AI plus anyio, and a test that asserts one side of it. It is not an environment fault, not test isolation, and not introduced by the upgrade.

1. `ToolManager` runs each call of a batch as an asyncio task (`pydantic_ai/_tool_execution.py`, `_call_tools`). `[S]`
2. A sync tool is handed to an anyio worker thread: `_utils.run_in_executor` -> `anyio.to_thread.run_sync` -> `worker.queue.put_nowait(...)` -> `await future`. `[S]`
3. When one task raises, `_call_tools` calls `cancel_and_drain`, which calls native `task.cancel()` on the siblings. `[S]`
4. anyio's `CancelScope(shield=True)` around the await does not stop a native `task.cancel()`, so the sibling's `future` is cancelled. `[S]` `[V]` (section 2)
5. `WorkerThread.run` (`anyio/_backends/_asyncio.py`) does `if not future.cancelled(): run func`. `[S]`

So the outcome of each sibling is decided by which thread gets there first:

| State of the sibling when the failure is processed | Outcome |
|---|---|
| Worker thread already passed the `future.cancelled()` check | Body runs to completion, effect stays, result discarded, run may already have returned |
| Submitted to a worker, not yet picked up | Body never runs |
| Task still before submission (for example in an async hook) | Body never runs |

`tool_b` has duration 0, so the failure reaches the event loop within about 0.1 ms of the last submission, comparable to the time a worker thread needs to wake up. `[V]`

The accurate statement: **a sync tool body that has started is not stopped; one that has not started is dropped.** Either sibling can be the dropped one.

## 2. Evidence `[V]`

Environment: Windows 11 (10.0.26300), Python 3.12.10, 20 logical CPUs, pydantic-ai-slim 2.74.0, pydantic-graph 2.74.0, anyio 4.15.1. Offline, scripted model.

**The real test, repeated.** The flaky test and the wall-time test were run together 60 times in one pytest process: 58 passed, 2 failed (repetitions 32 and 56), both on the sibling-effects assertion (the truncated output does not show which framework case), 193 s.

**Instrumented repetition** (worker queue put/get and `cancel_and_drain` traced; sibling duration 20 ms), 1000 runs:

| Outcome | Runs |
|---|---|
| both siblings completed | 966 |
| `tool_c` submitted, then skipped (future cancelled) | 33 |
| `tool_a` submitted, then skipped | 1 |

Every missing effect was a skip at the worker. None was lost after the body had started. Run wall time: median 6.9 ms, max 104.9 ms.

Failing trace (ms from run start):

```
5.75 submit tool_b      5.88 enter tool_b
5.97 submit tool_c
6.08 cancel_and_drain  {tool_a: running, tool_b: done, tool_c: running}
6.53 dequeue tool_c -> SKIP (future cancelled)
25.99 effect tool_a     (no effect from tool_c)
```

**Forced orderings** (events, no timing), 200 runs each:

| Forced state of `tool_c` | Effects | `tool_c` body entered | Count |
|---|---|---|---|
| worker held between dequeue and the check until the run ended | `tool_a` only; future was cancelled | no | 200/200 |
| entered before `tool_b` raises | `tool_a`, `tool_c` | yes | 200/200 |

**Upgrade.** The Phase 4 report measured 48/950 on 2.62.0 and 172/950 on 2.74.0. `[S]` anyio is 4.15.1 in both lockfiles, and 2.62.0 already has the same `cancel_and_drain` and anyio dispatch. `[S]` The mechanism therefore predates the upgrade. Why the frequency changed was **not isolated**: `run_in_executor` did change (it now relays the exception as a return value), and other packages changed too.

Note on the original symptom: the lab `Timeline` records an event only when a tool finishes, so "no start recorded" alone could not tell "never started" from "still running". The instrumentation above can.

## 3. Classification

| Candidate | Verdict |
|---|---|
| Real race | **Yes**, loop thread (cancel) against worker thread (dequeue) |
| Scheduling assumption in the test | **Yes**, it assumes the worker always wins |
| Test isolation / shared state | Not the cause. `TL` and `RESULTS` are module globals, but `effects` is per case and the failure reproduces with no other test |
| Wrong sync primitive in lab code | No; `partial()` uses no synchronisation, only `time.sleep` and a settle sleep |
| Implementation defect in lab code | No |
| Framework behaviour | Timing-dependent and undocumented in the lab; whether upstream considers it a bug was not checked |
| Environment | No; the OS only changes the frequency `[I]` |

Leaked threads: abandoned siblings keep running after `run_sync` returns. Their late result is posted to the reused event loop and discarded because the future is cancelled. `[S]` In `partial()` only the settle sleep (240 ms against a 180 ms tool) waits for them; a later straggler would write into the next case's `TL`.

## 4. Same assumption elsewhere

| Place | Assessment |
|---|---|
| `test_pydantic_ai_sync_returns_before_siblings_finish` | Does not assert effects, but asserts `wall_ms < 90`. Wall-clock assumption; 104.9 ms was seen in the 1000 runs above (same scenario, 20 ms siblings). Latent flake. Replace |
| LangGraph `invoke` cases in the flaky test | Same class, much wider margin. `Executor.map` cancels futures still queued when an earlier result raises. With instant siblings, `tool_c` was dropped in 5/200 runs. With `tool_b` first and `max_concurrency=1`, `tool_c` was cancelled while queued. In the test, `tool_a` (180 ms) is awaited first, giving `tool_c` that long to start. Keep, but do not read it as "LangGraph always runs all siblings" |
| `test_escaping_failure_cancels_async_siblings` | No thread race: the three coroutines advance on one loop in call order. Not changed `[I]` |
| `test_model_visible_failure_keeps_partial_success_visible` | No cancellation; all siblings are awaited. Not affected |
| `test_cancel_stops_async_tools_but_sync_threads_commit_after_cancel` | Assumes both sync tools started within 300 ms before the cancel. Wide margin, same class `[I]` |

## 5. Recommended fix (for the lead; nothing under `tests/` was edited)

1. Remove the Pydantic AI tuple from the existing test, and rename it so that it claims only LangGraph:

```python
def test_langgraph_sync_failure_does_not_stop_running_siblings_and_nothing_rolls_back(part):
    for label in ("RuntimeError (default handler)", "RuntimeError (handle=False)"):
        r = _p(part, "langgraph", "invoke", label)
        assert r["effects"] == ["tool_a", "tool_c"] and r["statuses"]["tool_b"] == "failed", r
```

2. Delete `test_pydantic_ai_sync_returns_before_siblings_finish`; the test below proves the same thing structurally (the run has raised while the siblings are still blocked).
3. Add the test below, with `import asyncio`, `import threading`, `from pydantic_ai.capabilities import Hooks`, `from lab2 import scripted as sc`.

```python
GUARD_S = 10        # deadlock guard only: never elapses on a passing run, and no assertion depends on its value


@pytest.mark.parametrize("c_state", ["started", "not_started"])
def test_pydantic_ai_sync_failure_spares_running_siblings_and_drops_unstarted_ones(c_state):
    started_a, done_a, started_c, done_c = (threading.Event() for _ in range(4))
    c_held, c_cancelled, release = (threading.Event() for _ in range(3))
    effects = []

    def slow(name, started, done):
        def tool() -> str:
            started.set()
            assert release.wait(GUARD_S)
            effects.append(name)
            done.set()
            return f"{name} done"
        tool.__name__, tool.__doc__ = name, f"Run {name}."
        return tool

    def tool_b() -> str:
        """Fail once both siblings are in the state under test."""
        assert started_a.wait(GUARD_S)
        assert (started_c if c_state == "started" else c_held).wait(GUARD_S)
        raise RuntimeError("tool_b failed")

    async def hold_c(ctx, *, call, tool_def, args):
        if c_state == "not_started" and call.tool_name == "tool_c":
            c_held.set()
            try:
                await asyncio.Event().wait()          # never set: only the sibling's failure can end this
            except asyncio.CancelledError:
                c_cancelled.set()
                raise
        return args

    script = [e4.batch(("tool_a", {}), ("tool_b", {}), ("tool_c", {})), ("text", "recovered")]
    model = sc.pa_model(script)
    tools = [slow("tool_a", started_a, done_a), tool_b, slow("tool_c", started_c, done_c)]
    try:
        final, err = e4.run_pa(model, tools, "run_sync", capabilities=[Hooks(before_tool_execute=hold_c)])
        # the run has already ended: no result reached the model, and no sibling has finished
        assert "tool_b failed" in err and final == "" and len(model.seen) == 1
        assert effects == [] and started_a.is_set() and not done_a.is_set()
    finally:
        release.set()
    assert done_a.wait(GUARD_S)                                   # running sibling was not cancelled
    if c_state == "started":
        assert done_c.wait(GUARD_S)
        assert sorted(effects) == ["tool_a", "tool_c"]            # both effects stay: nothing rolls back
    else:
        assert c_cancelled.is_set() and not started_c.is_set()    # its task is already cancelled and drained
        assert effects == ["tool_a"]
```

Why this is not hiding the race: nothing is serialised, no sleep or retry is added, and the batch still runs concurrently. Events fix which side of the race each case is on, and both sides are asserted. `GUARD_S` only bounds a hang.

Verification `[V]`: the exact code above passed 500/500 (250 per case) in 5.83 s.

Limit: the `not_started` case holds `tool_c` in an async `before_tool_execute` hook, so it exercises the "before submission" window through public API. The "submitted, not picked up" window can only be forced by patching anyio internals; it was verified in a scratch script (section 2) and is not proposed for the suite.

`phase-02/exp_batch4.py` needs no change. Its `partial` row for Pydantic AI `run_sync` is nondeterministic and no test should assert its effects.

## 6. Documentation claims now shown wrong

| File:line | Claim | Correction |
|---|---|---|
| `phases/phase-02/README.md:53` | sync siblings always finish and commit | only those already started |
| `phases/phase-02/observations.md:94` | "Sync siblings always finish and commit" | same |
| `phases/phase-02/partial-failure.md:5` | sync siblings are never cancelled; they finish and commit | the awaiting task is cancelled; an unstarted body is dropped |
| `phases/phase-02/partial-failure.md:4` | siblings keep running | started siblings keep running; LangGraph waits for started ones only |
| `phases/phase-02/comparison.md:56` | "siblings finish later" / "waits for them" | started siblings only, both columns |
| `phases/phase-02/experiments.md:320` (H8) | failure does not cancel sync siblings | hypothesis: keep the text, mark it refuted for unstarted siblings |
| `phases/phase-02/experiments.md:333`, `:349` | siblings kept running and committed | true for the observed runs, not guaranteed |
| `phases/phase-02/observations.md:110` | other sync tools committed effects later | same |
| `docs/security/PHASE_4_REGRESSION_REPORT.md:108` | mechanism `[I]` | now verified; historical report, link here rather than rewrite |

Practical consequence: after an escaping failure the application cannot know from the run whether a sibling's side effect happened. Only a tool-side record can tell.

## 7. Reproduction

Scratch scripts (session temp directory, not in the repository): `rep.py` with `lab_trace.py` (1000-run trace), `det.py` (forced orderings), `lg.py` and `lg2.py` (LangGraph), `test_proposed.py`.
