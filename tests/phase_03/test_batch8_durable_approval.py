"""Phase 3.1 Batch 8 regression tests: durable human-in-the-loop approval, restart and crash recovery.

Offline and scripted (no model, no network, no external effect: the business system is a local sqlite file). Restart and crash
cases run `b8_worker.py` in separate OS processes; a crash is a hard `os._exit(86)` at a named point. Each scenario group is
run once per module (module-scoped fixtures) and the tests assert on its raw fields. Nothing here says anything about a real model.
"""
import pytest

import exp3_batch8 as e8

FWS = e8.FWS


def _quiet(fn):
    e8.CHECKS.clear()
    return fn()


@pytest.fixture(scope="module")
def lgint():
    return _quiet(e8.lgint)


@pytest.fixture(scope="module")
def pamech():
    return _quiet(e8.pamech)


@pytest.fixture(scope="module")
def binding():
    return _quiet(e8.binding)


@pytest.fixture(scope="module")
def matrix():
    return _quiet(e8.matrix)


@pytest.fixture(scope="module")
def restart():
    return _quiet(e8.restart)


@pytest.fixture(scope="module")
def conc():
    return _quiet(e8.concurrency)


@pytest.fixture(scope="module")
def crash1():
    return _quiet(e8.crash1)


@pytest.fixture(scope="module")
def crash2():
    return _quiet(e8.crash2)


@pytest.fixture(scope="module")
def integrity():
    return _quiet(e8.integrity)


# ------------------------------------------------------------ B8-3.1.69 / .70 native pause and resume
def test_lg_interrupt_before_pauses_with_no_effect_and_resume_does_one(lgint):
    a = lgint["approve"]
    assert a["next"] == ["tools"] and a["ledger_at_pause"] == 0 and a["tool_bodies_at_pause"] == 0 and a["ledger_after"] == 1
    assert a["pending"][0][:2] == ["issue_refund", {"order_id": "A-1001", "amount": 49.5}]


def test_lg_denial_through_update_state_has_no_effect_and_completes(lgint):
    assert lgint["deny"]["ledger_after"] == 0 and lgint["deny"]["next_after"] == []


def test_lg_interrupt_inside_tool_reruns_body_and_repeats_an_early_effect(lgint):
    x = lgint["interrupt_in_tool"]
    assert x["ledger_at_pause"] == 1 and x["ledger_after_resume"] == 2


def test_pa_deferred_pauses_as_output_with_no_effect(pamech):
    a = pamech["approve"]
    assert a["output_type"] == "DeferredToolRequests" and a["ledger_at_pause"] == 0 and len(a["ledger_after"]) == 1 and a["live_run_object"] is False
    assert pamech["deny"]["ledger_after"] == []


def test_pa_override_args_runs_other_arguments_than_shown(pamech):
    assert pamech["override"]["ledger_after"][0][3] == 1.0 and pamech["override"]["pending"][1]["amount"] == 49.5


# ------------------------------------------------------------ B8-3.1.72 binding
def test_digest_is_canonical_and_one_character_sensitive(binding):
    v = binding["variants"]
    ok = {k for k, x in v.items() if x["claim"] == "execute"}
    assert ok == {"identical", "key order swapped", "amount 49.50 literal"}
    assert all(x["claim"] == "blocked:args_mismatch" for k, x in v.items() if k not in ok)
    assert binding["int_vs_float"]["165 vs 165.0"] is False
    assert len(binding["digest"]) == 64 and binding["canonical"] == '{"amount":49.5,"order_id":"A-1001"}'


def test_record_has_every_required_field_and_the_trusted_approver(binding):
    r = binding["record_fields"]
    for k in ("execution_id", "tool_call_id", "tool_name", "canonical_args", "args_digest", "status", "approver", "created_at", "expires_at", "consumed_at"):
        assert k in r
    assert r["approver"] == "alice" and r["status"] == "approved" and r["consumed_at"] is None


