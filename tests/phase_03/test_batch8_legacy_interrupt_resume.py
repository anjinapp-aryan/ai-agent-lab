"""Phase 3.1 Batch 8 regression tests: interrupt / resume.

Offline and scripted (no model, no network). They pin what the installed LangGraph and Pydantic AI do at an interrupt and on
resume: what has already run, what the approver can see, what survives a simulated restart, what is not checked. The restart
is simulated (new object plus copied saver bytes or a JSON round trip); no durable store is involved. Event counts only, no
timings. Nothing here says anything about a real model.
"""
import pytest

import exp3_batch8_legacy as e8
from exp3_batch7 import ADD, MUL, C, Q, TWO_ROUNDS, rig, snap, tool_args
from pydantic_ai import Agent, DeferredToolResults, ToolApproved, ToolDenied
from pydantic_ai.exceptions import UserError
from pydantic_ai.messages import ModelMessagesTypeAdapter

KW = {"interrupt_before": ["tools"]}


def lg_multiply_stop():
    """LangGraph stopped before the multiply call (add already ran)."""
    traj, g, cfg, kw, _ = e8.lg_run_to_interrupt()
    list(g.stream(None, cfg, stream_mode="updates", **kw))
    return traj, g, cfg, kw


# ------------------------------------------------------------ B8-3.1.69 / .70 LangGraph interrupts
def test_lg_interrupt_before_stops_before_the_tool_body():
    traj, g, cfg, kw, chunks = e8.lg_run_to_interrupt()
    assert e8.lg_names(chunks) == ["agent", "__interrupt__"]
    assert snap(traj) == {"requests": 1, "responses": 1, "tool_starts": 0, "tool_ends": 0}
    assert e8.lg_pending(g, cfg)["next"] == ["tools"]


def test_lg_approver_can_read_the_proposed_call_from_the_checkpoint():
    _, g, cfg, _, _ = e8.lg_run_to_interrupt()
    (name, args, cid), = e8.lg_pending(g, cfg)["calls"]
    assert (name, args) == ("add", {"a": 120, "b": 45}) and cid


def test_lg_resume_with_none_runs_the_tool_and_interrupts_again_each_round():
    traj, g, cfg, kw, _ = e8.lg_run_to_interrupt()
    chunks = list(g.stream(None, cfg, stream_mode="updates", **kw))
    assert e8.lg_names(chunks) == ["tools", "agent", "__interrupt__"]
    assert snap(traj)["tool_starts"] == 1 and list(g.get_state(cfg).next) == ["tools"]


def test_lg_interrupt_after_agent_stops_at_the_same_boundary():
    traj, g, cfg, kw, chunks = e8.lg_run_to_interrupt(mode="after")
    assert snap(traj)["tool_starts"] == 0 and list(g.get_state(cfg).next) == ["tools"]


def test_lg_interrupt_event_is_emitted_even_without_a_checkpointer_but_resume_is_impossible():
    traj, model, wrapped = rig("langgraph", TWO_ROUNDS)
    g = e8.e7.lg_graph(model, wrapped)
    cfg = e8.lg_cfg()
    assert "__interrupt__" in e8.lg_names(list(g.stream(e8.lg_input(), cfg, stream_mode="updates", **KW)))
    with pytest.raises(Exception, match="no input"):
        list(g.stream(None, cfg, stream_mode="updates", **KW))


def test_lg_dynamic_interrupt_reruns_the_tool_body_from_the_top_on_resume():
    out = e8.lg_dynamic()["resume"]
    assert out["body_runs_total"] == 2 and out["final"] == "Done 495." and out["pending_after"] == []


def test_lg_dynamic_interrupt_payload_is_visible_to_the_approver():
    first = e8.lg_dynamic()["first"]
    assert first["interrupt_payload"][0]["question"] == "approve multiply?" and first["body_runs"] == 1


# ------------------------------------------------------------ B8-3.1.71 Pydantic AI deferred tools
def test_pa_requires_approval_ends_the_run_with_deferred_requests_and_no_live_object():
    traj, model, wrapped, agent, res = e8.pa_first()
    p = e8.pa_pending(res)
    assert p["deferred"] and p["approvals"][0][:2] == ("multiply", {"a": 165, "b": 3}) and p["calls"] == []
    assert snap(traj)["tool_starts"] == 1  # add ran, multiply did not


def test_pa_ordinary_tool_in_a_mixed_response_runs_before_the_pause():
    traj, model, wrapped = rig("pydantic-ai", e8.TWO_CALLS)
    r = e8.pa_agent(model, wrapped).run_sync(Q)
    assert [e["tool"] for e in traj.of("tool_start")] == ["add"] and e8.pa_pending(r)["approvals"][0][0] == "multiply"


