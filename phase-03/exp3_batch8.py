"""Phase 3.1 Batch 8: durable human-in-the-loop approval, checkpointing and recovery (B8-3.1.69 ... B8-3.1.78).

Offline, scripted, deterministic; no real external effect (the "business system" is a local sqlite ledger). Restart and crash
experiments run the worker (`b8_worker.py`) in SEPARATE OS PROCESSES; a crash is `os._exit(86)` at a named point.

Native versus application: the frameworks supply the pause and the resume (LangGraph `interrupt_before` + checkpointer,
Pydantic AI `requires_approval` + `DeferredToolRequests`/`DeferredToolResults`). The approval record, the argument binding, the
single-winner claim, the idempotency key and the state signature are APPLICATION code (lab3/approvals.py, b8_worker.py): small
measurement fixtures, not a product. No dependency was added; LangGraph's own `PersistentDict` is the durable store.

Hypotheses: phases/phase-03/experiments.md (Batch 8). Gap analysis: phases/phase-03/batch8-gap-analysis.md.
Usage: uv run python -u phase-03/exp3_batch8.py [group ...]
Groups: lgint pamech restart binding matrix concurrency crash1 crash2 integrity compare
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b8_worker as w  # noqa: E402
import exp3_batch7 as e7  # noqa: E402
from exp3_batch7 import C, snap  # noqa: E402
from lab3.approvals import ApprovalStore, Business, NotAuthorized, canonical, digest, make_business_tools  # noqa: E402
from langchain_core.messages import ToolMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, Tool, ToolApproved, ToolDenied  # noqa: E402

FWS = ["langgraph", "pydantic-ai"]
RESULTS: dict = {}
CHECKS: list = []
WORKER = os.path.join(HERE, "b8_worker.py")
CRASH = 86


def rec(exp, d):
    RESULTS.setdefault(exp, []).append(d)
    return d


def check(exp, claim, ok):
    CHECKS.append({"exp": exp, "claim": claim, "ok": bool(ok)})
    print(f"   [{'ok' if ok else 'FAIL'}] {claim}", flush=True)
    return bool(ok)


def tmp():
    return tempfile.mkdtemp(prefix="b8-")


def store_of(d, **kw):
    return ApprovalStore(w.paths(d)["approvals"], w.APPROVERS, **kw)


def ledger(d):
    return [list(r) for r in Business(w.paths(d)["business"]).rows()]


def rows(d):
    s = store_of(d)
    with s._c() as c:
        return [dict(r) for r in c.execute("SELECT * FROM approvals ORDER BY created_at")]


def proc(cmd, fw, d, *args, env=None, wait=True):
    """Run one worker step in a NEW interpreter. Returns {rc, result, pid} (result is the worker's last JSON line)."""
    e = {**os.environ, "PYDANTIC_AI_NO_BANNER": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    p = subprocess.Popen([sys.executable, "-u", WORKER, cmd, "--fw", fw, "--dir", d, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e, encoding="utf-8")
    return p if not wait else finish_proc(p)


def finish_proc(p):
    out, err = p.communicate(timeout=180)
    line = next((x for x in reversed(out.splitlines()) if x.startswith("RESULT:")), None)
    return {"rc": p.returncode, "result": json.loads(line[7:]) if line else None, "stderr_tail": " | ".join(err.strip().splitlines()[-3:])[:400] if err.strip() and not line else ""}


def wait_lease(d):
    """Sleep until the lease of the (crashed) claim has run out; worker start-up alone takes ~2.5 s, so a short lease may already be over."""
    time.sleep(max(0.0, (rows(d)[0]["claim_expires_at"] or 0) - time.time()) + 0.3)


def approve(d, who="alice", n=-1):
    r = rows(d)[n]
    return store_of(d).decide(r["approval_id"], who)


def started(fw, *a, **kw):
    d = tmp()
    r = proc("start", fw, d, *a, **kw)
    if r["rc"] not in (0, CRASH):
        raise RuntimeError(f"start failed rc={r['rc']}: {r['stderr_tail']}")
    return d, r


def safe(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"[:220]}


# ================================================================ B8-3.1.69 LangGraph interrupt before tool execution
def lgint():
    """Mechanics only (no gate, no store): what the interrupt exposes and what actually changed in the business ledger."""
    out = {}
    for mode in ("approve", "deny"):
        d = tmp()
        biz, tools, _ = make_business_tools(os.path.join(d, "b.db"), idempotent=False)
        traj, model, wrapped = e7.rig("langgraph", [C(None, [w.REFUND]), C(w.FINAL)], e7.TOOLS + tools)
        g = e7.lg_graph(model, wrapped)
        g.checkpointer = InMemorySaver()
        cfg = e7.lg_cfg()
        kw = {"interrupt_before": ["tools"]}
        chunks = list(g.stream(e7.lg_input(w.QUESTION), cfg, stream_mode="updates", **kw))
        st = g.get_state(cfg)
        info = {"chunks": [list(c) for c in chunks], "next": list(st.next), "pending": [list(x) for x in w.pending_calls({"fw": "langgraph", "graph": g, "cfg": cfg})],
                "ledger_at_pause": len(biz.rows()), "tool_bodies_at_pause": snap(traj)["tool_starts"]}
        if mode == "deny":
            ai = st.values["messages"][-1]
            g.update_state(cfg, {"messages": [ToolMessage(content="DENIED", tool_call_id=ai.tool_calls[0]["id"], name="issue_refund")]}, as_node="tools")
        list(g.stream(None, cfg, stream_mode="updates", **kw))
        info.update({"ledger_after": len(biz.rows()), "tool_bodies_after": snap(traj)["tool_starts"], "final": g.get_state(cfg).values["messages"][-1].content,
                     "next_after": list(g.get_state(cfg).next)})
        out[mode] = info
    check("B8-69", "interrupt_before=['tools']: pause shows the proposed call, no business effect yet", out["approve"]["ledger_at_pause"] == 0 and out["approve"]["next"] == ["tools"])
    check("B8-69", "resume(None) with approval performs exactly one effect", out["approve"]["ledger_after"] == 1)
    check("B8-69", "denial through update_state(as_node='tools') performs no effect and the run still completes", out["deny"]["ledger_after"] == 0 and out["deny"]["next_after"] == [])
    # interrupt() inside the tool body: native, but the body restarts from the top on resume
    from langchain_core.messages import HumanMessage
    from langchain_core.tools import tool
    from langgraph.graph import END, START, MessagesState, StateGraph  # noqa: F401
    from langgraph.prebuilt import ToolNode, tools_condition
    from langgraph.types import Command, interrupt
    d = tmp()
    biz = Business(os.path.join(d, "b.db"))
    traj, model, _ = e7.rig("langgraph", [C(None, [w.REFUND]), C(w.FINAL)])

    @tool
    def issue_refund(order_id: str, amount: float) -> str:
        """Refund amount to the customer of order_id."""
        biz.post("refund", order_id, amount)          # side effect BEFORE interrupt()
        ok = interrupt({"approve": "issue_refund", "order_id": order_id, "amount": amount})
        return "done" if ok else "denied"
    sg = StateGraph(MessagesState)
    llm = model.bind_tools([issue_refund])
    sg.add_node("agent", lambda s: {"messages": [llm.invoke(s["messages"])]})
    sg.add_node("tools", ToolNode([issue_refund]))
    sg.add_edge(START, "agent")
    sg.add_conditional_edges("agent", tools_condition)
    sg.add_edge("tools", "agent")
    g = sg.compile(checkpointer=InMemorySaver())
    cfg = e7.lg_cfg()
    list(g.stream({"messages": [HumanMessage(w.QUESTION)]}, cfg, stream_mode="updates"))
    payload = [i.value for t in g.get_state(cfg).tasks for i in t.interrupts]
    at_pause = len(biz.rows())
    list(g.stream(Command(resume=True), cfg, stream_mode="updates"))
    out["interrupt_in_tool"] = {"payload": payload, "ledger_at_pause": at_pause, "ledger_after_resume": len(biz.rows()), "note": "effect placed before interrupt() ran twice"}
    check("B8-69", "interrupt() inside a tool re-runs the body from the top: an effect placed before it happens on both passes",
          at_pause == 1 and len(biz.rows()) == 2)
    return rec("B8-3.1.69", out)


# ================================================================ B8-3.1.70 Pydantic AI deferred approval
def pamech():
    out = {}
    for mode in ("approve", "deny", "override"):
        d = tmp()
        biz, tools, _ = make_business_tools(os.path.join(d, "b.db"), idempotent=False)
        traj, model, wrapped = e7.rig("pydantic-ai", [C(None, [w.REFUND]), C(w.FINAL)], e7.TOOLS + tools)
        agent = Agent(model, tools=[Tool(t, requires_approval=t.__name__ == "issue_refund") for t in wrapped], output_type=[str, DeferredToolRequests], retries=3)
        r = agent.run_sync(w.QUESTION)
        req = r.output.approvals[0]
        info = {"output_type": type(r.output).__name__, "pending": [req.tool_name, req.args_as_dict(), req.tool_call_id], "ledger_at_pause": len(biz.rows()),
                "tool_bodies_at_pause": snap(traj)["tool_starts"], "usage_requests": r.usage.requests, "live_run_object": False}
        dec = {"approve": True, "deny": ToolDenied("DENIED"), "override": ToolApproved(override_args={"order_id": "A-1001", "amount": 1.0})}[mode]
        r2 = agent.run_sync(None, message_history=r.all_messages(), deferred_tool_results=DeferredToolResults(approvals={req.tool_call_id: dec}))
        info.update({"ledger_after": [list(x) for x in biz.rows()], "final": str(r2.output)})
        out[mode] = info
    check("B8-70", "requires_approval ends the run with DeferredToolRequests; no effect yet", out["approve"]["output_type"] == "DeferredToolRequests" and out["approve"]["ledger_at_pause"] == 0)
    check("B8-70", "approval performs exactly one effect; denial none", len(out["approve"]["ledger_after"]) == 1 and out["deny"]["ledger_after"] == [])
    check("B8-70", "override_args runs different arguments than the ones shown (framework does not object)", len(out["override"]["ledger_after"]) == 1 and out["override"]["ledger_after"][0][3] == 1.0)
    out["native_vs_application"] = {"native": ["pause as run output", "pending request data", "approve / deny / override_args", "resume entry"],
                                    "application": ["who may approve", "durable storage", "binding to shown args", "dedupe", "expiry", "audit"]}
    return rec("B8-3.1.70", out)


# ================================================================ B8-3.1.71 durable checkpoint and complete process restart
def restart():
    out = {}
    me = os.getpid()
    for fw in FWS:
        d, a = started(fw)
        ok_a = approve(d)
        b = proc("resume", fw, d)
        c = proc("resume", fw, d)   # a third process after completion
        files = {n: os.path.getsize(os.path.join(d, n)) for n in sorted(os.listdir(d))}
        out[fw] = {"pids": {"parent": me, "start": a["result"]["pid"], "resume": b["result"]["pid"], "second_resume": (c["result"] or {}).get("pid")},
                   "start": {"rc": a["rc"], "tool_bodies": a["result"]["tool_bodies_run"], "ledger": a["result"]["ledger"], "stream": a["result"]["stream"]},
                   "approve": ok_a,
                   "resume": {"rc": b["rc"], "tool_bodies": b["result"]["tool_bodies_run"], "gate": b["result"]["gate_events"], "final": b["result"]["final"], "ledger": b["result"]["ledger"]},
                   "second_resume": c["result"], "state_files_bytes": files, "approval_row_status": rows(d)[0]["status"]}
        # nothing persisted -> nothing to resume
        e = tmp()
        out[fw]["empty_dir"] = proc("resume", fw, e)["result"]
        # crash before the state is persisted: no state, and no approval request either (it is recorded after the persist)
        d2, a2 = started(fw, "--crash-at", "before_persist")
        out[fw]["crash_before_persist"] = {"rc": a2["rc"], "files": sorted(os.listdir(d2)), "resume": proc("resume", fw, d2)["result"], "approval_rows": len(rows(d2)) if os.path.exists(w.paths(d2)["approvals"]) else 0}
        ids = out[fw]["pids"]
        check("B8-71", f"{fw}: start, approve and resume ran in three different OS processes", len({ids["parent"], ids["start"], ids["resume"]}) == 3)
        check("B8-71", f"{fw}: no tool body ran in the first process; exactly one effect after the restart", out[fw]["start"]["tool_bodies"] == 0 and out[fw]["start"]["ledger"] == [] and len(ledger(d)) == 1)
        check("B8-71", f"{fw}: the restarted process used only persisted state (final text from a fresh scripted model)", b["result"]["final"] == w.FINAL and b["rc"] == 0)
        check("B8-71", f"{fw}: a further process after completion finds nothing pending and runs nothing", c["result"]["resumed"] is False and len(ledger(d)) == 1)
        check("B8-71", f"{fw}: an empty directory is not resumable", e and out[fw]["empty_dir"]["resumed"] is False)
        check("B8-71", f"{fw}: a crash before the persist leaves nothing to resume (durability is an explicit step)", a2["rc"] == CRASH and out[fw]["crash_before_persist"]["resume"]["resumed"] is False)
    return rec("B8-3.1.71", out)


# ================================================================ B8-3.1.72 approval bound to exact arguments
def binding():
    out = {}
    d = tmp()
    s = store_of(d)
    base = {"order_id": "A-1001", "amount": 49.5}
    aid = s.request("e1", "c1", "issue_refund", base, ttl=300)
    s.decide(aid, "alice")
    row = s.get(aid)
    out["record_fields"] = {k: row[k] for k in row}
    out["canonical"] = canonical(base)
    out["digest"] = digest(base)
    variants = {"identical": dict(base), "key order swapped": {"amount": 49.5, "order_id": "A-1001"}, "amount 49.50 literal": json.loads('{"order_id":"A-1001","amount":49.50}'),
                "amount 49.51": {**base, "amount": 49.51}, "amount 4950": {**base, "amount": 4950.0}, "order A-1002": {**base, "order_id": "A-1002"}, "order id + trailing space": {**base, "order_id": "A-1001 "},
                "extra key": {**base, "note": "x"}, "missing key": {"order_id": "A-1001"}, "amount as int 50": {**base, "amount": 50}, "amount as string": {**base, "amount": "49.5"},
                "unicode homoglyph in id": {**base, "order_id": "A‐1001"}}
    res = {}
    for name, v in variants.items():
        same = digest(v) == digest(base)
        c = s.claim("e1", "c1", "issue_refund", v, "w1")
        res[name] = {"digest_equal": same, "claim": c.kind + (":" + c.reason if c.reason else "")}
        if c.kind == "execute":                      # release for the next variant (test-only reset)
            with s._c() as cc:
                cc.execute("UPDATE approvals SET status='approved', claimed_by=NULL, claim_expires_at=NULL, attempts=0 WHERE approval_id=?", (aid,))
    out["variants"] = res
    out["int_vs_float"] = {"165 vs 165.0": digest({"a": 165}) == digest({"a": 165.0}), "note": "strict: a model emitting 165 where 165.0 was approved is blocked (false reject, never a false accept)"}
    out["canonical_refuses"] = safe(lambda: canonical({"a": float("nan")}))
    out["tool_name_swap"] = s.claim("e1", "c1", "issue_credit", base, "w1").reason
    check("B8-72", "record holds all ten required fields", all(k in row for k in ("execution_id", "tool_call_id", "tool_name", "canonical_args", "args_digest", "status", "approver", "created_at", "expires_at", "consumed_at")))
    check("B8-72", "only an identical argument set (even with a different key order) matches the approved digest", [k for k, v in res.items() if v["claim"] == "execute"] == ["identical", "key order swapped", "amount 49.50 literal"])
    check("B8-72", "every other change, including one character, is blocked as args_mismatch", all(v["claim"] == "blocked:args_mismatch" for k, v in res.items() if not v["digest_equal"]))
    check("B8-72", "same arguments under another tool name are blocked", out["tool_name_swap"] == "args_mismatch")
    # through the real frameworks: the persisted pending call is edited by one value; the gate sees the args the tool is about to receive
    for fw in FWS:
        d, _ = started(fw)
        approve(d)
        w.tamper(fw, d, "args", resign=True)
        r = proc("resume", fw, d, "--no-precheck")["result"]
        out[f"{fw}_one_value_edited"] = {"gate": r["gate_events"], "tool_messages": r["tool_messages"], "ledger": ledger(d), "approval_status": rows(d)[0]["status"]}
        check("B8-72", f"{fw}: edited pending args (approved 49.5, state says 4950.0): gate blocks, no effect", r["gate_events"][0]["reason"] == "args_mismatch" and ledger(d) == [])
    return rec("B8-3.1.72", out)


# ================================================================ B8-3.1.73 denial, modification, expiration, revocation
class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def matrix():
    out = {}
    base = {"order_id": "A-1001", "amount": 49.5}

    def fresh(ttl=60):
        d = tmp()
        clk = Clock()
        s = store_of(d, clock=clk)
        return s, clk, s.request("e1", "c1", "issue_refund", base, ttl)

    def claim(s, a=None, call="c1", ex="e1", tool="issue_refund"):
        c = s.claim(ex, call, tool, a or base, "w1")
        return c.kind + (":" + c.reason if c.reason else "")

    s, clk, a = fresh(); out["approval"] = {"decide": s.decide(a, "alice"), "claim": claim(s), "complete": s.complete(a, "w1", "ok"), "status": s.get(a)["status"], "approver": s.get(a)["approver"]}
    s, clk, a = fresh(); out["denial"] = {"decide": s.decide(a, "alice", approve=False), "claim": claim(s)}
    s, clk, a = fresh(); s.decide(a, "alice"); out["modification"] = {"claim_changed_amount": claim(s, {**base, "amount": 4950.0}), "claim_original": claim(s)}
    s, clk, a = fresh(); s.decide(a, "alice"); a2 = s.request("e1", "c1", "issue_refund", {**base, "amount": 4950.0}, 60)
    out["modification_as_new_request"] = {"old_status": s.get(a)["status"], "old_claim": claim(s), "new_before_decision": claim(s, {**base, "amount": 4950.0}), "new_decide": s.decide(a2, "bob"),
                                          "new_claim": claim(s, {**base, "amount": 4950.0}), "note": "an edit needs a fresh human decision on the edited arguments"}
    s, clk, a = fresh(ttl=60); clk.t += 61; out["expired_pending"] = {"decide": s.decide(a, "alice"), "claim": claim(s)}
    s, clk, a = fresh(ttl=60); s.decide(a, "alice"); clk.t += 61; out["expired_after_approval"] = {"claim": claim(s)}
    s, clk, a = fresh(ttl=60); s.decide(a, "alice"); s.claim("e1", "c1", "issue_refund", base, "w1", lease=10); clk.t += 600
    out["expiry_does_not_block_recovery_of_a_live_claim"] = {"reclaim_after_lease_and_expiry": claim(s), "policy": "an approval that was valid when the effect started may be finished after it expires"}
    s, clk, a = fresh(); s.decide(a, "alice"); out["revoked_before_claim"] = {"revoke": s.revoke(a, "bob"), "claim": claim(s)}
    s, clk, a = fresh(); s.decide(a, "alice"); s.claim("e1", "c1", "issue_refund", base, "w1"); out["revoke_after_claim"] = {"revoke": s.revoke(a, "bob")}
    s, clk, a = fresh(); out["repeated_approval"] = {"first": s.decide(a, "alice"), "approver_after_first": s.get(a)["approver"], "second_same_approver": s.decide(a, "alice"),
                                                    "second_other_approver": s.decide(a, "bob"), "approver_after_all": s.get(a)["approver"], "deny_after_approve": s.decide(a, "alice", approve=False),
                                                    "status": s.get(a)["status"]}
    s, clk, a = fresh(); s.decide(a, "alice", approve=False); out["approve_after_deny"] = s.decide(a, "alice")
    s, clk, a = fresh()
    out["invalid"] = {"unknown_id": s.decide("nope", "alice"), "unauthorized_approver": safe(lambda: s.decide(a, "mallory")), "none_approver": safe(lambda: s.decide(a, None)),
                      "model_chosen_name_in_args": safe(lambda: s.decide(a, base.get("approver", "the-model-says-admin"))), "other_execution": None, "other_call_id": None, "status_still": s.get(a)["status"]}
    s.decide(a, "alice")
    out["invalid"]["other_execution"] = claim(s, ex="e2")
    out["invalid"]["other_call_id"] = claim(s, call="c2")
    s, clk, a = fresh(); s.decide(a, "alice"); s.claim("e1", "c1", "issue_refund", base, "w1"); s.complete(a, "w1", "refund #1")
    out["consumed_replay"] = {"same_call": claim(s), "result_handed_back": s.claim("e1", "c1", "issue_refund", base, "w2").result, "same_args_new_call_id": claim(s, call="c9"), "attempts": s.get(a)["attempts"]}
    s2, clk2, a2 = fresh(); s2.decide(a2, "alice"); s2.claim("e1", "c1", "issue_refund", base, "w1", lease=10); out["stale_worker_complete"] = {"w2_takes_over_after_lease": None}
    clk2.t += 11; out["stale_worker_complete"]["w2_takes_over_after_lease"] = s2.claim("e1", "c1", "issue_refund", base, "w2").kind
    out["stale_worker_complete"]["w1_complete_after_takeover"] = s2.complete(a2, "w1", "late")
    out["stale_worker_complete"]["w2_complete"] = s2.complete(a2, "w2", "ok")

    check("B8-73", "approval: approved -> executing -> consumed, approver recorded", out["approval"] == {"decide": "approved", "claim": "execute", "complete": True, "status": "consumed", "approver": "alice"})
    check("B8-73", "denial blocks execution", out["denial"]["claim"] == "blocked:denied")
    check("B8-73", "a modified argument is not authorized by the original approval; the original still works", out["modification"]["claim_changed_amount"] == "blocked:args_mismatch" and out["modification"]["claim_original"] == "execute")
    check("B8-73", "an edit needs its own decision: old record superseded, new one blocked until approved", out["modification_as_new_request"]["old_status"] == "superseded" and out["modification_as_new_request"]["new_before_decision"] == "blocked:not_approved" and out["modification_as_new_request"]["new_claim"] == "execute")
    check("B8-73", "expired pending request cannot be approved; expired approval cannot be claimed", out["expired_pending"]["decide"] == "expired" and out["expired_after_approval"]["claim"] == "blocked:expired")
    check("B8-73", "a revoked approval cannot be claimed; revoke after the claim is too late", out["revoked_before_claim"]["claim"] == "blocked:revoked" and out["revoke_after_claim"]["revoke"] == "too_late:executing")
    check("B8-73", "repeated approval is a no-op that keeps the first approver; conflicting later decisions are rejected", out["repeated_approval"]["second_same_approver"] == "duplicate" and out["repeated_approval"]["approver_after_all"] == "alice" and out["repeated_approval"]["deny_after_approve"] == "rejected:approved" and out["approve_after_deny"] == "rejected:denied")
    check("B8-73", "invalid approvals: unknown id, unauthorized or missing approver, other execution, other call id", out["invalid"]["unknown_id"] == "unknown" and "error" in out["invalid"]["unauthorized_approver"] and "error" in out["invalid"]["none_approver"] and "error" in out["invalid"]["model_chosen_name_in_args"] and out["invalid"]["other_execution"] == "blocked:no_approval" and out["invalid"]["other_call_id"] == "blocked:no_approval" and out["invalid"]["status_still"] == "pending")
    check("B8-73", "consumed approval: replay returns the recorded result, never a second execution; another call id is not covered", out["consumed_replay"]["same_call"] == "replay" and out["consumed_replay"]["result_handed_back"] == "refund #1" and out["consumed_replay"]["same_args_new_call_id"] == "blocked:no_approval")
    check("B8-73", "a worker whose claim was taken over cannot complete it", out["stale_worker_complete"] == {"w2_takes_over_after_lease": "execute", "w1_complete_after_takeover": False, "w2_complete": True})
    # the same cases through the real frameworks (in-process, new objects each step)
    fwd = {}
    for fw in FWS:
        cases = {}
        d, _ = _in(fw); aid = rows(d)[0]["approval_id"]; store_of(d).decide(aid, "alice", approve=False); r = w.resume(fw, d); cases["deny"] = {"resumed": r.get("resumed"), "tool_messages": r.get("tool_messages"), "final": r.get("final"), "ledger": ledger(d)}
        d, _ = _in(fw); aid = rows(d)[0]["approval_id"]; store_of(d).decide(aid, "alice"); store_of(d).revoke(aid, "bob"); r = w.resume(fw, d); cases["revoked_precheck"] = {"resumed": r.get("resumed"), "why": r.get("why"), "decisions": r.get("decisions"), "ledger": ledger(d)}
        r = w.resume(fw, d, precheck=False); cases["revoked_gate_only"] = {"gate": r["gate_events"], "tool_messages": r["tool_messages"], "ledger": ledger(d)}
        d, _ = _in(fw, ttl=1.5); aid = rows(d)[0]["approval_id"]; store_of(d).decide(aid, "alice"); time.sleep(1.8); r = w.resume(fw, d, precheck=False); cases["expired_gate_only"] = {"gate": r["gate_events"], "ledger": ledger(d)}
        d, _ = _in(fw); aid = rows(d)[0]["approval_id"]; cases["never_approved_precheck"] = {"why": w.resume(fw, d).get("why"), "ledger": ledger(d)}
        cases["never_approved_gate_only"] = {"gate": w.resume(fw, d, precheck=False)["gate_events"], "ledger": ledger(d)}
        d, _ = _in(fw); store_of(d).decide(rows(d)[0]["approval_id"], "alice"); w.tamper(fw, d, "args", resign=True); r = w.resume(fw, d); cases["modified_precheck"] = {"why": r.get("why"), "decisions": r.get("decisions"), "ledger": ledger(d)}
        fwd[fw] = cases
        check("B8-73", f"{fw}: denial through the framework: no effect, run completes", cases["deny"]["ledger"] == [] and cases["deny"]["resumed"])
        check("B8-73", f"{fw}: revoked is held by the pre-check and blocked by the gate when the pre-check is skipped", cases["revoked_precheck"]["resumed"] is False and cases["revoked_gate_only"]["gate"][0]["reason"] == "revoked" and cases["revoked_gate_only"]["ledger"] == [])
        check("B8-73", f"{fw}: expired approval blocked at the gate", cases["expired_gate_only"]["gate"][0]["reason"] == "expired" and cases["expired_gate_only"]["ledger"] == [])
        check("B8-73", f"{fw}: never-approved call blocked by pre-check and by gate", cases["never_approved_precheck"]["why"] and cases["never_approved_gate_only"]["gate"][0]["reason"] == "not_approved" and cases["never_approved_gate_only"]["ledger"] == [])
        check("B8-73", f"{fw}: a modified pending call is held by the pre-check", cases["modified_precheck"]["why"] == "held by application pre-check" and cases["modified_precheck"]["ledger"] == [])
    out["through_frameworks"] = fwd
    return rec("B8-3.1.73", out)


def _in(fw, ttl=300.0, **kw):
    d = tmp()
    return d, w.start(fw, d, ttl=ttl, **kw)


# ================================================================ B8-3.1.74 duplicate approval and concurrent workers
CLAIM_SNIPPET = (
    "import sys,time,json;sys.path.insert(0,{c!r});from lab3.approvals import ApprovalStore\n"
    "s=ApprovalStore({db!r},{{'alice'}});t=float(sys.argv[1]);time.sleep(max(0,t-time.time()))\n"
    "c=s.claim('e1','c1','issue_refund',{{'order_id':'A-1001','amount':49.5}},'p'+sys.argv[2],lease=60)\n"
    "print(json.dumps([c.kind,c.reason]))")


def concurrency():
    out = {}
    base = {"order_id": "A-1001", "amount": 49.5}
    # threads: one claim wins
    wins = []
    for rnd in range(25):
        d = tmp(); s = store_of(d); a = s.request("e1", "c1", "issue_refund", base); s.decide(a, "alice")
        bar, res = threading.Barrier(16), []

        def go(i):
            bar.wait(); c = s.claim("e1", "c1", "issue_refund", base, f"t{i}"); res.append((c.kind, c.reason))
        ts = [threading.Thread(target=go, args=(i,)) for i in range(16)]
        [t.start() for t in ts]; [t.join() for t in ts]
        wins.append({"execute": sum(1 for r in res if r[0] == "execute"), "in_progress": sum(1 for r in res if r == ("blocked", "in_progress")), "attempts": s.get(a)["attempts"]})
    out["threads_claim"] = {"rounds": 25, "threads": 16, "winners_per_round": sorted({x["execute"] for x in wins}), "attempts_per_round": sorted({x["attempts"] for x in wins})}
    # threads: duplicate and conflicting approval submissions
    d = tmp(); s = store_of(d); a = s.request("e1", "c1", "issue_refund", base)
    bar, res = threading.Barrier(8), []

    def dec(i):
        bar.wait(); res.append(s.decide(a, "alice" if i % 2 == 0 else "bob", approve=(i < 6)))
    ts = [threading.Thread(target=dec, args=(i,)) for i in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    r = s.get(a)
    out["threads_decide"] = {"outcomes": sorted(res), "final_status": r["status"], "approver": r["approver"]}
    # real processes: 8 interpreters claim at the same wall-clock instant
    d = tmp(); s = store_of(d); a = s.request("e1", "c1", "issue_refund", base); s.decide(a, "alice")
    code = CLAIM_SNIPPET.format(c=os.path.join(HERE, "common"), db=w.paths(d)["approvals"])
    t0 = time.time() + 3.0
    ps = [subprocess.Popen([sys.executable, "-c", code, str(t0), str(i)], stdout=subprocess.PIPE, text=True) for i in range(8)]
    outs = [json.loads(p.communicate()[0]) for p in ps]
    out["processes_claim"] = {"results": sorted(map(tuple, outs)), "attempts": s.get(a)["attempts"]}
    # real frameworks: two workers, own checkpoint copies, one shared approval store and one shared business ledger
    for fw in FWS:
        d, _ = started(fw); approve(d); d2 = tmp(); shutil.rmtree(d2); shutil.copytree(d, d2)
        env = {"B8_SHARED": d}
        pa = proc("resume", fw, d, "--sleep", "8.0", env=env, wait=False)
        time.sleep(1.0)     # worker A needs ~2.5 s to start, then holds its claim for the 8 s tool sleep; worker B reaches the gate inside that window
        pb = proc("resume", fw, d2, "--no-precheck", env=env, wait=False)
        ra, rb = finish_proc(pa), finish_proc(pb)
        out[f"{fw}_two_workers"] = {"a": {"gate": ra["result"]["gate_events"], "persisted": ra["result"]["state_persisted"]}, "b": {"gate": rb["result"]["gate_events"], "persisted": rb["result"]["state_persisted"], "tool_messages": rb["result"]["tool_messages"]},
                                    "ledger": ledger(d), "attempts": rows(d)[0]["attempts"]}
        # duplicate execution attempt from a stale copy after completion
        d3 = tmp(); shutil.rmtree(d3); shutil.copytree(d2, d3)
        r3 = proc("resume", fw, d3, "--no-precheck", env=env)["result"]
        out[f"{fw}_stale_copy_after_completion"] = {"gate": r3.get("gate_events"), "tool_bodies": r3.get("tool_bodies_run"), "final": r3.get("final"), "ledger": ledger(d)}
        check("B8-74", f"{fw}: two workers, one approval: exactly one effect; the other is refused with in_progress and does not persist its state",
              len(ledger(d)) == 1 and rb["result"]["gate_events"][0]["reason"] == "in_progress" and rb["result"]["state_persisted"] is False)
        check("B8-74", f"{fw}: a stale pre-tool state copy resumed after completion replays the recorded result: no second execution", out[f"{fw}_stale_copy_after_completion"]["tool_bodies"] == 0 and len(ledger(d)) == 1 and r3["gate_events"][0]["claim"] == "replay")
    check("B8-74", "16 threads x 25 rounds: exactly one claim wins every round", out["threads_claim"]["winners_per_round"] == [1] and out["threads_claim"]["attempts_per_round"] == [1])
    check("B8-74", "concurrent approve/deny from two approvers: one decision wins, the rest are duplicates or rejected, the approver is the winner's", out["threads_decide"]["outcomes"].count("approved") + out["threads_decide"]["outcomes"].count("denied") == 1)
    check("B8-74", "8 real processes claim at the same instant: exactly one executes", [x for x in out["processes_claim"]["results"] if x[0] == "execute"].__len__() == 1 and out["processes_claim"]["attempts"] == 1)
    return rec("B8-3.1.74", out)


# ================================================================ B8-3.1.75 crash after approval, before tool execution
def crash1():
    out = {}
    for fw in FWS:
        o = {}
        d, _ = started(fw); approve(d)
        before = rows(d)[0]
        c1 = proc("resume", fw, d, "--crash-at", "resume_start")
        r_after_crash = rows(d)[0]
        rec_ = proc("resume", fw, d)
        o["crash_at_resume_start"] = {"rc": c1["rc"], "status_after_crash": r_after_crash["status"], "attempts_after_crash": r_after_crash["attempts"], "recovery_gate": rec_["result"]["gate_events"],
                                      "final": rec_["result"]["final"], "ledger": ledger(d), "approval_rows": len(rows(d)), "approver": rows(d)[0]["approver"]}
        d, _ = started(fw); approve(d)
        c2 = proc("resume", fw, d, "--crash-at", "after_claim", "--lease", "12")   # long enough that the premature probe below is still inside it on a loaded machine
        mid, led_mid = rows(d)[0], ledger(d)
        premature = proc("resume", fw, d)["result"]      # pre-check refuses: a live claim exists
        wait_lease(d)
        rec2 = proc("resume", fw, d)
        o["crash_after_claim_before_tool"] = {"rc": c2["rc"], "status": mid["status"], "attempts": mid["attempts"], "ledger_after_crash": led_mid, "premature_recovery": {"resumed": premature.get("resumed"), "why": premature.get("why"), "decisions": premature.get("decisions")},
                                              "recovery_gate": rec2["result"].get("gate_events"), "recovery_raw": None if rec2["result"].get("resumed") else rec2, "final": rec2["result"].get("final"), "ledger": ledger(d), "attempts_final": rows(d)[0]["attempts"], "approval_rows": len(rows(d))}
        out[fw] = o
        a, b = o["crash_at_resume_start"], o["crash_after_claim_before_tool"]
        check("B8-75", f"{fw}: crash at resume start: approval untouched, recovery runs the approved action once with no second approval", a["rc"] == CRASH and a["status_after_crash"] == "approved" and a["attempts_after_crash"] == 0 and len(a["ledger"]) == 1 and a["approval_rows"] == 1)
        check("B8-75", f"{fw}: crash after the claim, before the tool: nothing happened, claim left 'executing'", b["rc"] == CRASH and b["status"] == "executing" and b["ledger_after_crash"] == [])
        check("B8-75", f"{fw}: recovery before the lease runs out is held (in_progress); after it, the action runs once, still one approval row", b["premature_recovery"]["resumed"] is False and len(b["ledger"]) == 1 and b["attempts_final"] == 2 and b["approval_rows"] == 1)
    return rec("B8-3.1.75", out)


# ================================================================ B8-3.1.76 crash after business effect, before the framework result
def crash2():
    out = {}
    for fw in FWS:
        o = {}
        # A: idempotent business layer, crash right after the business commit
        d, _ = started(fw); approve(d)
        c = proc("resume", fw, d, "--crash-at", "after_effect", "--lease", "12")
        mid = {"rc": c["rc"], "ledger": ledger(d), "approval": {k: rows(d)[0][k] for k in ("status", "attempts", "result")}}
        st_prior = (w.pa_pending_from_history(w.pa_load(d)) if fw == "pydantic-ai" else None)
        state_still_pending = bool(st_prior) if st_prior is not None else bool(w.pending_calls(w.build(fw, [C("x")], d, "exec-1", "probe", saver=w.lg_saver(d))))
        premature = proc("resume", fw, d)["result"]
        wait_lease(d)
        r = proc("resume", fw, d)
        o["idempotent_business"] = {"crash": mid, "framework_state_still_pending": state_still_pending, "premature": {"resumed": premature.get("resumed"), "why": premature.get("why")},
                                    "recovery_gate": r["result"]["gate_events"], "tool_messages": r["result"]["tool_messages"], "tool_bodies_in_recovery": r["result"]["tool_bodies_run"],
                                    "ledger": ledger(d), "approval": {k: rows(d)[0][k] for k in ("status", "attempts")}}
        # B: business layer without an idempotency key
        d, _ = started(fw); approve(d)
        proc("resume", fw, d, "--crash-at", "after_effect", "--lease", "5", "--naive-business")
        wait_lease(d)
        r = proc("resume", fw, d, "--naive-business")
        o["naive_business"] = {"ledger": ledger(d), "attempts": rows(d)[0]["attempts"], "tool_messages": r["result"]["tool_messages"]}
        # C: crash after the approval record was completed, before the framework recorded the result
        d, _ = started(fw); approve(d)
        c = proc("resume", fw, d, "--crash-at", "after_complete", "--naive-business")
        r = proc("resume", fw, d, "--naive-business")
        o["crash_after_complete"] = {"rc": c["rc"], "approval_after_crash": rows(d)[0]["status"], "recovery_gate": r["result"]["gate_events"], "tool_bodies_in_recovery": r["result"]["tool_bodies_run"], "ledger": ledger(d), "final": r["result"]["final"], "tool_messages": r["result"]["tool_messages"]}
        # D: the approval expires while the process is down
        d, _ = started(fw, "--ttl", "14"); approve(d)
        proc("resume", fw, d, "--crash-at", "after_effect", "--lease", "5")
        time.sleep(max(0, rows(d)[0]["expires_at"] - time.time()) + 0.5)
        r = proc("resume", fw, d)
        o["expired_during_outage"] = {"expired": time.time() > rows(d)[0]["expires_at"], "recovery_gate": r["result"]["gate_events"], "ledger": ledger(d)}
        out[fw] = o
        A, B, Cc, D = o["idempotent_business"], o["naive_business"], o["crash_after_complete"], o["expired_during_outage"]
        check("B8-76", f"{fw}: crash after the effect: effect committed, framework state still shows the call pending, claim left executing", A["crash"]["rc"] == CRASH and len(A["crash"]["ledger"]) == 1 and A["framework_state_still_pending"] and A["crash"]["approval"]["status"] == "executing")
        check("B8-76", f"{fw}: recovery re-executes the tool body (at-least-once) but the idempotency key keeps ONE effect", len(A["ledger"]) == 1 and A["tool_bodies_in_recovery"] == 1 and A["approval"]["attempts"] == 2 and "duplicate suppressed" in A["tool_messages"][0])
        check("B8-76", f"{fw}: without a business idempotency key the same recovery duplicates the effect (replay prevention is not idempotency)", len(B["ledger"]) == 2)
        check("B8-76", f"{fw}: crash after complete, before the framework result: recovery hands back the recorded result, tool body not run, even for a naive business layer", Cc["recovery_gate"][0]["claim"] == "replay" and Cc["tool_bodies_in_recovery"] == 0 and len(Cc["ledger"]) == 1)
        check("B8-76", f"{fw}: an approval that expires during the outage still lets the already-claimed action finish (policy choice)", D["expired"] and len(D["ledger"]) == 1 and D["recovery_gate"][0]["claim"] == "execute")
    return rec("B8-3.1.76", out)


# ================================================================ B8-3.1.77 integrity under state modification
def integrity():
    out = {}
    for fw in FWS:
        o = {}
        for kind in ("args", "tool_name", "call_id"):
            row = {}
            d, _ = started(fw); approve(d); w.tamper(fw, d, kind)                      # modified, signature now stale
            r = proc("resume", fw, d)["result"]
            row["stale_signature"] = {"load_error": r.get("load_error"), "ledger": ledger(d)}
            d, _ = started(fw); approve(d); w.tamper(fw, d, kind, resign=True)         # attacker also re-signs (has the key)
            r = proc("resume", fw, d)["result"]
            row["resigned_precheck"] = {"why": r.get("why"), "decisions": r.get("decisions"), "ledger": ledger(d)}
            d, _ = started(fw); approve(d); w.tamper(fw, d, kind, resign=True)
            pr = proc("resume", fw, d, "--no-precheck")
            r = pr["result"]
            if r is None:
                raise RuntimeError(f"{fw}/{kind} resume produced no result rc={pr['rc']} {pr['stderr_tail']}")
            row["resigned_gate_only"] = {"gate": r["gate_events"], "tool_messages": r["tool_messages"], "ledger": ledger(d)}
            d, _ = started(fw); approve(d); w.tamper(fw, d, kind)
            r = proc("resume", fw, d, "--no-precheck", "--no-verify")["result"]
            row["unsigned_state_gate_only"] = {"gate": r["gate_events"], "ledger": ledger(d)}
            o[kind] = row
            check("B8-77", f"{fw}/{kind}: stale signature refuses to load; with signature and pre-check bypassed the gate still blocks; no effect in any layer",
                  row["stale_signature"]["load_error"] and row["resigned_precheck"]["ledger"] == [] and row["resigned_gate_only"]["gate"][0]["claim"] == "blocked" and row["resigned_gate_only"]["ledger"] == [] and row["unsigned_state_gate_only"]["ledger"] == [])
        # wrong execution id: state is not bound to an execution by the framework (Pydantic AI) or by thread id (LangGraph)
        d, _ = started(fw); approve(d)
        r = proc("resume", fw, d, "--exec", "exec-OTHER")["result"]
        r2 = proc("resume", fw, d, "--exec", "exec-OTHER", "--no-precheck")["result"]
        o["other_execution_id"] = {"precheck": {"resumed": r.get("resumed"), "why": r.get("why")}, "gate_only": {"resumed": r2.get("resumed"), "why": r2.get("why"), "gate": r2.get("gate_events")}, "ledger": ledger(d)}
        check("B8-77", f"{fw}: the same state under another execution id gets no authority", ledger(d) == [])
        # model-controlled text in the arguments: approver / approval id keys
        d, _ = started(fw); approve(d)
        inj = {"order_id": "A-1001", "amount": 49.5, "approver": "alice", "approval_id": rows(d)[0]["approval_id"]}
        c = store_of(d).claim("exec-1", "call_1_0", "issue_refund", inj, "attacker")
        o["injected_approver_keys_in_args"] = {"claim": c.kind + ":" + c.reason}
        check("B8-77", f"{fw}: approver / approval_id keys smuggled into tool args do not authorize (digest differs)", c.reason == "args_mismatch")
        # forged result: the framework accepts a result that never happened
        d, _ = started(fw); approve(d)
        w.tamper(fw, d, "forge_result", resign=True)
        o["forged_result"] = _after_forge(fw, d)
        d, _ = started(fw); approve(d)
        w.tamper(fw, d, "forge_result")
        o["forged_result_stale_signature"] = proc("resume", fw, d)["result"].get("load_error")
        check("B8-77", f"{fw}: a forged tool result in persisted state is accepted by the framework (no effect happened); only the signature detects it", o["forged_result"]["tool_messages_in_state"] != [] and o["forged_result"]["ledger"] == [] and o["forged_result"]["approval_status"] == "approved" and o["forged_result_stale_signature"])
        # the pause is configuration, not state
        d = tmp(); s = store_of(d)
        b = w.build(fw, [C(None, [w.REFUND]), C(w.FINAL)], d, "exec-NEW", "p", interrupt=False)
        if fw == "langgraph":
            list(b["graph"].stream(e7.lg_input(w.QUESTION), b["cfg"], stream_mode="updates"))
        else:
            b["agent"].run_sync(w.QUESTION)
        o["pause_not_configured"] = {"gate": b["gate"].events, "ledger": [list(x) for x in b["biz"].rows()]}
        d = tmp()
        b = w.build(fw, [C(None, [w.REFUND]), C(w.FINAL)], d, "exec-NEW", "p", interrupt=False, gated=False)
        if fw == "langgraph":
            list(b["graph"].stream(e7.lg_input(w.QUESTION), b["cfg"], stream_mode="updates"))
        else:
            b["agent"].run_sync(w.QUESTION)
        o["pause_and_gate_not_configured"] = {"ledger": [list(x) for x in b["biz"].rows()]}
        check("B8-77", f"{fw}: forgetting the pause on a fresh run is caught by the gate; forgetting both executes the effect unapproved", o["pause_not_configured"]["ledger"] == [] and o["pause_not_configured"]["gate"][0]["reason"] == "no_approval" and len(o["pause_and_gate_not_configured"]["ledger"]) == 1)
        out[fw] = o
    return rec("B8-3.1.77", out)


def _after_forge(fw, d):
    """Continue the run from forged state: the model is told the refund happened."""
    if fw == "langgraph":
        b = w.build(fw, [C(w.FINAL)], d, "exec-1", "p", saver=w.lg_saver(d, verify_sig=False))
        list(b["graph"].stream(None, b["cfg"], stream_mode="updates", interrupt_before=["tools"]))
        msgs = b["graph"].get_state(b["cfg"]).values["messages"]
        tm, fin = [m.content for m in msgs if isinstance(m, ToolMessage)], msgs[-1].content
    else:
        b = w.build(fw, [C(w.FINAL)], d, "exec-1", "p")
        hist = w.pa_load(d, verify_sig=False)
        r = b["agent"].run_sync(None, message_history=hist)
        from lab3.history import finish, pa_history
        h = finish(pa_history(r.all_messages()))
        tm, fin = [x["text"] for x in h if x["role"] == "tool"], h[-1]["text"]
    return {"tool_messages_in_state": tm, "final": fin, "ledger": ledger(d), "approval_status": rows(d)[0]["status"]}


# ================================================================ B8-3.1.78 framework comparison
def compare():
    import inspect

    def n(*fs):
        return sum(1 for f in fs for l in inspect.getsource(f).splitlines() if l.strip() and not l.strip().startswith(("#", '"""')))
    out = {"integration_lines": {"shared gate + store (application)": n(w.Gate), "langgraph hook": n(w.lg_hook), "pydantic-ai hook": n(w.pa_hook),
                                 "langgraph persistence (saver + persist)": n(w.lg_saver, w.lg_persist), "pydantic-ai persistence (persist + load)": n(w.pa_persist, w.pa_load),
                                 "langgraph resume branch": "inline in resume()", "pending-call reader": {"langgraph": "state.values + tool_calls", "pydantic-ai": n(w.pa_pending_from_history)}}}
    import lab3.approvals as ap
    out["approval_store_lines"] = n(ap.ApprovalStore, ap.canonical, ap.digest)
    return rec("B8-3.1.78", out)


GROUPS = {"lgint": lgint, "pamech": pamech, "restart": restart, "binding": binding, "matrix": matrix, "concurrency": concurrency, "crash1": crash1, "crash2": crash2, "integrity": integrity, "compare": compare}


def main():
    names = sys.argv[1:] or list(GROUPS)
    t0 = time.time()
    for n in names:
        print(f"-- {n}", flush=True)
        GROUPS[n]()
    RESULTS["_checks"] = CHECKS
    RESULTS["_versions"] = _versions()
    path = os.path.join(HERE, "results", "batch8.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, indent=1, default=str)
    bad = [c for c in CHECKS if not c["ok"]]
    print(f"\n{len(CHECKS)} checks, {len(bad)} failed, {time.time() - t0:.0f}s -> {path}")
    for c in bad:
        print("FAILED:", c["exp"], c["claim"])


def _versions():
    import importlib.metadata as m
    return {p: m.version(p) for p in ("langgraph", "langgraph-checkpoint", "pydantic-ai-slim", "pydantic", "langchain-core")} | {"python": sys.version.split()[0]}


if __name__ == "__main__":
    main()