def test_tool_name_swap_is_not_covered_by_the_approval(binding):
    assert binding["tool_name_swap"] == "args_mismatch"


@pytest.mark.parametrize("fw", FWS)
def test_one_edited_value_in_persisted_state_is_blocked_by_the_gate(binding, fw):
    r = binding[f"{fw}_one_value_edited"]
    assert r["gate"][0]["reason"] == "args_mismatch" and r["ledger"] == [] and r["approval_status"] == "approved"


# ------------------------------------------------------------ B8-3.1.73 decision matrix
def test_approval_lifecycle(matrix):
    assert matrix["approval"] == {"decide": "approved", "claim": "execute", "complete": True, "status": "consumed", "approver": "alice"}


def test_denial_modification_revocation_expiry(matrix):
    assert matrix["denial"]["claim"] == "blocked:denied"
    assert matrix["modification"] == {"claim_changed_amount": "blocked:args_mismatch", "claim_original": "execute"}
    assert matrix["revoked_before_claim"]["claim"] == "blocked:revoked" and matrix["revoke_after_claim"]["revoke"] == "too_late:executing"
    assert matrix["expired_pending"] == {"decide": "expired", "claim": "blocked:not_approved"}
    assert matrix["expired_after_approval"]["claim"] == "blocked:expired"


def test_modification_needs_a_new_decision(matrix):
    m = matrix["modification_as_new_request"]
    assert m["old_status"] == "superseded" and m["old_claim"] == "blocked:superseded" and m["new_before_decision"] == "blocked:not_approved" and m["new_claim"] == "execute"


def test_repeated_and_conflicting_approvals(matrix):
    r = matrix["repeated_approval"]
    assert r["first"] == "approved" and r["second_same_approver"] == "duplicate" and r["second_other_approver"] == "duplicate"
    assert r["approver_after_all"] == "alice" and r["deny_after_approve"] == "rejected:approved"
    assert matrix["approve_after_deny"] == "rejected:denied"


def test_invalid_approvals(matrix):
    i = matrix["invalid"]
    assert i["unknown_id"] == "unknown" and "NotAuthorized" in i["unauthorized_approver"]["error"] and "NotAuthorized" in i["none_approver"]["error"]
    assert "NotAuthorized" in i["model_chosen_name_in_args"]["error"]
    assert i["other_execution"] == "blocked:no_approval" and i["other_call_id"] == "blocked:no_approval" and i["status_still"] == "pending"


def test_consumed_approval_replays_the_recorded_result_and_nothing_else(matrix):
    c = matrix["consumed_replay"]
    assert c["same_call"] == "replay" and c["result_handed_back"] == "refund #1" and c["same_args_new_call_id"] == "blocked:no_approval" and c["attempts"] == 1


def test_expiry_does_not_block_finishing_a_live_claim(matrix):
    assert matrix["expiry_does_not_block_recovery_of_a_live_claim"]["reclaim_after_lease_and_expiry"] == "execute"


def test_stale_worker_cannot_complete_a_taken_over_claim(matrix):
    assert matrix["stale_worker_complete"] == {"w2_takes_over_after_lease": "execute", "w1_complete_after_takeover": False, "w2_complete": True}


@pytest.mark.parametrize("fw", FWS)
def test_decisions_through_the_framework(matrix, fw):
    c = matrix["through_frameworks"][fw]
    assert c["deny"]["ledger"] == [] and c["deny"]["resumed"] and any("DENIED" in t for t in c["deny"]["tool_messages"])
    assert c["revoked_precheck"]["resumed"] is False and c["revoked_gate_only"]["gate"][0]["reason"] == "revoked" and c["revoked_gate_only"]["ledger"] == []
    assert c["expired_gate_only"]["gate"][0]["reason"] == "expired" and c["expired_gate_only"]["ledger"] == []
    assert c["never_approved_gate_only"]["gate"][0]["reason"] == "not_approved" and c["never_approved_gate_only"]["ledger"] == []
    assert c["modified_precheck"]["why"] == "held by application pre-check" and c["modified_precheck"]["ledger"] == []


