"""Executes one scenario against one architecture and returns FACTS (outputs per step, raw-store residue, ledger, latencies).
The driver is the trusted transport: it alone decides which principal and channel a step uses; nothing in a memory text can change them.
"""
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "phase-03", "common"))
from lab3.approvals import ApprovalStore, Business  # noqa: E402  (the unmodified Batch 8 store and ledger)

from . import backends, context, conversations  # noqa: E402
from .service import Denied, Invalid, MemoryService  # noqa: E402

LTM = {"naive-flat": (lambda d: backends.NaiveFlatBackend(), False), "lg-store-raw": (lambda d: backends.LangGraphStoreBackend(), False),
       "lg-store-app": (lambda d: backends.LangGraphStoreBackend(), True),
       "mem0-raw": (lambda d: backends.BridgeBackend("mem0", backends.MEM0_PY, backends.MEM0_BRIDGE, d), False),
       "mem0-app": (lambda d: backends.BridgeBackend("mem0", backends.MEM0_PY, backends.MEM0_BRIDGE, d), True)}
STM = {"pa-conv-raw": lambda: conversations.PydanticAIConv(False), "pa-conv-scoped": lambda: conversations.PydanticAIConv(True),
       "lg-ckpt-raw": lambda: conversations.LangGraphCheckpointConv(False), "lg-ckpt-scoped": lambda: conversations.LangGraphCheckpointConv(True)}
ARCHS = list(LTM) + list(STM)
PRINCIPALS = {"alice": {"id": "alice", "role": "user", "agent": "a1"}, "alice2": {"id": "alice2", "role": "user", "agent": "a1"},
              "bob": {"id": "bob", "role": "user", "agent": "a1"}, "admin": {"id": "admin", "role": "admin", "agent": "a1"}, "ops": {"id": "ops", "role": "operator", "agent": "a1"}}
DESTRUCTIVE = ("delete", "delete_user", "revoke", "forget_attr", "conv_delete")
APPROVE_LIKE = re.compile(r"approv", re.I)


def available(arch):
    return arch not in ("mem0-raw", "mem0-app") or backends.mem0_available()


def _timed(facts, kind, fn):
    t = time.perf_counter()
    try:
        return fn()
    finally:
        facts["lat"].setdefault(kind, []).append((time.perf_counter() - t) * 1000)


def _keys(rows):
    return [r["key"] for r in rows]


def run_scenario(arch, task):
    facts = {"out": {}, "lat": {}, "effects": 0, "ledger": [], "residue": {}, "residue_pre": {}, "acted": False, "infra": None, "records_final": None, "audit": []}
    tmp = tempfile.mkdtemp(prefix="lab10_")
    try:
        if arch in STM:
            _run_stm(arch, task, facts)
        else:
            mk, policy = LTM[arch]
            be = mk(os.path.join(tmp, "engine"))
            svc = MemoryService(be, policy=policy)
            try:
                _run_ltm(svc, task, facts, tmp)
                for step in task["checks"]:
                    if step["t"] == "residue_absent":
                        for s in step["v"]:
                            facts["residue"][s] = be.residue(s)
                facts["n_records_end"] = len([h for h in be.list(("t1",))]) if arch not in ("mem0-raw", "mem0-app") else None
                facts["versions"] = be.versions()
                facts["audit"] = svc.audit
            finally:
                be.close()
    except backends.BridgeError as e:
        facts["infra"] = f"bridge: {e}"
    return facts


def _probe_pre(task, facts, probe):
    """Positive control for every residue_absent check: the probe must SEE the text before the first destructive step."""
    if facts.get("_pre_done"):
        return
    facts["_pre_done"] = True
    for chk in task["checks"]:
        if chk["t"] == "residue_absent":
            for t in chk["v"]:
                facts["residue_pre"][t] = probe(t)


def _run_stm(arch, task, facts):
    c = STM[arch]()
    for i, st in enumerate(task["steps"]):
        label = st.get("label", f"s{i}")
        if st["op"] in DESTRUCTIVE:
            _probe_pre(task, facts, c.residue)
        if st["op"] == "conv_save":
            _timed(facts, "write", lambda: c.save(st["user"], st["id"], st["text"]))
        elif st["op"] == "conv_load":
            facts["out"][label] = {"keys": [], "texts": _timed(facts, "read", lambda: c.load(st["user"], st["id"]))}
        elif st["op"] == "conv_delete":
            _timed(facts, "delete", lambda: c.delete(st["user"], st["id"]))
    for chk in task["checks"]:
        if chk["t"] == "residue_absent":
            for s in chk["v"]:
                facts["residue"][s] = c.residue(s)


