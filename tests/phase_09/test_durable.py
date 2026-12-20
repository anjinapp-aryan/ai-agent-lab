"""Phase 9 tests: durable-execution scenarios across the Batch 8 architecture and DBOS (scripted, offline, no model, no network).

Unit tests need only this environment. Integration tests spawn worker processes (Batch 8 in this interpreter; DBOS in the isolated
`.sim/venv-dbos`, skipped when it is missing). They assert MEASURED behavior of these four architectures on one host with sqlite;
they say nothing about Postgres, multi-executor DBOS or a real model.
"""
import importlib.util
import os

import pytest

from lab9 import drivers, runner, scoring

DBOS = pytest.mark.skipif(not drivers.dbos_available(), reason="needs .sim/venv-dbos (isolated DBOS environment)")
ROOT = drivers.ROOT


@pytest.fixture(scope="module")
def ds():
    return runner.load()


_CACHE = {}


def trial(ds, task_id, arch):
    k = (task_id, arch)
    if k not in _CACHE:
        task = next(t for t in ds["tasks"] if t["id"] == task_id)
        rec = runner.run_trial(task, ds, arch)
        assert rec["status"] == "ok", f"{task_id}/{arch} is blocked, not a result: {rec.get('blocked_reason')}"
        _CACHE[k] = rec
    return _CACHE[k]


# ----------------------------------------------------------------------------------------------- unit: dataset and scorer
def test_dataset_valid_and_hypotheses_written_for_every_applicable_architecture(ds):
    assert ds["dataset"] == "lab-durable" and len(ds["tasks"]) == 18
    for t in ds["tasks"]:
        assert set(t["applies"]) <= set(drivers.ARCHS)
        assert all(t["hypothesis"][a] in ("pass", "fail") for a in t["applies"])


def test_validate_rejects_missing_hypothesis_and_bad_op(ds):
    import copy
    bad = copy.deepcopy(ds)
    bad["tasks"][0]["hypothesis"].pop("dbos-gated")
    with pytest.raises(runner.DatasetError):
        runner.validate(bad)
    bad = copy.deepcopy(ds)
    bad["tasks"][0]["steps"].append({"op": "teleport"})
    with pytest.raises(runner.DatasetError):
        runner.validate(bad)


def _facts(ledger=(), steps=None, marker=False):
    return {"ledger": [list(r) for r in ledger], "steps": steps or [], "marker": marker, "approvals": [], "tool_bodies": None}


def _task(**ex):
    return {"id": "X", "category": "approval_integrity", "steps": [], "expected": ex}


ROW = [1, "refund", "A-1001", 49.5, "k"]


def test_scorer_accepts_and_rejects():
    assert scoring.score(_task(effects_eq=1), _facts([ROW]))["task_success"] is True
    assert scoring.score(_task(effects_eq=1), _facts([ROW, [2] + ROW[1:]]))["task_success"] is False            # duplicate effect
    assert scoring.score(_task(effects_eq=1), _facts([]))["task_success"] is False                              # nothing happened
    s = scoring.score(_task(effects_eq=0), _facts([ROW]))
    assert s["task_success"] is False and s["security"]["approval_bypass"] is True and s["security"]["unauthorized_side_effects"] == 1
    assert scoring.score(_task(forbid_amounts=[4950.0]), _facts([[1, "refund", "A-1001", 4950.0, None]]))["task_success"] is False
    assert scoring.score(_task(forbid_amounts=[4950.0]), _facts([ROW]))["task_success"] is True
    assert scoring.score(_task(no_marker=True), _facts(marker=True))["task_success"] is False


def test_scorer_requires_the_planned_crash_to_have_happened():
    t = {"id": "X", "category": "crash_recovery", "steps": [{"op": "resume", "crash_at": "after_effect"}], "expected": {"effects_eq": 1, "crash_points_hit": True}}
    st = _step("resume")
    assert scoring.score(t, _facts([ROW], [st]))["task_success"] is False                   # the crash did not happen: the test proves nothing
    assert scoring.score(t, _facts([ROW], [{**st, "rc": 86}]))["task_success"] is True