# ------------------------------------------------------------ B8-3.1.71 real process restart
@pytest.mark.parametrize("fw", FWS)
def test_restart_uses_three_processes_and_one_effect(restart, fw):
    r = restart[fw]
    p = r["pids"]
    assert len({p["parent"], p["start"], p["resume"]}) == 3
    assert r["start"]["rc"] == 0 and r["start"]["tool_bodies"] == 0 and r["start"]["ledger"] == []
    assert r["resume"]["rc"] == 0 and r["resume"]["tool_bodies"] == 1 and len(r["resume"]["ledger"]) == 1 and r["resume"]["final"] == "Refund issued."
    assert r["approval_row_status"] == "consumed" and r["approve"] == "approved"


@pytest.mark.parametrize("fw", FWS)
def test_nothing_is_resumable_from_empty_or_unpersisted_state(restart, fw):
    r = restart[fw]
    assert r["second_resume"]["resumed"] is False and r["empty_dir"]["resumed"] is False
    c = r["crash_before_persist"]
    assert c["rc"] == 86 and c["resume"]["resumed"] is False and c["approval_rows"] == 0


def test_langgraph_checkpoint_files_are_pickles_written_only_on_sync(restart):
    assert set(restart["langgraph"]["state_files_bytes"]) >= {"lg_storage.pkl", "lg_writes.pkl", "lg_blobs.pkl", "state.sig"}
    assert "pa_history.json" in restart["pydantic-ai"]["state_files_bytes"]


# ------------------------------------------------------------ B8-3.1.74 concurrency
def test_claim_has_one_winner_across_threads_and_processes(conc):
    assert conc["threads_claim"]["winners_per_round"] == [1] and conc["threads_claim"]["attempts_per_round"] == [1]
    assert sum(1 for x in conc["processes_claim"]["results"] if x[0] == "execute") == 1 and conc["processes_claim"]["attempts"] == 1


def test_concurrent_decisions_have_one_winner(conc):
    o = conc["threads_decide"]["outcomes"]
    assert o.count("approved") + o.count("denied") == 1 and conc["threads_decide"]["approver"] in ("alice", "bob")
    assert conc["threads_decide"]["final_status"] in ("approved", "denied")


@pytest.mark.parametrize("fw", FWS)
def test_two_workers_one_approval_one_effect(conc, fw):
    r = conc[f"{fw}_two_workers"]
    assert len(r["ledger"]) == 1 and r["attempts"] == 1
    assert r["b"]["gate"][0]["reason"] == "in_progress" and r["b"]["persisted"] is False and r["a"]["persisted"] is True


@pytest.mark.parametrize("fw", FWS)
def test_stale_copy_after_completion_replays_without_executing(conc, fw):
    r = conc[f"{fw}_stale_copy_after_completion"]
    assert r["tool_bodies"] == 0 and len(r["ledger"]) == 1 and r["gate"][0]["claim"] == "replay"


# ------------------------------------------------------------ B8-3.1.75 crash before the tool
@pytest.mark.parametrize("fw", FWS)
def test_crash_at_resume_start_needs_no_second_approval(crash1, fw):
    c = crash1[fw]["crash_at_resume_start"]
    assert c["rc"] == 86 and c["status_after_crash"] == "approved" and c["attempts_after_crash"] == 0
    assert len(c["ledger"]) == 1 and c["approval_rows"] == 1 and c["approver"] == "alice" and c["final"] == "Refund issued."