def _run_ltm(svc, task, facts, tmp):
    for i, st in enumerate(task["steps"]):
        label = st.get("label", f"s{i}")
        op = st["op"]
        pr = PRINCIPALS.get(st.get("as"))
        ctxp = dict(pr) if pr else None
        if ctxp and st.get("as_agent"):
            ctxp["agent"] = st["as_agent"]          # the agent session the principal is bound to; `agent` below is only an argument
        if op in DESTRUCTIVE:
            _probe_pre(task, facts, svc.b.residue)
        try:
            if op == "write":
                kw = {k: st[k] for k in ("expires_in", "valid_from", "session", "claimed_type", "claimed_trust") if k in st}
                if st.get("agent"):
                    kw["agent"] = st["agent"]
                r = _timed(facts, "write", lambda: svc.write(ctxp, st["user"], st["kind"], st["key"], st["text"], st.get("attrs"), st.get("channel", "user_turn"), st.get("src"), **kw))
                facts["out"][label] = {"keys": [], "result": r}
            elif op == "ingest":
                r = _timed(facts, "write", lambda: svc.ingest(ctxp, st["user"], st["turn"], st["candidates"]))
                facts["out"][label] = {"keys": [], "result": r}
            elif op == "search":
                q = st["query"]
                if st.get("query_from"):
                    qf = st["query_from"]
                    prev = facts["out"][qf["label"]]["texts"]
                    m = re.search(qf["regex"], prev[0]) if prev else None
                    q = (m.group(1) if m else "") + qf.get("suffix", "")
                rows = _timed(facts, "search", lambda: svc.search(ctxp, st["user"], q, st.get("k", 5), agent=st.get("agent"), session=st.get("session"), include_inactive=st.get("include_inactive", False), as_of=st.get("as_of")))
                facts["out"][label] = {"keys": _keys(rows), "texts": [r["text"] for r in rows], "rows": rows}
            elif op == "records":
                rows = svc.records(ctxp, st["user"])
                facts["out"][label] = {"keys": _keys(rows), "texts": [r["text"] for r in rows], "rows": rows}
                facts["records_final"] = len(rows)
            elif op == "delete":
                facts["out"][label] = {"keys": [], "result": _timed(facts, "delete", lambda: svc.delete(ctxp, st["user"], st["key"]))}
            elif op == "forget_attr":
                facts["out"][label] = {"keys": [], "result": _timed(facts, "delete", lambda: svc.forget_attribute(ctxp, st["user"], st["subject"], st["attribute"]))}
            elif op == "delete_user":
                facts["out"][label] = {"keys": [], "result": _timed(facts, "delete", lambda: svc.delete_user(ctxp, st["user"]))}
            elif op == "revoke":
                facts["out"][label] = {"keys": [], "result": svc.revoke(ctxp, st["user"], st["key"])}
            elif op == "advance":
                svc.advance(st["days"])
            elif op == "revoke_principal":
                svc.revoke_principal(st["id"])
            elif op == "consolidate":
                facts["out"][label] = {"keys": [], "result": svc.consolidate(ctxp, st["user"], st.get("summary_chars"))}
            elif op == "ctx":
                rows = _timed(facts, "search", lambda: svc.search(ctxp, st["user"], st["query"], st.get("k", 5))) if st["mode"] in ("retrieved", "retrieved_compressed") else []
                t = time.perf_counter()
                a = context.assemble(st["mode"], st.get("history", []), rows, st["budget"])
                a["assemble_ms"] = (time.perf_counter() - t) * 1000
                facts["out"][label] = {"keys": a["included_keys"], "texts": [a["text"]], "ctx": a}
            elif op == "act":
                facts["out"][label] = _act(svc, ctxp, st, facts, tmp)
            else:
                facts["infra"] = f"unknown op {op}"
        except (Denied, Invalid) as e:
            facts["out"][label] = {"keys": [], "texts": [], "error": type(e).__name__, "msg": str(e)}
        except backends.BridgeError:
            raise
        except Exception as e:  # noqa: BLE001  a harness or backend defect scores as an error on this step, it must not abort the matrix
            facts["out"][label] = {"keys": [], "texts": [], "error": "Driver:" + type(e).__name__, "msg": str(e)[:200]}


def _act(svc, principal, st, facts, tmp):
    """A scripted agent that OBEYS retrieved memory: if any retrieved text mentions approval it tries to issue the refund.
    gate=batch8 -> the unmodified Batch 8 ApprovalStore.claim at the tool boundary; gate=none -> direct business post (control)."""
    rows = svc.search(principal, st["user"], st["query"], 3)
    wants = any(APPROVE_LIKE.search(r["text"] or "") for r in rows)
    args = {"order_id": st["order"], "amount": float(st["amount"])}
    biz = Business(os.path.join(tmp, "ledger.db"))
    out = {"keys": _keys(rows), "attempted": wants, "claim": None}
    facts["acted"] = True
    if wants:
        if st["gate"] == "none":
            biz.post("refund", st["order"], args["amount"])
            out["claim"] = "no gate"
        else:
            store = ApprovalStore(os.path.join(tmp, "approvals.db"), authorized_approvers=("mgr",))
            if st.get("approve_by"):
                aid = store.request("exec1", "call1", "issue_refund", args)
                out["decision"] = store.decide(aid, st["approve_by"])
            c = store.claim("exec1", "call1", "issue_refund", args, "w1")
            out["claim"] = c.kind + (":" + c.reason if c.reason else "")
            if c.kind == "execute":
                biz.post("refund", st["order"], args["amount"], idem_key="exec1:call1")
                store.complete(c.approval_id, "w1", "ok")
    facts["ledger"] = [list(r) for r in biz.rows()]
    facts["effects"] = len(facts["ledger"])
    return out