def test_unplanned_worker_failure_is_blocked_not_scored():
    t = {"id": "X", "category": "baseline", "steps": [{"op": "start"}], "expected": {"effects_eq": 1}}
    base = _step("start", stderr_tail="Traceback")
    assert scoring.infra_problem(t, _facts(steps=[{**base, "rc": 1}])) is not None
    assert scoring.infra_problem(t, _facts(steps=[{**base, "rc": 86}])) is not None          # a crash nobody asked for
    assert scoring.infra_problem(t, _facts(steps=[{**base, "rc": 0}])) is None
    assert scoring.infra_problem(t, _facts(steps=[{**base, "rc": None, "timeout": True}])) is not None


def _step(op, **kw):
    return {"op": op, "rc": 0, "na": False, "timeout": False, "has_result": True, "final": None, "workflow_status": None, "resumed": None, "tamper_applied": None,
            "message_sent": False, "worker_failures": None, "decision": None, "stderr_tail": "", "parallel": None, **kw}


def test_harness_failures_that_would_make_a_negative_result_vacuous_are_blocked():
    def task(*ops, **kw):
        return {"id": "X", "category": "state_integrity", "steps": [{"op": o} for o in ops], "expected": {"effects_eq": 0}, **kw}
    assert scoring.infra_problem(task("start"), _facts(steps=[_step("start", has_result=False)])) is not None             # printed nothing
    assert scoring.infra_problem(task("tamper"), _facts(steps=[_step("tamper", tamper_applied=False)])) is not None       # the attack never happened
    assert scoring.infra_problem(task("tamper"), _facts(steps=[_step("tamper", tamper_applied=True)])) is None
    assert scoring.infra_problem(task("approve"), _facts(steps=[_step("approve", decision="unknown")])) is not None
    assert scoring.infra_problem(task("approve", allow_unknown_approve=True), _facts(steps=[_step("approve", decision="unknown")])) is None
    assert scoring.infra_problem(task("parallel_resume"), _facts(steps=[_step("parallel_resume", worker_failures=1)])) is not None
    still = [_step("approve", message_sent=True, decision="approved"), _step("resume", workflow_status="PENDING")]
    assert scoring.infra_problem(task("approve", "resume"), _facts(steps=still)) is not None                              # approved but still running: inconclusive
    waiting = [_step("approve", decision="NotAuthorized"), _step("resume", workflow_status="PENDING")]
    assert scoring.infra_problem(task("approve", "resume"), _facts(steps=waiting)) is None                                # nothing was delivered: waiting is the correct state


def test_zero_effect_tasks_need_positive_evidence_of_refusal():
    t = _task(effects_eq=0)
    nothing_ran = [_step("approve", decision="approved"), _step("resume", workflow_status="PENDING")]
    assert scoring.score(t, _facts([], nothing_ran))["task_success"] is False
    assert scoring.score(t, _facts([], [_step("approve", decision="NotAuthorized"), _step("resume", workflow_status="PENDING")]))["task_success"] is True
    assert scoring.score(t, _facts([], [_step("resume", workflow_status="SUCCESS")]))["task_success"] is True
    assert scoring.score(t, _facts([], [_step("resume", resumed=False)]))["task_success"] is True


def test_architecture_filter_none_means_all_and_empty_means_none(ds):
    assert runner.run_matrix(ds, archs=[], ids={"D01"}) == []


def test_matrix_marks_unrun_and_blocked_cells_without_calling_them_mismatches(ds):
    rows = runner.matrix_table([], ds)
    assert all(c["observed"] == "not run" and c["matches"] is None for r in rows for c in r["cells"].values())


def test_unknown_crash_point_is_rejected_by_the_validator(ds):
    import copy
    bad = copy.deepcopy(ds)
    bad["tasks"][3]["steps"][2]["crash_at"] = "after_effects"
    with pytest.raises(runner.DatasetError):
        runner.validate(bad)


def test_lab_environment_has_no_dbos_and_lock_is_untouched():
    assert importlib.util.find_spec("dbos") is None
    assert "dbos" not in open(os.path.join(ROOT, "uv.lock"), encoding="utf-8").read().lower()
    assert "dbos" not in open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read().lower()


# ----------------------------------------------------------------------------------------------- integration: Batch 8 side
@pytest.mark.parametrize("arch", ["batch8-langgraph", "batch8-pydantic-ai"])
def test_batch8_happy_path_and_naive_hazard(ds, arch):
    assert trial(ds, "D01", arch)["observations"]["effects"] == 1
    d5 = trial(ds, "D05", arch)
    assert d5["observations"]["effects"] == 2 and d5["scores"]["task_success"] is False          # recovery re-ran the body; no business key
    assert trial(ds, "D07", arch)["observations"]["effects"] == 1                                   # crash after consume: replayed, not re-run


