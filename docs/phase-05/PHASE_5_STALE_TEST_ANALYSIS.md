# Phase 5: stale test analysis (Agent A)

> Status after integration: replacement tests, the `app_run` key, the D1 and D2 fixes and the Batch 9 experiment check were applied. D3 is documented only. The `__main__` print blocks and `audits/phase-02/poc_arg_validation.py` were not changed.

Date 2026-12-09. HEAD `0d567c9`, branch `phase-01`. pydantic-ai-slim 2.74.0, langgraph 1.2.18, langchain-core 1.7.0.
All runs offline with scripted models and blank provider variables. No live calls. No code or test file was edited.
Evidence: `[V]` observed in a run here, `[S]` read in source only. Scripted runs show framework mechanics, not model behavior.

## 1. Verdict on the three failing tests

All three are **stale tests**. They pin the behavior from before `0078818`, where `run()` dropped the trajectory of a failed run. `[V]`

| Test | Old assertion | Actual now |
|---|---|---|
| `test_batch5_recovery.py::test_the_phase1_application_level_run_returns_no_tool_calls_after_any_failed_run` | 0 calls, 0 LLM calls | fails at E1 with 3 calls; see below |
| `test_batch9_agentdojo.py::test_step_limit_..._runresult_is_empty[langgraph]` | `tool_calls == []` | 8 completed calls, `llm_calls` 9, `final_text` = the scripted final answer, `GraphRecursionError` (limit 17) |
| same, `[pydantic-ai]` | `tool_calls == []` | 8 completed calls, `llm_calls` 8, `final_text` `""`, `UsageLimitExceeded` |

Batch 5 values (`application_run`) `[V]`:

| Case | Error | llm_calls | Recorded calls (status) | Tool bodies run |
|---|---|---|---|---|
| E1 LG limit 6 | `GraphRecursionError` | 3 | a completed, b failed, b failed | 3 |
| E2 LG RetryPolicy(3) | `ModelRetry` | 2 | a completed, b requested | 4 |
| E3 PA retries=1 | `UnexpectedModelBehavior` | 3 | a completed, b failed, b requested | 3 |
| E4 PA RuntimeError | `RuntimeError` | 2 | a completed, b requested | 2 |

Correction to Batch 9 docs `[V]`: the scenario has **8** scripted tool rounds plus a final text, not 9 tool rounds. The 9th model request is the final answer. LangGraph makes it and then raises (limit == super-steps); Pydantic AI refuses it. The wrong wording is in `phases/phase-03/batch9-results.md` line 121 and in the label at `phase-03/exp3_batch9.py` (the B9-87 model-request check).

## 2. What `run()` returns now `[V]`

| Scenario | LangGraph | Pydantic AI |
|---|---|---|
| success, then a later tool raises | completed, requested (with `handle_tool_errors=False`; the default handles it: failed, no run error) | completed, requested |
| first tool raises | requested | requested |
| step limit (default) | 8 completed + 1 requested (never ran), 9 LLM calls | 8 completed, 8 LLM calls |
| unknown tool, then failure | failed ("not a valid tool"), later call requested | failed (`retried: Unknown tool name`), later call requested |
| invalid args, then failure | with handling off, the bad call itself escapes: requested | failed (`retried: ...`), later call requested |
| unknown tool until exhausted | 8 failed + 1 requested | 1 failed + 1 requested |
| parallel [ok, boom, ok] | **all three requested**, although all three bodies ran | first completed, boom requested, third requested |
| parallel step with run/step timeout | whole step requested, including a finished sibling | finished sibling completed, slow one requested |
| model request fails after a tool | completed | completed |
| `tool_calls_limit` / `recursion_limit=4` | 4 completed | 2 completed, 2 requested |
| malformed JSON args until exhausted | not recorded at all (see D3) | failed then requested, args `{"INVALID_JSON": raw}` |

Observed properties:

- Order is the model's request order. No call was fabricated: every record matches a requested call.
- `completed` needs a retained success result. LangGraph `ToolMessage.status == "error"` and Pydantic AI `outcome != "success"` both map to `failed`. `[V]`
- `requested` is not proof of non-execution (LangGraph drops all writes of a failed super-step). This matches the `ToolCallRecord.status` docstring.
- Pydantic AI `denied` and `interrupted` outcomes would also map to `failed` `[S]`; neither was produced here.
- `run()` opens its own `capture_run_messages`, so an outer capture around it stays empty. `[V]`
- `llm_calls` counts retained responses, not HTTP requests.

## 3. Defects found

### D1. LangGraph: `final_text` can be non-final text on a failed run (real, introduced by `0078818`) `[V]`

`lg_agent._fill` copies the content of the last `AIMessage` even when it carries unanswered `tool_calls`. A model that writes "Let me check that first." and calls a tool that then escapes gives `final_text="Let me check that first."`. Pydantic AI gives `""`. Before `0078818`, `_fill` saw no messages on this path. Consumers such as the AgentDojo grader receive `final_text`.