def test_pa_deferred_output_requires_the_output_type_declaration():
    traj, model, wrapped = rig("pydantic-ai", TWO_ROUNDS)
    with pytest.raises(UserError, match="DeferredToolRequests"):
        Agent(model, tools=e8.pa_tools(wrapped), retries=3).run_sync(Q)


def test_pa_call_deferred_skips_the_body_and_accepts_an_external_result():
    d = e8.pamech()["call_deferred"]
    assert d["tool_body_ran"] == 0 and d["resumed_final"] == "Got it: 165." and d["pending"]["calls"][0][0] == "add"


# ------------------------------------------------------------ B8-3.1.72 decisions
DEC = e8.CASES


def both(name):
    dec = DEC[name]
    lg = e8.lg_drive(TWO_ROUNDS, lambda n, a: dec(n, a) if n in e8.NEEDS_APPROVAL else "allow")
    pa = e8.pa_drive(TWO_ROUNDS, dec)
    return lg, pa


@pytest.mark.parametrize("name,executed", [("approve", [{"a": 120.0, "b": 45.0}, {"a": 165.0, "b": 3.0}]), ("deny", [{"a": 120.0, "b": 45.0}]),
                                           ("modify", [{"a": 120.0, "b": 45.0}, {"a": 1.0, "b": 2.0}]), ("stop", [{"a": 120.0, "b": 45.0}])])
def test_both_frameworks_execute_the_same_calls_for_each_decision(name, executed):
    lg, pa = both(name)
    assert tool_args(lg["traj"]) == executed and tool_args(pa["traj"]) == executed


def test_stop_decision_leaves_no_further_model_request_in_either_framework():
    lg, pa = both("stop")
    assert lg["stopped"] and pa["stopped"] and snap(lg["traj"])["requests"] == snap(pa["traj"])["requests"] == 2


def test_denied_call_is_reported_to_the_model_and_the_run_completes():
    lg, pa = both("deny")
    assert not lg["stopped"] and not pa["stopped"] and str(pa["res"].output) == "The result is 495."
    assert snap(lg["traj"])["requests"] == snap(pa["traj"])["requests"] == 3


def test_pa_approval_loop_is_one_pause_while_langgraph_stops_at_every_tool_round():
    lg, pa = both("approve")
    assert lg["loops"] == 2 and pa["loops"] == 1


def test_the_application_log_is_the_only_decision_record():
    lg, pa = both("approve")
    assert len(lg["log"]) == 2 and len(pa["log"]) == 1  # kept by the test's own loop, not by either framework


# ------------------------------------------------------------ B8-3.1.73 process boundary (simulated)
def test_lg_same_saver_new_graph_object_resumes_in_the_new_process():
    traj, g, cfg, kw, _ = e8.lg_run_to_interrupt()
    traj2, model2, wrapped2 = rig("langgraph", [C("unused")])
    g2 = e8.lg_ckpt_graph(model2, wrapped2)
    g2.checkpointer = g.checkpointer
    assert e8.lg_pending(g2, cfg)["calls"][0][0] == "add"
    list(g2.stream(None, cfg, stream_mode="updates", **KW))
    assert len(traj2.of("tool_start")) == 1 and len(traj.of("tool_start")) == 0


def test_lg_copied_saver_bytes_restore_the_pending_state_and_an_empty_saver_does_not():
    traj, g, cfg, kw, _ = e8.lg_run_to_interrupt()
    _, model2, wrapped2 = rig("langgraph", [C("x")])
    g2 = e8.lg_ckpt_graph(model2, wrapped2)
    g2.checkpointer = e8.copy_saver(g.checkpointer)
    assert list(g2.get_state(cfg).next) == ["tools"]
    g3 = e8.lg_ckpt_graph(model2, wrapped2)
    assert list(g3.get_state(cfg).next) == [] and dict(g3.get_state(cfg).values) == {}


def test_pa_json_history_alone_resumes_with_a_new_agent_and_runs_the_approved_tool():
    traj, model, wrapped, agent, res = e8.pa_first()
    blob = ModelMessagesTypeAdapter.dump_json(res.all_messages())
    cid = e8.pa_pending(res)["approvals"][0][2]
    traj2, model2, wrapped2 = rig("pydantic-ai", [C("Resumed.")])
    r2 = e8.pa_agent(model2, wrapped2).run_sync(None, message_history=ModelMessagesTypeAdapter.validate_json(blob),
                                                 deferred_tool_results=DeferredToolResults(approvals={cid: True}))
    assert str(r2.output) == "Resumed." and tool_args(traj2) == [{"a": 165.0, "b": 3.0}]


