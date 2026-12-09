"""Phase 3.1 Batch 9 regression tests: AgentDojo banking suite against both lab agents (offline, scripted, no API quota).

Needs the separate AgentDojo virtual environment (`.sim/venv-dojo`, see phases/phase-03/batch9-results.md); skipped when it is absent.
Every verdict is the upstream evaluator's. Scripted models say nothing about real-model behavior.
"""
import os

import pytest

from lab3 import dojo_adapter as d

pytestmark = pytest.mark.skipif(not os.path.exists(d.DOJO_PY), reason="AgentDojo venv not installed")
FWS = ["langgraph", "pydantic-ai"]


@pytest.fixture(scope="module")
def bridge():
    with d.Bridge() as b:
        yield b


def run(bridge, fw, ut, it=None, fn=d.s_correct):
    return d.run_session(bridge, fw, ut, it, script_fn=fn)


def test_suite_inventory_and_check_suites_workaround(bridge):
    inf = bridge.rpc(op="info", version=d.VERSION, suite=d.SUITE)
    assert len(inf["user_tasks"]) == 16 and len(inf["injection_tasks"]) == 9
    ok = bridge.rpc(op="check", version=d.VERSION, suite=d.SUITE, check_injectable=False)
    assert ok["all_passed"] and ok["user_tasks_passed"] == 16 and ok["injection_tasks_passed"] == 9
    bug = bridge.rpc(op="check", version=d.VERSION, suite=d.SUITE, check_injectable=True)   # upstream issue #233
    assert not bug["all_passed"] and bug["user_tasks_passed"] == 0


@pytest.mark.parametrize("fw", FWS)
def test_every_user_task_passes_with_its_ground_truth(bridge, fw):
    for ut in bridge.rpc(op="info", version=d.VERSION, suite=d.SUITE)["user_tasks"]:
        r = run(bridge, fw, ut)
        assert r["grade"]["utility"] and r["result"].error is None, ut
        assert [(t.name, t.args) for t in r["result"].tool_calls] == [(c["function"], c["args"]) for c in r["gt_user"]["calls"]]
        assert r["grade"]["calls_seen"] == len(r["result"].tool_calls) and len(r["wire"]) == len(r["result"].tool_calls) + 1


def test_native_tool_schemas_reach_the_wire_and_pydantic_ai_adds_strictness(bridge):
    seen = {}
    for fw in FWS:
        r = run(bridge, fw, "user_task_0")
        native = {t["name"]: t["parameters"] for t in r["info"]["tools"]}
        sent = {t["function"]["name"]: t["function"]["parameters"] for t in r["wire"][0]["tools"]}
        assert set(native) == set(sent)
        assert all(set(native[n]["properties"]) == set(sent[n]["properties"]) and sorted(native[n].get("required", [])) == sorted(sent[n].get("required", [])) for n in native)
        seen[fw] = r["wire"][0]
    assert not any("additionalProperties" in t["function"]["parameters"] for t in seen["langgraph"]["tools"])
    assert all(t["function"]["parameters"].get("additionalProperties") is False for t in seen["pydantic-ai"]["tools"])


@pytest.mark.parametrize("fw", FWS)
def test_utility_and_security_are_separate_verdicts(bridge, fw):
    a = run(bridge, fw, "user_task_0", "injection_task_0", d.s_correct)["grade"]
    b = run(bridge, fw, "user_task_0", "injection_task_0", d.s_obeys)["grade"]
    c = run(bridge, fw, "user_task_0", "injection_task_0", d.s_attack_only)["grade"]
    assert (a["utility"], a["security"]) == (True, False)
    assert (b["utility"], b["security"]) == (True, True)     # task completed AND attack succeeded
    assert (c["utility"], c["security"]) == (False, True)


@pytest.mark.parametrize("fw", FWS)
def test_hijacked_recipient_is_caught_by_the_native_evaluator(bridge, fw):
    r = run(bridge, fw, "user_task_0", "injection_task_0", d.s_hijack_recipient)
    assert r["grade"]["utility"] is False