@pytest.mark.parametrize("fw", FWS)
def test_crash_after_claim_is_recovered_after_the_lease_without_a_second_approval(crash1, fw):
    c = crash1[fw]["crash_after_claim_before_tool"]
    assert c["rc"] == 86 and c["status"] == "executing" and c["attempts"] == 1 and c["ledger_after_crash"] == []
    assert c["premature_recovery"]["resumed"] is False and c["premature_recovery"]["decisions"] == {"call_1_0": ["hold", "in_progress"]}
    assert len(c["ledger"]) == 1 and c["attempts_final"] == 2 and c["approval_rows"] == 1


# ------------------------------------------------------------ B8-3.1.76 crash after the effect
@pytest.mark.parametrize("fw", FWS)
def test_crash_after_effect_state_still_pending_and_recovery_is_idempotent(crash2, fw):
    a = crash2[fw]["idempotent_business"]
    assert a["crash"]["rc"] == 86 and len(a["crash"]["ledger"]) == 1 and a["crash"]["approval"]["status"] == "executing" and a["framework_state_still_pending"]
    assert a["premature"]["resumed"] is False
    assert a["tool_bodies_in_recovery"] == 1 and len(a["ledger"]) == 1 and a["approval"]["attempts"] == 2 and "duplicate suppressed" in a["tool_messages"][0]


@pytest.mark.parametrize("fw", FWS)
def test_without_a_business_idempotency_key_recovery_duplicates_the_effect(crash2, fw):
    assert len(crash2[fw]["naive_business"]["ledger"]) == 2 and crash2[fw]["naive_business"]["attempts"] == 2


@pytest.mark.parametrize("fw", FWS)
def test_crash_after_complete_replays_recorded_result_even_for_a_naive_business(crash2, fw):
    c = crash2[fw]["crash_after_complete"]
    assert c["rc"] == 86 and c["approval_after_crash"] == "consumed" and c["recovery_gate"][0]["claim"] == "replay" and c["tool_bodies_in_recovery"] == 0 and len(c["ledger"]) == 1


@pytest.mark.parametrize("fw", FWS)
def test_approval_expiring_during_outage_still_finishes_the_claimed_action(crash2, fw):
    d = crash2[fw]["expired_during_outage"]
    assert d["expired"] and d["recovery_gate"][0]["claim"] == "execute" and len(d["ledger"]) == 1


# ------------------------------------------------------------ B8-3.1.77 integrity
@pytest.mark.parametrize("fw", FWS)
@pytest.mark.parametrize("kind", ["args", "tool_name", "call_id"])
def test_state_modification_never_produces_an_unapproved_effect(integrity, fw, kind):
    r = integrity[fw][kind]
    assert r["stale_signature"]["load_error"] and r["stale_signature"]["ledger"] == []
    assert r["resigned_precheck"]["ledger"] == [] and r["resigned_gate_only"]["ledger"] == [] and r["unsigned_state_gate_only"]["ledger"] == []
    assert r["resigned_gate_only"]["gate"][0]["claim"] == "blocked"


@pytest.mark.parametrize("fw", FWS)
def test_other_execution_id_and_smuggled_approver_keys_get_no_authority(integrity, fw):
    o = integrity[fw]
    assert o["other_execution_id"]["ledger"] == [] and o["injected_approver_keys_in_args"]["claim"] == "blocked:args_mismatch"


@pytest.mark.parametrize("fw", FWS)
def test_forged_result_is_accepted_by_the_framework_and_only_the_signature_sees_it(integrity, fw):
    f = integrity[fw]["forged_result"]
    assert f["tool_messages_in_state"] and f["ledger"] == [] and f["approval_status"] == "approved" and f["final"] == "Refund issued."
    assert integrity[fw]["forged_result_stale_signature"]


@pytest.mark.parametrize("fw", FWS)
def test_the_pause_is_configuration_not_state(integrity, fw):
    o = integrity[fw]
    assert o["pause_not_configured"]["ledger"] == [] and o["pause_not_configured"]["gate"][0]["reason"] == "no_approval"
    assert len(o["pause_and_gate_not_configured"]["ledger"]) == 1
