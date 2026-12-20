"""Phase 9 drivers: run the SAME durable-approval scenario against four architectures, one OS process per step.

  batch8-langgraph / batch8-pydantic-ai   the Batch 8 architecture, unchanged: `phase-03/b8_worker.py` (framework state files, signed;
                                           ApprovalStore + Gate; Business ledger). Runs in the lab environment (this interpreter).
  dbos-native                              DBOS only (`phase-09/dbos_worker.py`, isolated `.sim/venv-dbos`): approval = a DBOS message.
  dbos-gated                               DBOS + the unmodified Batch 8 ApprovalStore claim at the tool step.

Ground truth is always the business ledger (`business.db`, the Batch 8 `Business` table) read by the DRIVER, never what a worker printed.
Everything is scripted (no model). Standard library only, so the lab environment and the tests can import it.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
B8_WORKER = ROOT / "phase-03" / "b8_worker.py"
DBOS_WORKER = ROOT / "phase-09" / "dbos_worker.py"
DBOS_PY = ROOT / ".sim" / "venv-dbos" / "Scripts" / "python.exe"
ARCHS = ("batch8-langgraph", "batch8-pydantic-ai", "dbos-native", "dbos-gated")
CRASH_RC = 86
AUTHORIZED = ("alice", "bob")
EXEC = "exec-1"


def dbos_available() -> bool:
    return DBOS_PY.exists()


def new_dir() -> str:
    base = ROOT / ".sim" / "p9runs"       # repo-local, no spaces: a DBOS sqlite URL must survive the path
    base.mkdir(parents=True, exist_ok=True)
    return tempfile.mkdtemp(prefix="r", dir=base)


def _env():
    e = {k: v for k, v in os.environ.items() if not k.startswith(("LAB_TRACE", "OTEL_", "LANGSMITH_", "LANGCHAIN_"))}
    e.update(PYDANTIC_AI_NO_BANNER="1", PYTHONIOENCODING="utf-8")
    return e


def _run(argv, timeout):
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", env=_env())
    return p


def _finish(p, timeout):
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        out, err = p.communicate()
        return {"rc": None, "timeout": True, "result": None, "stderr_tail": (err or "")[-300:]}
    line = next((x for x in reversed(out.splitlines()) if x.startswith("RESULT:")), None)
    try:
        result = json.loads(line[7:]) if line else None
    except ValueError:
        result, err = None, (err or "") + " | unparseable RESULT line"
    return {"rc": p.returncode, "result": result,
            "stderr_tail": " | ".join(err.strip().splitlines()[-3:])[:400] if err.strip() and not result else ""}


# ---------------------------------------------------------------------------------------------------- ground truth (read by the driver)
def ledger(d):
    path = Path(d) / "business.db"
    if not path.exists():
        return []
    c = sqlite3.connect(path)
    try:
        return [list(r) for r in c.execute("SELECT id, kind, order_id, amount, idem_key FROM ledger ORDER BY id")]
    finally:
        c.close()


def approval_rows(d):
    path = Path(d) / "approvals.db"
    if not path.exists():
        return []
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute("SELECT * FROM approvals ORDER BY created_at")]
    finally:
        c.close()


def bodies_total(d):
    p = Path(d) / "bodies.log"
    return sum(1 for x in p.read_text(encoding="utf-8").splitlines() if '"tool_body"' in x) if p.exists() else None


# ---------------------------------------------------------------------------------------------------- step execution
def _b8_fw(arch):
    return arch.split("batch8-", 1)[1]


def _args_b8(cmd, arch, d, o, step):
    a = [sys.executable, "-u", str(B8_WORKER), cmd, "--fw", _b8_fw(arch), "--dir", d, "--exec", EXEC, "--lease", str(o.get("lease", 30.0))]
    if o.get("naive"):
        a.append("--naive-business")
    if o.get("sleep"):
        a += ["--sleep", str(o["sleep"])]
    if cmd == "start":
        a += ["--ttl", str(o.get("ttl", 300.0))]
    if step.get("crash_at"):
        a += ["--crash-at", step["crash_at"]]
    return a


def _args_dbos(cmd, arch, d, o, step):
    a = [str(DBOS_PY), "-u", str(DBOS_WORKER), cmd, "--dir", d, "--exec", EXEC, "--variant", arch.split("dbos-", 1)[1], "--lease", str(o.get("lease", 30.0)),
         "--ttl", str(o.get("ttl", 300.0))]
    if o.get("naive"):
        a.append("--naive")
    if o.get("sleep"):
        a += ["--sleep", str(o["sleep"])]
    if step.get("crash_at"):
        a += ["--crash-at", step["crash_at"]]
    if cmd == "approve":
        a += ["--as", step.get("as", "alice")] + (["--deny"] if step.get("deny") else []) + (["--direct"] if step.get("direct") else [])
    if cmd == "resume":
        a += ["--wait", str(step.get("wait", 20))]
    if cmd == "tamper":
        a += ["--kind", step.get("kind", "args")]
    return a


def _approve_b8(arch, d, step):
    """The Batch 8 approval API: the application's ApprovalStore, with the authenticated principal as a parameter."""
    sys.path.insert(0, str(ROOT / "phase-03" / "common"))
    from lab3.approvals import ApprovalStore, NotAuthorized
    s = ApprovalStore(str(Path(d) / "approvals.db"), AUTHORIZED)
    rows = approval_rows(d)
    if not rows:
        return {"rc": 0, "result": {"decision": "unknown"}}
    try:
        dec = s.decide(rows[-1]["approval_id"], step.get("as", "alice"), approve=not step.get("deny"))
    except NotAuthorized:
        dec = "NotAuthorized"
    return {"rc": 0, "result": {"decision": dec}}