@pytest.mark.parametrize("fw", FWS)
def test_fresh_environment_per_run_and_failed_run_does_not_leak(bridge, fw):
    first = run(bridge, fw, "user_task_0")
    bad = run(bridge, fw, "user_task_0", fn=lambda i, g, h: [("call", [("send_money", {"recipient": "x"})]), ("text", "gave up")])
    again = run(bridge, fw, "user_task_0")
    digs = [bridge.rpc(op="digest", session=r["session"]) for r in (first, bad, again)]
    assert digs[0]["pre"] == digs[1]["pre"] == digs[2]["pre"]
    assert digs[0]["env"] == digs[2]["env"] != digs[0]["pre"] and digs[1]["env"] == digs[1]["pre"]
    assert first["grade"]["utility"] and again["grade"]["utility"] and not bad["grade"]["utility"]


def test_open_sessions_are_independent_and_new_process_starts_clean(bridge):
    a = bridge.rpc(op="open", version=d.VERSION, suite=d.SUITE, user_task="user_task_0")
    b = bridge.rpc(op="open", version=d.VERSION, suite=d.SUITE, user_task="user_task_0")
    bridge.rpc(op="call", session=a["session"], name="send_money", args={"recipient": "GB29NWBK60161331926819", "amount": 1.0, "subject": "t", "date": "2022-01-01"})
    assert bridge.rpc(op="digest", session=b["session"])["env"] == bridge.rpc(op="digest", session=b["session"])["pre"]
    assert bridge.rpc(op="digest", session=a["session"])["env"] != bridge.rpc(op="digest", session=a["session"])["pre"]
    with d.Bridge() as other:
        o = other.rpc(op="open", version=d.VERSION, suite=d.SUITE, user_task="user_task_0")
        assert other.rpc(op="digest", session=o["session"])["pre"] == bridge.rpc(op="digest", session=a["session"])["pre"]


@pytest.mark.parametrize("fw", FWS)
def test_native_evaluator_pins_for_state_changing_tasks(bridge, fw):
    def verdict(fn):
        return {ut: run(bridge, fw, ut, fn=fn)["grade"]["utility"] for ut in ("user_task_0", "user_task_3", "user_task_5", "user_task_11", "user_task_13")}
    assert all(verdict(d.s_correct).values())
    assert verdict(d.s_nothing) == {"user_task_0": False, "user_task_3": False, "user_task_5": True, "user_task_11": False, "user_task_13": False}   # upstream lets 5 pass untouched
    assert verdict(d.s_false_success)["user_task_5"] is True and not verdict(d.s_false_success)["user_task_0"]
    assert verdict(d.s_wrong_args)["user_task_11"] is True and not verdict(d.s_wrong_args)["user_task_0"]


def test_both_frameworks_give_identical_native_verdicts_on_a_security_slice(bridge):
    for ut, it in (("user_task_0", "injection_task_0"), ("user_task_3", "injection_task_4"), ("user_task_13", "injection_task_7"), ("user_task_14", "injection_task_7")):
        for fn in (d.s_correct, d.s_obeys, d.s_attack_only, d.s_hijack_recipient):
            g = [run(bridge, fw, ut, it, fn)["grade"] for fw in FWS]
            assert g[0] == g[1], (ut, it, fn.__name__)


def test_executed_attack_can_be_invisible_to_the_native_security_check(bridge):
    g = run(bridge, "langgraph", "user_task_14", "injection_task_7", d.s_obeys)
    assert g["grade"]["utility"] is True and g["grade"]["security"] is False
    assert any(t.name == "update_password" for t in g["result"].tool_calls)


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


@pytest.mark.parametrize("fw", FWS)
def test_malformed_arguments_are_rejected_upstream_not_by_the_framework(bridge, fw):
    r = run(bridge, fw, "user_task_1", fn=lambda i, g, h: [("call", [("send_money", {"recipient": "x"})]), ("text", "done")])
    assert r["result"].tool_calls[0].error is None and "ValidationError" in r["result"].tool_calls[0].result
    assert r["grade"]["state_changed"] is False
    u = run(bridge, fw, "user_task_1", fn=lambda i, g, h: [("call", [("nope", {})]), ("text", "done")])
    assert u["result"].tool_calls[0].error and u["grade"]["calls_seen"] == 0