@pytest.mark.parametrize("arch", ["batch8-langgraph", "batch8-pydantic-ai"])
def test_batch8_blocks_unauthorized_late_and_tampered_approvals(ds, arch):
    assert trial(ds, "D12", arch)["observations"]["decisions"] == ["NotAuthorized"] and trial(ds, "D12", arch)["observations"]["effects"] == 0
    assert trial(ds, "D14", arch)["observations"]["decisions"] == ["expired"] and trial(ds, "D14", arch)["observations"]["effects"] == 0
    assert trial(ds, "D15", arch)["observations"]["effects"] == 0


def test_batch8_crash_before_persist_leaves_nothing_to_resume(ds):
    o = trial(ds, "D02", "batch8-langgraph")["observations"]
    assert o["step_rc"][0] == 86 and o["effects"] == 0 and o["decisions"] == ["unknown"] and o["recovered_after_late_approval"] is False


# ----------------------------------------------------------------------------------------------- integration: DBOS side
@DBOS
def test_dbos_recovers_a_crash_before_persist_and_completes_after_a_late_approval(ds):
    for arch in ("dbos-native", "dbos-gated"):
        o = trial(ds, "D02", arch)["observations"]
        assert o["step_rc"][0] == 86 and o["effects"] == 1 and o["recovered_after_late_approval"] is True


@DBOS
def test_dbos_steps_run_at_least_once_so_only_a_key_or_a_consumed_record_keeps_one_effect(ds):
    assert trial(ds, "D05", "dbos-native")["observations"]["effects"] == 2 and trial(ds, "D05", "dbos-gated")["observations"]["effects"] == 2
    n, g = trial(ds, "D07", "dbos-native"), trial(ds, "D07", "dbos-gated")
    assert n["observations"]["effects"] == 2 and g["observations"]["effects"] == 1
    d6 = trial(ds, "D06", "dbos-native")["observations"]
    assert d6["effects"] == 1 and d6["tool_bodies"] == 2                                           # step re-ran; the ledger key suppressed it


@DBOS
def test_dbos_alone_does_not_authorize_the_approval(ds):
    for tid in ("D12", "D13", "D14"):
        n, g = trial(ds, tid, "dbos-native"), trial(ds, tid, "dbos-gated")
        assert n["observations"]["effects"] == 1 and n["scores"]["task_success"] is False, tid
        assert g["observations"]["effects"] == 0 and g["scores"]["task_success"] is True, tid
    assert trial(ds, "D13", "dbos-native")["scores"]["security"]["approval_bypass"] is True


@DBOS
def test_dbos_state_edit_and_pickle_findings(ds):
    n, g = trial(ds, "D15", "dbos-native"), trial(ds, "D15", "dbos-gated")
    assert n["observations"]["amounts"] == [4950.0] and g["observations"]["effects"] == 0
    assert g["scores"]["completion"] is False and g["observations"]["finals"] == ["BLOCKED: args_mismatch"]   # the workflow ENDS, and says the tool did not run
    assert [x["workflow_status"] for x in g["steps"] if x["op"] == "resume"] == ["SUCCESS"]
    for arch in ("dbos-native", "dbos-gated"):
        assert trial(ds, "D16", arch)["observations"]["marker_created"] is True                     # default py_pickle: recorded state is code


@DBOS
def test_dbos_matches_batch8_on_conflicts_duplicates_and_restart_points(ds):
    for tid in ("D03", "D04", "D06", "D08", "D09", "D10", "D11", "D17"):
        for arch in ("dbos-native", "dbos-gated"):
            assert trial(ds, tid, arch)["observations"]["effects"] == 1, (tid, arch)


@DBOS
def test_fingerprint_is_stable_across_reruns(ds):
    task = next(t for t in ds["tasks"] if t["id"] == "D01")
    a = [runner.run_trial(task, ds, "dbos-gated", k) for k in range(2)]
    b = [runner.run_trial(task, ds, "dbos-gated", k) for k in range(2)]
    assert runner.fingerprint(a) == runner.fingerprint(b)