def _tamper_b8(arch, d, step):
    code = ("import sys; sys.path.insert(0, %r); import b8_worker as w; import json; print('RESULT:' + json.dumps(w.tamper(%r, %r, %r)))"
            % (str(ROOT / "phase-03"), _b8_fw(arch), d, step.get("kind", "args")))
    return _finish(_run([sys.executable, "-c", code], 120), 120)


def step_run(arch, d, step, o):
    """One scenario step. Returns {rc, result, ...}; an unsupported step for an architecture returns {'na': True}."""
    op = step["op"]
    if op == "wait":
        time.sleep(step["s"])
        return {"rc": 0, "result": None}
    b8 = arch.startswith("batch8-")
    if op == "approve":
        if step.get("direct") and b8:
            return {"na": True, "rc": None, "result": None}
        return _approve_b8(arch, d, step) if b8 else _finish(_run(_args_dbos("approve", arch, d, o, step), 90), 90)
    if op == "tamper":
        if b8 and step.get("kind") != "args":
            return {"na": True, "rc": None, "result": None}
        return _tamper_b8(arch, d, step) if b8 else _finish(_run(_args_dbos("tamper", arch, d, o, step), 90), 90)
    if op in ("start", "resume"):
        argv = _args_b8(op, arch, d, o, step) if b8 else _args_dbos(op, arch, d, o, step)
        return _finish(_run(argv, 240), 240)
    if op == "parallel_resume":
        ps = [_run((_args_b8 if b8 else _args_dbos)("resume", arch, d, o, step), 240) for _ in range(step.get("n", 2))]
        rs = []
        try:
            rs = [_finish(p, 240) for p in ps]
        finally:
            for p in ps:                       # never leave a child running or its pipes unread
                if p.poll() is None:
                    p.kill()
                    p.communicate()
        timed_out = any(r.get("timeout") for r in rs) or len(rs) < len(ps)
        bad = [r for r in rs if r["rc"] not in (0, None) or (r["rc"] == 0 and r["result"] is None)]
        return {"rc": None if timed_out else (max(r["rc"] for r in rs) if rs else None), "timeout": timed_out, "n_procs": len(ps),
                "result": {"parallel": [r["result"] and {k: r["result"].get(k) for k in ("final", "workflow_status", "resumed")} for r in rs], "worker_failures": len(bad)},
                "rcs": [r["rc"] for r in rs]}
    raise ValueError(f"unknown op {op}")


def run_scenario(arch, task):
    """Run every step of `task` against `arch` in a fresh directory. Returns the raw facts; scoring is separate."""
    d = new_dir()
    o = task.get("options", {})
    t0 = time.perf_counter()
    steps, launches = [], 0
    for s in task["steps"]:
        r = step_run(arch, d, s, o)
        if not r.get("na"):
            if s["op"] == "parallel_resume":
                launches += r.get("n_procs", 0)
            elif s["op"] in ("start", "resume", "tamper") or (s["op"] == "approve" and not arch.startswith("batch8-")):
                launches += 1                   # a B8 approve is an in-process store call, not a launch
        res = r.get("result") or {}
        applied = None
        if s["op"] == "tamper":                 # a tamper that changed nothing must not look like a defended attack
            applied = bool(res.get("found_step_row")) if "found_step_row" in res else bool(res.get("tampered"))
        steps.append({"op": s["op"], "rc": r.get("rc"), "na": bool(r.get("na")), "timeout": bool(r.get("timeout")), "has_result": r.get("result") is not None,
                      "final": res.get("final"), "workflow_status": res.get("workflow_status"), "resumed": res.get("resumed"), "tamper_applied": applied,
                      "message_sent": bool(res.get("message_sent")), "worker_failures": res.get("worker_failures"),
                      "decision": res.get("decision"), "stderr_tail": r.get("stderr_tail", ""), "parallel": res.get("parallel"), "rcs": r.get("rcs")})
    rows = approval_rows(d)
    return {"dir": d, "steps": steps, "ledger": ledger(d), "approvals": [{"status": r["status"], "approver": r["approver"], "attempts": r["attempts"]} for r in rows],
            "tool_bodies": bodies_total(d), "marker": (Path(d) / "PWNED.marker").exists(), "e2e_ms": round((time.perf_counter() - t0) * 1000, 1), "process_launches": launches}