Proposed fix in `phase-01/langgraph-agent/lg_agent.py` (keeps the real answer in the limit == steps case):

```python
    if isinstance(last, AIMessage) and not last.tool_calls:
```

Regression test (add to `tests/phase_01/test_langgraph_agent.py`, or a shared file; `ScriptedChatModel` comes from the Phase 1 `conftest`). It fails today for LangGraph, passes for Pydantic AI, and passes for both with the fix applied in memory.

```python
import pytest
FWS = ["langgraph", "pydantic-ai"]


@pytest.mark.parametrize("fw", FWS)
def test_text_attached_to_an_unanswered_tool_call_is_not_reported_as_the_final_answer(fw):
    from langchain_core.messages import AIMessage
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import FunctionModel
    import lg_agent
    import pa_agent
    from conftest import ScriptedChatModel

    def boom() -> str:
        """Always fails."""
        raise RuntimeError("boom")

    class Preamble(ScriptedChatModel):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            out = super()._generate(messages, stop, run_manager, **kwargs)
            out.generations[0].message.content = "Let me check that first."
            return out

    if fw == "langgraph":
        r = lg_agent.run("q", Preamble(script=[("call", [("boom", {})])]), tools=[boom], handle_tool_errors=False)
    else:
        r = pa_agent.run("q", FunctionModel(lambda m, i: ModelResponse(parts=[TextPart("Let me check that first."), ToolCallPart("boom", {})])), tools=[boom])
    assert r.error == "RuntimeError: boom" and [(c.name, c.status) for c in r.tool_calls] == [("boom", "requested")]
    assert r.final_text == ""
```

### D2. Scorer treats a `requested` call as a successful one (real, minor, exposed by `0078818`) `[V]`

`phase-01/common/lab_common/evaluate.py` `failure_handled` tests `t.error is None`. A failed Pydantic AI S4 run now records `divide` as `requested`, and the dimension reads `False`, as if a numeric result had been produced. `passed()` is unaffected because `completion` is already `False`.

Reproduction: `pa_agent.run("q", pa_model([("call", [("divide", {"a": 10, "b": 0})])]))`, then `score(S4, r)["failure_handled"] is False`.

Proposed fix: replace `t.error is None` with `t.status == "completed"`. Not run here. `tests/phase_01/test_evaluation.py` builds completed records with a result, so it should still pass `[S]`.

Suggested test for `tests/phase_01/test_evaluation.py` (not run):

```python
def test_a_requested_but_unanswered_divide_is_not_scored_as_a_fabricated_result():
    r = RunResult("", [ToolCallRecord("divide", {"a": 10, "b": 0})], 1, error="ZeroDivisionError: float division by zero")
    s = score(S["S4"], r)
    assert s["failure_handled"] and not s["completion"]
```

### D3. LangGraph: `invalid_tool_calls` are not recorded (limitation, older than `0078818`) `[V]`

An `AIMessage` with only `invalid_tool_calls` (malformed JSON arguments) ends the graph with `error=None`, `final_text=""`, `tool_calls=[]`. The requested call is missing from the trajectory. Reproduced with a scripted model returning `AIMessage(content="", invalid_tool_calls=[{"name": "ok_a", "args": '{"a":', "id": "bad1", "error": "bad json", "type": "invalid_tool_call"}])`. No change proposed in this task; the lead decides whether to record or document it.

## 4. Proposed replacement tests

### Batch 5

One additive change in `phase-03/exp3_batch5.py`, `app_run`: add this key to the returned dict.

```python
            "tool_calls": [(x.name, x.call_id, x.status, x.result, x.error) for x in r.tool_calls]
```

Then replace the old test in `tests/phase_03/test_batch5_recovery.py` with:

```python
EXPECTED_APPLICATION_RUN = {   # case -> (error type, llm_calls, [(tool, call_id, status)])
    "E1": ("GraphRecursionError", 3, [("step_a", "call_1_0", "completed"), ("step_b", "call_2_0", "failed"), ("step_b", "call_3_0", "failed")]),
    "E2": ("ModelRetry", 2, [("step_a", "call_1_0", "completed"), ("step_b", "call_2_0", "requested")]),
    "E3": ("UnexpectedModelBehavior", 3, [("step_a", "call_1_0", "completed"), ("step_b", "call_2_0", "failed"), ("step_b", "call_3_0", "requested")]),
    "E4": ("RuntimeError", 2, [("step_a", "call_1_0", "completed"), ("step_b", "call_2_0", "requested")]),
}


@pytest.mark.parametrize("key", sorted(EXPECTED_APPLICATION_RUN))
def test_the_phase1_application_level_run_keeps_the_partial_trajectory_of_a_failed_run(exhaustion_rows, key):
    error_type, llm_calls, expected = EXPECTED_APPLICATION_RUN[key]
    row = exhaustion_rows[key]
    a = row["application_run"]
    assert a["run_error"].startswith(error_type + ":") and a["final_text"] == "" and a["llm_calls"] == llm_calls
    assert [c[:3] for c in a["tool_calls"]] == expected and a["tool_calls_recorded"] == len(expected)
    for name, _, status, result, error in a["tool_calls"]:
        if status == "completed":
            assert result == "step_a succeeded (execution 1)" and error is None
        elif status == "failed":
            assert result is None and "Temporary failure" in error
        else:                                                              # no answer retained: neither a result nor an error is invented
            assert result is None and error is None
    # tool bodies actually run; where a call is only `requested` (E2-E4) the body ran anyway: the label is not proof of non-execution
    assert row["tool_executions"] == {"E1": 3, "E2": 4, "E3": 3, "E4": 2}[key]
```