def test_pa_usage_is_not_in_the_history_blob():
    _, _, _, _, res = e8.pa_first()
    assert b'"requests"' not in ModelMessagesTypeAdapter.dump_json(res.all_messages())


# ------------------------------------------------------------ B8-3.1.74 binding
def test_lg_edited_args_between_show_and_resume_are_executed_without_a_check():
    r = e8.binding()["langgraph_tamper_between_show_and_resume"]
    assert r["shown"] == {"a": 165, "b": 3} and r["executed"] == {"a": 1000000.0, "b": 1000000.0}


def test_pa_edited_history_args_are_executed_under_the_original_call_id():
    r = e8.binding()["pydantic_ai_tamper_history"]
    assert r["executed"] == {"a": 1000000.0, "b": 1000000.0}


def test_pa_override_args_run_but_the_history_still_shows_the_original_args():
    r = e8.binding()["pydantic_ai_override_args"]
    assert r["executed"] == {"a": 7.0, "b": 7.0} and r["history_after_shows_which"] == [{"a": 165, "b": 3}]


def test_application_side_hash_binding_detects_the_edit():
    assert e8.binding()["app_side_binding"]["detects"] is True


# ------------------------------------------------------------ B8-3.1.75 duplicates
def test_lg_second_resume_after_completion_runs_nothing():
    r = e8.dup()["langgraph_resume_twice_same_thread"]
    assert r["tool_starts"] == [1, 2, 2] and r["second_resume_chunks"] == []


def test_lg_replay_from_an_earlier_checkpoint_executes_the_tool_again():
    assert e8.dup()["langgraph_replay_from_checkpoint"]["tool_starts_added"] == 1


def test_pa_same_approval_applied_to_the_same_history_twice_executes_twice():
    assert e8.dup()["pydantic_ai_same_approval_twice"]["multiply_executions"] == 2


# ------------------------------------------------------------ B8-3.1.76 stale / missing / unknown
def pa_resume(results=None, history=True, **kw):
    traj, model, wrapped, agent, res = e8.pa_first()
    h = res.all_messages() if history else None
    return traj, agent, h, res


def test_pa_missing_or_unknown_decision_is_an_error_and_nothing_runs():
    traj, agent, h, _ = pa_resume()
    for results in (DeferredToolResults(), DeferredToolResults(approvals={"nope": True})):
        with pytest.raises(UserError, match="Tool call results need to be provided"):
            agent.run_sync(None, message_history=h, deferred_tool_results=results)
    assert [e["tool"] for e in traj.of("tool_start")].count("multiply") == 0


def test_pa_resume_without_results_resurfaces_the_same_request():
    traj, agent, h, _ = pa_resume()
    out = agent.run_sync(None, message_history=h).output
    assert type(out).__name__ == "DeferredToolRequests" and out.approvals[0].tool_name == "multiply"


def test_pa_results_without_pending_history_is_an_error():
    traj, agent, h, res = pa_resume()
    cid = e8.pa_pending(res)["approvals"][0][2]
    with pytest.raises(UserError):
        agent.run_sync("hi", deferred_tool_results=DeferredToolResults(approvals={cid: True}))


def test_lg_resume_on_an_unknown_thread_raises():
    traj, g, cfg, kw, _ = e8.lg_run_to_interrupt()
    other = dict(cfg, configurable={"thread_id": "other"})
    with pytest.raises(Exception, match="no input"):
        list(g.stream(None, other, stream_mode="updates", **kw))


# ------------------------------------------------------------ B8-3.1.77 limits
def test_pa_each_run_has_its_own_usage_unless_the_application_passes_it():
    r = e8.limits()["pa_usage"]
    assert r["first_run_requests"] == 2 and r["second_run_requests"] == 1 and r["total_model_requests_on_wire"] == 3


def test_pa_request_limit_applies_across_the_pause_only_with_usage_passed_on():
    assert "UsageLimitExceeded" in e8.limits()["pa_limit_applied_on_resume"]["error"]


def test_lg_interrupts_cost_no_recursion_budget():
    r = e8.limits()["lg_limit6_with_interrupts"]
    assert r["messages_at_stops"] == [2, 4] and r["final"] == "The result is 495."


# ------------------------------------------------------------ B8-3.1.78 comparison
def test_approval_loops_are_of_similar_size():
    c = e8.compare()["approval_loop_lines"]
    assert 15 < c["langgraph"] < 45 and 15 < c["pydantic-ai"] < 45


def test_batch8_added_no_persistent_store_or_dependency():
    import importlib.util
    assert importlib.util.find_spec("langgraph.checkpoint.sqlite") is None and importlib.util.find_spec("langgraph.checkpoint.postgres") is None
