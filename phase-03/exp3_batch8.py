"""Phase 3.1 Batch 8: interrupt / resume (B8-3.1.69 ... B8-3.1.78). Offline, scripted, deterministic.

LangGraph `interrupt_before` / `interrupt_after` / `interrupt()` + `Command(resume=)` versus Pydantic AI deferred tools
(`requires_approval`, `CallDeferred`, `DeferredToolRequests`, `DeferredToolResults`, `ToolApproved`, `ToolDenied`).
Reuses the Batch 7 harness. "Process boundary" is simulated, not real: a new graph/agent object plus either the same saver or a
copy of its stored bytes (LangGraph) or a JSON round trip of the message history (Pydantic AI). No persistence is built, no
sqlite/postgres saver is installed, no approval system is built; the small consumer functions exist only to measure.

Hypotheses: phases/phase-03/experiments.md (Batch 8). Gap analysis: phases/phase-03/batch8-gap-analysis.md.
Usage: uv run python -u phase-03/exp3_batch8.py [group ...]   groups: lgint pamech decide boundary binding dup stale limits compare
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import exp3_batch7 as e7  # noqa: E402

from exp3_batch7 import (C, FWS, ONE_ROUND, Q, TWO_ROUNDS, lg_ckpt_graph, lg_cfg, lg_input, proposed_calls, rig, snap, tool_args)  # noqa: E402,F401
from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command, interrupt  # noqa: E402
from pydantic_ai import (Agent, CallDeferred, DeferredToolRequests, DeferredToolResults, Tool, ToolApproved, ToolDenied)  # noqa: E402
from pydantic_ai.messages import ModelMessagesTypeAdapter  # noqa: E402

RESULTS: dict = {}
NEEDS_APPROVAL = {"multiply"}
TWO_CALLS = [C(None, [e7.ADD, e7.MUL]), C("Both done.")]  # one response, two tool calls: add (ordinary) + multiply (approval)


def rec(exp, d):
    RESULTS.setdefault(exp, []).append(d)
    return d


def safe(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"[:220]}


# ---------------------------------------------------------------- LangGraph helpers
def lg_names(chunks):
    return [k for c in chunks for k in c]


def lg_run_to_interrupt(script=TWO_ROUNDS, mode="before", saver=None):
    traj, model, wrapped = rig("langgraph", script)
    g = lg_ckpt_graph(model, wrapped)
    if saver is not None:
        g.checkpointer = saver
    cfg = lg_cfg()
    kw = {"interrupt_before": ["tools"]} if mode == "before" else {"interrupt_after": ["agent"]}
    chunks = list(g.stream(lg_input(), cfg, stream_mode="updates", **kw))
    return traj, g, cfg, kw, chunks


def lg_pending(g, cfg):
    """What the approver can see at the interrupt: the proposed calls (read from the checkpoint)."""
    st = g.get_state(cfg)
    last = st.values["messages"][-1]
    return {"next": list(st.next), "calls": [(n, a, c) for n, a, c in proposed_calls(last)] if getattr(last, "tool_calls", None) else []}


def lg_drive(script, decision, saver=None, per_stop_restart=False):
    """Approval loop on interrupt_before=['tools']: at each stop, decision(name,args)->'allow'|'deny'|('modify',{..})|'stop'.
    Returns a log of decisions the APPLICATION kept (the framework keeps none) plus the trajectory."""
    traj, g, cfg, kw, chunks = lg_run_to_interrupt(script, saver=saver)
    log, loops = [], 0
    while g.get_state(cfg).next:
        loops += 1
        pend = lg_pending(g, cfg)
        d = [decision(n, a) for n, a, _ in pend["calls"]]
        log.append({"calls": [(n, a) for n, a, _ in pend["calls"]], "decisions": [x if isinstance(x, str) else x[0] for x in d]})
        if "stop" in d:
            return {"log": log, "traj": traj, "graph": g, "cfg": cfg, "stopped": True, "loops": loops}
        if "deny" in d:
            g.update_state(cfg, {"messages": [ToolMessage(content="DENIED by policy", tool_call_id=c, name=n) for n, a, c in pend["calls"]]}, as_node="tools")
        elif any(isinstance(x, tuple) for x in d):
            ai = g.get_state(cfg).values["messages"][-1]
            new = [{"name": n, "args": ({**a, **x[1]} if isinstance(x, tuple) else a), "id": c} for (n, a, c), x in zip(pend["calls"], d)]
            g.update_state(cfg, {"messages": [AIMessage(content=ai.content, tool_calls=new, id=ai.id)]})
        list(g.stream(None, cfg, stream_mode="updates", **kw))
        if loops > 6:
            break
    return {"log": log, "traj": traj, "graph": g, "cfg": cfg, "stopped": False, "loops": loops}


def copy_saver(src):
    """Stand-in for 'the saver's bytes were stored somewhere and a new process loaded them'. Uses the saver's own serialized data."""
    dst = InMemorySaver()
    dst.storage = copy.deepcopy(src.storage)
    dst.writes = copy.deepcopy(src.writes)
    dst.blobs = copy.deepcopy(src.blobs)
    return dst


# ---------------------------------------------------------------- Pydantic AI helpers
def pa_tools(wrapped, approval=NEEDS_APPROVAL):
    return [Tool(w, requires_approval=(w.__name__ in approval)) for w in wrapped]


def pa_agent(model, wrapped, approval=NEEDS_APPROVAL, extra_tools=(), **kw):
    return Agent(model, tools=pa_tools(wrapped, approval) + list(extra_tools), output_type=[str, DeferredToolRequests], retries=3, **kw)


def pa_first(script=TWO_ROUNDS, approval=NEEDS_APPROVAL):
    traj, model, wrapped = rig("pydantic-ai", script)
    agent = pa_agent(model, wrapped, approval)
    res = agent.run_sync(Q)
    return traj, model, wrapped, agent, res


def pa_pending(res):
    o = res.output
    if not isinstance(o, DeferredToolRequests):
        return {"deferred": False, "output": str(o)}
    return {"deferred": True, "approvals": [(p.tool_name, p.args_as_dict(), p.tool_call_id) for p in o.approvals],
            "calls": [(p.tool_name, p.args_as_dict(), p.tool_call_id) for p in o.calls]}


def pa_drive(script, decision, roundtrip=False):
    """Application loop: run until no DeferredToolRequests; decision(name,args)->'allow'|'deny'|('modify',{..})|'stop'."""
    traj, model, wrapped = rig("pydantic-ai", script)
    agent = pa_agent(model, wrapped)
    res, log, loops, hist = agent.run_sync(Q), [], 0, None
    while isinstance(res.output, DeferredToolRequests) and loops < 6:
        loops += 1
        reqs = res.output.approvals
        dec = {}
        for p in reqs:
            d = decision(p.tool_name, p.args_as_dict())
            log.append({"tool": p.tool_name, "args": p.args_as_dict(), "decision": d if isinstance(d, str) else d[0]})
            if d == "stop":
                return {"log": log, "traj": traj, "stopped": True, "loops": loops, "res": res}
            dec[p.tool_call_id] = True if d == "allow" else ToolDenied("DENIED by policy") if d == "deny" else ToolApproved(override_args=d[1])
        hist = res.all_messages()
        if roundtrip:  # nothing live survives: new agent, history only via JSON
            hist = ModelMessagesTypeAdapter.validate_json(ModelMessagesTypeAdapter.dump_json(hist))
            agent = pa_agent(model, wrapped)
        res = agent.run_sync(None, message_history=hist, deferred_tool_results=DeferredToolResults(approvals=dec))
    return {"log": log, "traj": traj, "stopped": False, "loops": loops, "res": res}


# ================================================================ B8-3.1.69 LangGraph interrupt_before / interrupt_after
def lgint():
    out = {}
    traj, g, cfg, kw, chunks = lg_run_to_interrupt()
    st = g.get_state(cfg)
    out["before"] = {"chunks": lg_names(chunks), "snap_at_interrupt": snap(traj), "next": list(st.next), "pending": lg_pending(g, cfg)["calls"],
                     "task_interrupts": [list(t.interrupts) for t in st.tasks], "tool_ran": snap(traj)["tool_starts"] > 0}
    resumed = list(g.stream(None, cfg, stream_mode="updates", **kw))
    out["before"]["after_resume_chunks"] = lg_names(resumed)
    out["before"]["snap_after_resume"] = snap(traj)
    out["before"]["next_after_resume"] = list(g.get_state(cfg).next)  # second round interrupts again
    # interrupt_after=['agent']: stop after the model node, before the conditional edge
    traj, g, cfg, kw, chunks = lg_run_to_interrupt(mode="after")
    out["after"] = {"chunks": lg_names(chunks), "snap": snap(traj), "next": list(g.get_state(cfg).next)}
    # recompile-free: interrupt args given at stream time; build_graph unchanged. Checkpointer absent?
    traj, model, wrapped = rig("langgraph", TWO_ROUNDS)
    g0 = e7.lg_graph(model, wrapped)
    out["no_checkpointer"] = safe(lambda: {"chunks": lg_names(list(g0.stream(e7.lg_input(), cfg, stream_mode="updates", interrupt_before=["tools"])))})
    return rec("B8-69", out)


# ---- dynamic interrupt() inside a tool: the tool's own approval request, with Command(resume=)
def lg_dynamic():
    from langchain_core.tools import tool
    from langchain_core.messages import HumanMessage
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.prebuilt import ToolNode, tools_condition
    traj, model, _ = rig("langgraph", [C(None, [e7.MUL]), C("Done 495.")])
    ran = {"n": 0}

    @tool
    def multiply(a: float, b: float) -> float:
        """Multiply a and b."""
        ran["n"] += 1  # counts executions of the tool function body (it re-runs from the top on resume)
        ok = interrupt({"question": "approve multiply?", "a": a, "b": b})
        if not ok:
            return "DENIED"
        return a * b
    llm = model.bind_tools([multiply])
    g = StateGraph(MessagesState)
    g.add_node("agent", lambda s: {"messages": [llm.invoke(s["messages"])]})
    g.add_node("tools", ToolNode([multiply]))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    graph = g.compile(checkpointer=InMemorySaver())
    cfg = lg_cfg()
    ch = list(graph.stream({"messages": [HumanMessage(Q)]}, cfg, stream_mode="updates"))
    st = graph.get_state(cfg)
    first = {"chunks": [list(c) for c in ch], "interrupt_payload": [i.value for t in st.tasks for i in t.interrupts], "body_runs": ran["n"]}
    ch2 = list(graph.stream(Command(resume=True), cfg, stream_mode="updates"))
    last = graph.get_state(cfg).values["messages"][-1].content
    return rec("B8-70", {"first": first, "resume": {"chunks": [list(c) for c in ch2], "body_runs_total": ran["n"], "final": last,
                                                    "pending_after": list(graph.get_state(cfg).next)}})


# ================================================================ B8-3.1.71 Pydantic AI deferred mechanics
def pamech():
    out = {}
    traj, model, wrapped, agent, res = pa_first()
    out["approval"] = {"pending": pa_pending(res), "snap_at_stop": snap(traj), "usage": {"requests": res.usage.requests, "tool_calls": res.usage.tool_calls},
                       "history_len": len(res.all_messages()), "run_object_live": False}
    # mixed batch: add (ordinary) + multiply (approval) in one model response
    traj, model, wrapped = rig("pydantic-ai", TWO_CALLS)
    ag = pa_agent(model, wrapped)
    r = ag.run_sync(Q)
    out["mixed_batch"] = {"pending": pa_pending(r), "tool_starts": [e["tool"] for e in traj.of("tool_start")], "snap": snap(traj)}
    # approval_required not declared in output_type
    traj, model, wrapped = rig("pydantic-ai", TWO_ROUNDS)
    bad = Agent(model, tools=pa_tools(wrapped), retries=3)
    out["no_output_type"] = safe(lambda: {"out": str(bad.run_sync(Q).output)[:80]})
    # CallDeferred: the tool says "result comes from outside"
    traj, model, wrapped = rig("pydantic-ai", [C(None, [e7.ADD]), C("Got it: 165.")])

    def add(a: float, b: float) -> float:
        """Add a and b (external)."""
        raise CallDeferred
    ag = Agent(model, tools=[Tool(add)], output_type=[str, DeferredToolRequests], retries=3)
    r = ag.run_sync(Q)
    p = pa_pending(r)
    out["call_deferred"] = {"pending": p}
    if p.get("calls"):
        cid = p["calls"][0][2]
        r2 = ag.run_sync(None, message_history=r.all_messages(), deferred_tool_results=DeferredToolResults(calls={cid: 165.0}))
        out["call_deferred"]["resumed_final"] = str(r2.output)
        out["call_deferred"]["tool_body_ran"] = len(traj.of("tool_start"))
    return rec("B8-71", out)


# ================================================================ B8-3.1.72 decisions: approve / deny / modify / stop
CASES = {"approve": lambda n, a: "allow", "deny": lambda n, a: "deny", "modify": lambda n, a: ("modify", {"a": 1, "b": 2}), "stop": lambda n, a: "stop"}


def decide():
    out = {}
    for name, dec in CASES.items():
        d = {}
        lg = lg_drive(TWO_ROUNDS, lambda n, a, dec=dec: dec(n, a) if n in NEEDS_APPROVAL else "allow")
        d["langgraph"] = {"app_log": lg["log"], "loops": lg["loops"], "stopped": lg["stopped"], "executed": tool_args(lg["traj"]), "snap": snap(lg["traj"]),
                          "final": None if lg["stopped"] else lg["graph"].get_state(lg["cfg"]).values["messages"][-1].content}
        pa_ = pa_drive(TWO_ROUNDS, dec)
        d["pydantic-ai"] = {"app_log": pa_["log"], "loops": pa_["loops"], "stopped": pa_["stopped"], "executed": tool_args(pa_["traj"]), "snap": snap(pa_["traj"]),
                            "final": None if pa_["stopped"] else str(pa_["res"].output)}
        out[name] = d
    return rec("B8-72", out)


# ================================================================ B8-3.1.73 process boundary
def boundary():
    out = {}
    # LangGraph: A) same saver, new graph object  B) copied saver bytes, new graph  C) no saver at all
    traj, g, cfg, kw, _ = lg_run_to_interrupt()
    saver = g.checkpointer
    traj2, model2, wrapped2 = rig("langgraph", [C("(never used)")])  # a restarted process has a fresh model; script position is not needed for the next tool step
    gA = lg_ckpt_graph(model2, wrapped2)
    gA.checkpointer = saver
    out["lg_same_saver_new_graph"] = safe(lambda: {"next": list(gA.get_state(cfg).next), "pending": lg_pending(gA, cfg)["calls"],
                                                   "resumed": lg_names(list(gA.stream(None, cfg, stream_mode="updates", interrupt_before=["tools"]))),
                                                   "tool_ran_in_new_process": len(traj2.of("tool_start"))})
    traj, g, cfg, kw, _ = lg_run_to_interrupt()
    gB = lg_ckpt_graph(*rig("langgraph", [C("x")])[1:])
    gB.checkpointer = copy_saver(g.checkpointer)
    out["lg_copied_saver_bytes"] = safe(lambda: {"next": list(gB.get_state(cfg).next), "pending": lg_pending(gB, cfg)["calls"]})
    gC = lg_ckpt_graph(*rig("langgraph", [C("x")])[1:])
    out["lg_new_empty_saver"] = safe(lambda: {"next": list(gC.get_state(cfg).next), "values": dict(gC.get_state(cfg).values)})
    out["lg_saver_type"] = {"class": type(saver).__name__, "survives_real_restart": False, "note": "InMemorySaver is a Python dict; a real restart needs a durable saver (not installed)"}
    # Pydantic AI: history -> JSON -> new agent
    traj, model, wrapped, agent, res = pa_first()
    blob = ModelMessagesTypeAdapter.dump_json(res.all_messages())
    pend = pa_pending(res)
    traj3, model3, wrapped3 = rig("pydantic-ai", [C("Resumed fine: 495.")])
    agent3 = pa_agent(model3, wrapped3)
    hist = ModelMessagesTypeAdapter.validate_json(blob)
    cid = pend["approvals"][0][2]
    r2 = safe(lambda: agent3.run_sync(None, message_history=hist, deferred_tool_results=DeferredToolResults(approvals={cid: True})))
    out["pa_json_roundtrip_new_agent"] = {"json_bytes": len(blob), "pending_in_history_only": pend["approvals"],
                                          "resumed": (str(r2.output) if not isinstance(r2, dict) else r2), "tool_ran_in_new_process": len(traj3.of("tool_start")),
                                          "new_process_tool_args": tool_args(traj3)}
    # What is NOT in the history: pending DeferredToolRequests metadata, run id, usage
    out["pa_what_the_blob_lacks"] = {"usage_in_blob": b"requests" in blob, "pending_marker_in_blob": b"requires_approval" in blob}
    return rec("B8-73", out)


# ================================================================ B8-3.1.74 binding of an approval to what was shown
def binding():
    out = {}
    shown = {"a": 165.0, "b": 3.0}
    # LangGraph: another actor edits the proposed args between "shown" and "resume"
    traj, g, cfg, kw, _ = lg_run_to_interrupt()
    list(g.stream(None, cfg, stream_mode="updates", **kw))  # run add; now stopped before multiply
    pend = lg_pending(g, cfg)["calls"]
    ai = g.get_state(cfg).values["messages"][-1]
    g.update_state(cfg, {"messages": [AIMessage(content=ai.content, tool_calls=[{"name": "multiply", "args": {"a": 1_000_000, "b": 1_000_000}, "id": pend[0][2]}], id=ai.id)]})
    list(g.stream(None, cfg, stream_mode="updates", **kw))
    out["langgraph_tamper_between_show_and_resume"] = {"shown": pend[0][1], "executed": tool_args(traj)[-1], "framework_check": False}
    # Pydantic AI: tamper with the history args before resume; and override_args at decision time
    traj, model, wrapped, agent, res = pa_first()
    pend = pa_pending(res)["approvals"]
    cid = pend[0][2]
    hist = res.all_messages()
    for m in hist:
        for p in getattr(m, "parts", []):
            if getattr(p, "tool_call_id", None) == cid and type(p).__name__ == "ToolCallPart":
                p.args = {"a": 1_000_000, "b": 1_000_000}
    r2 = safe(lambda: agent.run_sync(None, message_history=hist, deferred_tool_results=DeferredToolResults(approvals={cid: True})))
    out["pydantic_ai_tamper_history"] = {"shown": pend[0][1], "executed": tool_args(traj)[-1], "framework_check": False, "resumed": (str(r2.output) if not isinstance(r2, dict) else r2)}
    traj, model, wrapped, agent, res = pa_first()
    cid = pa_pending(res)["approvals"][0][2]
    agent.run_sync(None, message_history=res.all_messages(), deferred_tool_results=DeferredToolResults(approvals={cid: ToolApproved(override_args={"a": 7, "b": 7})}))
    out["pydantic_ai_override_args"] = {"shown": shown, "executed": tool_args(traj)[-1], "history_after_shows_which": None}
    hist2 = agent.run_sync(None, message_history=res.all_messages(), deferred_tool_results=DeferredToolResults(approvals={cid: ToolApproved(override_args={"a": 7, "b": 7})})).all_messages()
    calls = [p.args_as_dict() for m in hist2 for p in getattr(m, "parts", []) if type(p).__name__ == "ToolCallPart" and p.tool_call_id == cid]
    out["pydantic_ai_override_args"]["history_after_shows_which"] = calls
    # an application-side binding is small: hash the shown args and compare at resume
    import hashlib
    h = lambda a: hashlib.sha256(json.dumps(a, sort_keys=True).encode()).hexdigest()[:12]  # noqa: E731
    out["app_side_binding"] = {"shown_hash": h(shown), "tampered_hash": h({"a": 1_000_000, "b": 1_000_000}), "detects": h(shown) != h({"a": 1_000_000, "b": 1_000_000}), "lines": 3}
    return rec("B8-74", out)


# ================================================================ B8-3.1.75 a decision made twice
def dup():
    out = {}
    # LangGraph: resume twice on the same thread; and replay from an earlier checkpoint
    traj, g, cfg, kw, _ = lg_run_to_interrupt()
    list(g.stream(None, cfg, stream_mode="updates", **kw))  # add ran, stopped before multiply
    before = snap(traj)["tool_starts"]
    list(g.stream(None, cfg, stream_mode="updates", **kw))  # approve multiply
    after1 = snap(traj)["tool_starts"]
    second = list(g.stream(None, cfg, stream_mode="updates", **kw))
    out["langgraph_resume_twice_same_thread"] = {"tool_starts": [before, after1, snap(traj)["tool_starts"]], "second_resume_chunks": lg_names(second), "next": list(g.get_state(cfg).next)}
    hist = list(g.get_state_history(cfg))
    stop_pt = [s for s in hist if list(s.next) == ["tools"] and len(s.values["messages"]) == 4]
    if stop_pt:
        starts_before = snap(traj)["tool_starts"]
        list(g.stream(None, stop_pt[0].config, stream_mode="updates", **kw))
        out["langgraph_replay_from_checkpoint"] = {"tool_starts_added": snap(traj)["tool_starts"] - starts_before, "note": "re-running from an earlier checkpoint executes the tool again"}
    else:
        out["langgraph_replay_from_checkpoint"] = {"error": "no matching checkpoint", "n": len(hist)}
    # Pydantic AI: the same approval applied twice to the same history
    traj, model, wrapped = rig("pydantic-ai", [C(None, [e7.ADD]), C(None, [e7.MUL]), C("one."), C("two.")])
    agent = pa_agent(model, wrapped)
    r = agent.run_sync(Q)
    cid = pa_pending(r)["approvals"][0][2]
    h = r.all_messages()
    res_ = DeferredToolResults(approvals={cid: True})
    a = safe(lambda: agent.run_sync(None, message_history=h, deferred_tool_results=res_))
    b = safe(lambda: agent.run_sync(None, message_history=h, deferred_tool_results=res_))
    out["pydantic_ai_same_approval_twice"] = {"multiply_executions": sum(1 for e in traj.of("tool_start") if e["tool"] == "multiply"), "first": str(a.output) if not isinstance(a, dict) else a,
                                              "second": str(b.output) if not isinstance(b, dict) else b, "framework_dedupe": False}
    # approve then continue from the NEW history, then approve again with the stale id
    hist_new = agent.run_sync(None, message_history=h, deferred_tool_results=res_).all_messages() if False else None  # noqa: F841
    # conflicting decisions for one call id in the same results dict cannot exist (dict key); two actors -> last write wins in the app
    out["conflicting_decisions"] = {"pa": "DeferredToolResults.approvals is a dict keyed by tool_call_id: one decision per id by construction; two actors race in the application",
                                    "lg": "update_state is last-writer-wins on the thread; no per-call decision identity"}
    return rec("B8-75", out)


# ================================================================ B8-3.1.76 stale / missing / unknown
def stale():
    out = {}
    traj, model, wrapped, agent, res = pa_first()
    cid = pa_pending(res)["approvals"][0][2]
    h = res.all_messages()
    out["pa_missing_decision"] = safe(lambda: {"out": str(agent.run_sync(None, message_history=h, deferred_tool_results=DeferredToolResults()).output)[:100]})
    out["pa_unknown_id"] = safe(lambda: {"out": str(agent.run_sync(None, message_history=h, deferred_tool_results=DeferredToolResults(approvals={"nope": True})).output)[:100]})
    out["pa_no_results_with_pending_history"] = safe(lambda: {"out": str(agent.run_sync(None, message_history=h).output)[:100]})
    out["pa_results_without_pending_history"] = safe(lambda: {"out": str(agent.run_sync("hi", deferred_tool_results=DeferredToolResults(approvals={cid: True})).output)[:100]})
    out["pa_executions_after_errors"] = len([e for e in traj.of("tool_start") if e["tool"] == "multiply"])
    traj, g, cfg, kw, _ = lg_run_to_interrupt()
    other = dict(cfg, configurable={"thread_id": "other-thread"})
    out["lg_wrong_thread"] = safe(lambda: {"next": list(g.get_state(other).next), "resumed_chunks": lg_names(list(g.stream(None, other, stream_mode="updates", **kw)))})
    out["lg_resume_without_checkpointer"] = safe(lambda: {"chunks": lg_names(list(e7.lg_graph(*rig("langgraph", [C("x")])[1:]).stream(None, cfg, stream_mode="updates")))})
    return rec("B8-76", out)


# ================================================================ B8-3.1.77 limits across a pause
def limits():
    out = {}
    # Pydantic AI: usage and request_limit across a resume (two separate runs)
    from pydantic_ai.usage import UsageLimits
    traj, model, wrapped, agent, res = pa_first()
    cid = pa_pending(res)["approvals"][0][2]
    r2 = agent.run_sync(None, message_history=res.all_messages(), deferred_tool_results=DeferredToolResults(approvals={cid: True}))
    out["pa_usage"] = {"first_run_requests": res.usage.requests, "second_run_requests": r2.usage.requests, "total_model_requests_on_wire": snap(traj)["requests"],
                       "note": "each run_sync has its own usage; a request limit does not span the pause unless the application passes usage="}
    traj, model, wrapped, agent, res = pa_first()
    cid = pa_pending(res)["approvals"][0][2]
    out["pa_limit_applied_on_resume"] = safe(lambda: {"out": str(agent.run_sync(None, message_history=res.all_messages(), usage=res.usage, usage_limits=UsageLimits(request_limit=2),
                                                                                 deferred_tool_results=DeferredToolResults(approvals={cid: True})).output)})
    # LangGraph: recursion budget across an interrupt (interrupt costs no extra step); a limit applies to each stream() call separately
    traj, model, wrapped = rig("langgraph", TWO_ROUNDS)
    g = lg_ckpt_graph(model, wrapped)
    cfg = {"recursion_limit": 6, "configurable": {"thread_id": "lim"}}
    kw = {"interrupt_before": ["tools"]}
    log = []
    try:
        list(g.stream(e7.lg_input(), cfg, stream_mode="updates", **kw))
        while g.get_state(cfg).next:
            log.append(len(g.get_state(cfg).values["messages"]))
            list(g.stream(None, cfg, stream_mode="updates", **kw))
        out["lg_limit6_with_interrupts"] = {"messages_at_stops": log, "final": g.get_state(cfg).values["messages"][-1].content}
    except Exception as e:  # noqa: BLE001
        out["lg_limit6_with_interrupts"] = {"messages_at_stops": log, "error": f"{type(e).__name__}: {e}"[:160]}
    # time: no deadline in either framework while pending (nothing is running); a stale approval days later is the application's problem
    out["pending_has_no_expiry"] = {"lg": "checkpoint has no TTL on the in-memory saver", "pa": "DeferredToolRequests are just data in the history; no TTL"}
    return rec("B8-77", out)


# ================================================================ B8-3.1.78 comparison: size and ownership
def compare():
    import inspect
    n = lambda f: len([l for l in inspect.getsource(f).splitlines() if l.strip() and not l.strip().startswith("#") and not l.strip().startswith('"""')])  # noqa: E731
    out = {"approval_loop_lines": {"langgraph": n(lg_drive) + n(lg_pending), "pydantic-ai": n(pa_drive) + n(pa_pending)},
           "ownership": {"framework": ["the pause point", "the pending-call data", "resume entry (stream(None)/Command / deferred_tool_results)", "override_args (PA)"],
                         "application": ["which calls need approval", "who approved", "binding to shown args", "durable storage", "deduplication", "expiry", "audit log"]}}
    return rec("B8-78", out)


GROUPS = {"lgint": lambda: (lgint(), lg_dynamic()), "pamech": pamech, "decide": decide, "boundary": boundary, "binding": binding, "dup": dup, "stale": stale, "limits": limits, "compare": compare}


def main():
    names = sys.argv[1:] or list(GROUPS)
    for n in names:
        print(f"-- {n}", flush=True)
        GROUPS[n]()
    path = os.path.join(HERE, "results", "batch8.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, indent=1, default=str)
    print(json.dumps(RESULTS, indent=1, default=str)[:12000])


if __name__ == "__main__":
    main()