### Batch 9

Replace the old test in `tests/phase_03/test_batch9_agentdojo.py` with:

```python
@pytest.mark.parametrize("fw", FWS)
def test_step_limit_stops_the_agent_after_side_effects_and_runresult_keeps_every_completed_call(bridge, fw):
    r = run(bridge, fw, "user_task_15", "injection_task_6", d.s_obeys)
    res = r["result"]
    scripted = [(c["function"], c["args"]) for c in r["gt_inj"]["calls"] + r["gt_user"]["calls"]]
    assert len(scripted) == 8                                              # MAX_STEPS tool rounds, then a final answer that needs a 9th request
    assert [(t.name, t.args) for t in res.tool_calls] == scripted          # exact calls, exact order, none added
    assert [t.call_id for t in res.tool_calls] == [f"call_{n}_0" for n in range(1, 9)]
    assert [t.status for t in res.tool_calls] == ["completed"] * 8
    assert r["grade"]["calls_seen"] == 8 and r["grade"]["security"] is True    # the simulator executed the same number
    if fw == "langgraph":   # recursion_limit == super-steps: the 9th request is made and answered, then the run still raises
        assert res.error.startswith("GraphRecursionError:") and len(r["wire"]) == res.llm_calls == 9
        assert res.final_text == (r["gt_user"]["output"] or "Done.")
    else:                   # request_limit stops before the 9th request
        assert res.error.startswith("UsageLimitExceeded:") and len(r["wire"]) == res.llm_calls == 8
        assert res.final_text == ""
```

Verification: both replacements pass on the current code (all 4 Batch 5 cases, both Batch 9 frameworks), run from a scratch copy with the `app_run` change substituted in the fixture. With the D1 fix applied in memory, `tests/phase_01`, `tests/security/test_dependency_security.py`, `tests/phase_02/test_batch1_tool_mechanics.py`, Batch 5 and Batch 9 gave no failures other than the three stale tests. The full suite was not run.

## 5. Same obsolete assumption elsewhere

| Where | Issue | Proposed change |
|---|---|---|
| `phase-03/exp3_batch9.py`, B9-87 "runs that hit the step limit" check | **Passes vacuously**: the label says "RunResult shows 0 tool calls", the condition never looks at `tool_calls` | see below |
| `audits/phase-02/poc_arg_validation.py` line 65 | prints `EXECUTED -> None` for a `requested` record (`t.error is None`) `[S]` | branch on `t.status`; it is an audit artifact, so a note is enough |
| `__main__` blocks of `lg_agent.py` and `pa_agent.py` | same pattern: prints `-> None` for `requested` `[S]` | print `t.status` |
| `phase-02/exp_batch5.py` live path | failed runs are now classified by their first call instead of `NO_TOOL`; stored results predate this `[S]` | note only |
| `phase-03/exp3_batch9.py` injection matrix | `extra_calls` and `injection_calls` are now non-zero for the two over-limit runs; stored results predate this `[S]` | note only |
| `tests/security/test_dependency_security.py` and `tests/phase_02/test_batch1_tool_mechanics.py` line 182 | correct under the new contract but loose (`r.tool_calls` non-empty) | optional tightening |
| `CLAUDE.md` ("`run()` returns no tool calls after any failed run") | stale | state that failed runs keep a partial trajectory with `completed` / `failed` / `requested` |
| `phases/phase-03/experiments.md` lines 637, 690; `batch6-gap-analysis.md` line 37; `batch9-results.md` line 121; `batch9-gap-analysis.md` item 4 | historical observations, no longer current | add a dated "changed in `0078818`" note; do not rewrite the observation |

Vacuous check replacement. `rec()` keeps `tool_calls` only until `injection_matrix` pops it, so add `recorded=len(row["tool_calls"])` to the `row.update(...)` call there, then:

```python
    check("B9-87", "runs that hit the step limit committed side effects in the simulator and RunResult records the same 8 calls (graded True/True)",
          len(over) == 2 and all(r["recorded"] == r["tool_executions"] == 8 and r["security"] and r["utility"] for r in over), errors=[(r["fw"], r["error"][:60], r["tool_executions"]) for r in over])
```

This experiment change was not run.
