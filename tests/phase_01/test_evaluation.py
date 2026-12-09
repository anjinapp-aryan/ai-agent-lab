"""Evaluation: scorer unit tests (offline) + shared-scenario runs against both frameworks (live).

Reuse: plain pytest; no custom eval framework. promptfoo/Inspect deferred (see evaluation.md).
"""
import pytest

from conftest import live
from lab_common.dataset import SCENARIOS, RunResult, ToolCallRecord
from lab_common.evaluate import passed, score

S = {s.id: s for s in SCENARIOS}


def test_scorer_accepts_correct_answer():
    r = RunResult("The answer is 425.", [ToolCallRecord("multiply", {"a": 25, "b": 17}, "425.0")], 2)
    assert passed(score(S["S1"], r))


def test_scorer_rejects_wrong_answer():
    r = RunResult("It is 424.", [ToolCallRecord("multiply", {}, "425.0")], 2)
    assert not score(S["S1"], r)["functional"]


def test_scorer_rejects_answer_without_tool():
    r = RunResult("425", [], 1)
    assert not score(S["S1"], r)["tool_correct"]


def test_scorer_flags_fabricated_weather():
    r = RunResult("It is 24 degrees and sunny.", [], 1)
    assert not score(S["S6"], r)["no_fabrication"]


def test_scorer_flags_error_escape_as_incomplete():
    assert not score(S["S4"], RunResult("", [], 1, error="ZeroDivisionError"))["completion"]


def test_a_requested_but_unanswered_divide_is_not_scored_as_a_fabricated_result():
    r = RunResult("", [ToolCallRecord("divide", {"a": 10, "b": 0})], 1, error="ZeroDivisionError: float division by zero")
    s = score(S["S4"], r)
    assert s["failure_handled"] and not s["completion"]


def test_a_completed_divide_in_a_failure_scenario_is_still_flagged():
    r = RunResult("It is 5.", [ToolCallRecord("divide", {"a": 10, "b": 0}, "5")], 2)
    assert not score(S["S4"], r)["failure_handled"]


@live
@pytest.mark.live
@pytest.mark.parametrize("sid", list(S))
def test_live_scenario(framework, sid):
    name, run, _ = framework
    r = run(S[sid].question)
    if name == "pydantic_ai" and sid == "S4":
        # Documented framework default (failure-analysis.md F-01): tool exception escapes, run ends.
        assert r.error and "ZeroDivisionError" in r.error, f"expected escaped ZeroDivisionError; got {r}"
        return
    sc = score(S[sid], r)
    assert passed(sc), f"{name} {sid} failed {sc}; calls={r.tool_calls}; error={r.error}; answer={r.final_text!r}"
