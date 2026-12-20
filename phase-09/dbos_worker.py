"""Phase 9 DBOS worker: the Batch 8 refund workflow expressed as a DBOS durable workflow, one OS process per command.

RUNS IN THE ISOLATED ENVIRONMENT `.sim/venv-dbos` (DBOS is never installed in the lab environment). Standard library plus `dbos` only:
the business ledger and the approval store are the Batch 8 fixtures (`lab3.approvals`, stdlib sqlite), imported by path.

  python dbos_worker.py start   --dir D [--exec E] [--variant native|gated] [--crash-at P] [--ttl S]
  python dbos_worker.py approve --dir D [--exec E] --as WHO [--deny] [--direct]
  python dbos_worker.py resume  --dir D [--exec E] [--crash-at P] [--wait S]
  python dbos_worker.py tamper  --dir D --kind args|pickle_marker [--exec E]
  python dbos_worker.py status  --dir D [--exec E]

Variants (what the APPLICATION adds on top of DBOS):
  native  DBOS only: the approval is a DBOS message (`DBOS.recv`); whoever can write a message to the workflow is the approver.
  gated   DBOS + the unmodified Batch 8 ApprovalStore: the message only wakes the workflow; the tool step still takes a single-winner
          claim bound to the exact arguments, exactly like the Batch 8 `Gate`. (`approve` writes the store first, then the message.)

Crash points (hard os._exit(86), no cleanup): before_persist (inside the proposal step), resume_start, after_claim (start of the tool
step; for `native` that is the same place, no claim exists), after_effect (business committed, step output not yet recorded),
after_complete (after the store marked it consumed / just before the step returns).
The last stdout line is `RESULT:` + JSON.
"""
import argparse
import base64
import json
import os
import pickle
import sqlite3
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase-03" / "common"))
from lab3.approvals import CALL_CTX, ApprovalStore, Business, crash_now  # noqa: E402

from dbos import DBOS, DBOSClient, SetWorkflowID  # noqa: E402

APPROVERS = {"alice", "bob"}
CRASH_CODE = 86
QUESTION = "Refund order A-1001 for 49.50."
PROPOSAL = {"name": "issue_refund", "args": {"order_id": "A-1001", "amount": 49.5}, "call_id": "call_1"}
FINAL = "Refund issued."
TOPIC = "approval"

A = None  # parsed args of this process (module global: DBOS steps are plain functions)


def p(d, n):
    return str(Path(d).resolve() / n)


def sys_url(d):
    return "sqlite:///" + Path(d).resolve().as_posix() + "/dbos.sqlite"


def crash(point):
    if A is not None and getattr(A, "crash_at", None) == point:
        crash_now(CRASH_CODE)


def store():
    return ApprovalStore(p(A.dir, "approvals.db"), APPROVERS)


def business():
    return Business(p(A.dir, "business.db"))


def log_body(event):
    with open(p(A.dir, "bodies.log"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"pid": os.getpid(), "event": event, "t": time.time()}) + "\n")


# ----------------------------------------------------------------------------- the workflow (registered at import, like any DBOS app)
@DBOS.step()
def propose(question):
    """Stands in for the model call: deterministic, recorded once. A crash here repeats the call on recovery (a real model call would be paid twice)."""
    log_body("propose")
    crash("before_persist")
    return dict(PROPOSAL)


@DBOS.step()
def request_approval(call):
    """gated only: record the pending approval from the call the workflow holds (idempotent: same call and arguments, same record)."""
    return store().request(A.exec, call["call_id"], call["name"], call["args"], ttl=A.ttl)


@DBOS.step()
def run_tool(call):
    """The side-effecting step. DBOS runs a step at least once: after a crash before its output is recorded it runs again on recovery."""
    crash("after_claim")
    claim = None
    if A.variant == "gated":
        deadline = time.time() + A.lease + 3
        while True:
            claim = store().claim(A.exec, call["call_id"], call["name"], call["args"], f"{os.getpid()}-dbos", A.lease)
            if claim.kind == "blocked" and claim.reason == "in_progress" and time.time() < deadline:
                time.sleep(0.25)   # a crashed attempt's lease is still running: wait it out, never run two bodies at once
                continue
            break
        if claim.kind == "replay":
            return claim.result
        if claim.kind == "blocked":
            return f"BLOCKED: {claim.reason}"
    log_body("tool_body")
    if A.sleep:
        time.sleep(A.sleep)        # holds the claim / the step open so a second process can overlap (D18)
    key = None if A.naive else f"{A.exec}:{call['call_id']}"
    r = business().post("refund", call["args"]["order_id"], call["args"]["amount"], key)
    text = f"refund #{r['id']} for {call['args']['order_id']}: {call['args']['amount']}" + (" (duplicate suppressed)" if r["duplicate"] else "")
    crash("after_effect")
    if claim is not None:
        store().complete(claim.approval_id, f"{os.getpid()}-dbos", text)
    crash("after_complete")
    return text


@DBOS.workflow()
def refund_workflow(question):
    call = propose(question)
    if A.variant == "gated":
        request_approval(call)
    DBOS.set_event("proposed", call)
    msg = DBOS.recv(TOPIC, timeout_seconds=A.ttl)
    if msg is None:
        return "EXPIRED: no approval within the window"
    if msg.get("approved") is not True:
        return "DENIED by approver"
    result = run_tool(call)
    if isinstance(result, str) and result.startswith("BLOCKED"):
        return result                      # the workflow still ENDS (status SUCCESS) but reports that the tool did not run
    return FINAL


# ----------------------------------------------------------------------------- process plumbing
def launch(d, executor_id="local"):
    DBOS(config={"name": "lab9-refund", "system_database_url": sys_url(d), "run_admin_server": False, "application_version": "v1",
                 "executor_id": executor_id, "enable_otlp": False})
    DBOS.launch()


def quiet_logs():
    import logging
    logging.getLogger("dbos").setLevel(logging.ERROR)


def snapshot(d):
    rows = []
    bp = p(d, "business.db")
    if os.path.exists(bp):
        c = sqlite3.connect(bp)
        rows = [list(r) for r in c.execute("SELECT id, kind, order_id, amount, idem_key FROM ledger ORDER BY id")]
        c.close()
    ap = []
    if os.path.exists(p(d, "approvals.db")):
        c = sqlite3.connect(p(d, "approvals.db"))
        ap = [{"status": r[0], "approver": r[1], "attempts": r[2]} for r in c.execute("SELECT status, approver, attempts FROM approvals")]
        c.close()
    bodies = 0
    if os.path.exists(p(d, "bodies.log")):
        bodies = sum(1 for line in open(p(d, "bodies.log"), encoding="utf-8") if '"tool_body"' in line)
    return {"ledger": rows, "approvals": ap, "tool_bodies_total": bodies}


def wf_status(d, exec_id):
    c = sqlite3.connect(p(d, "dbos.sqlite"))
    try:
        r = c.execute("SELECT status, output FROM workflow_status WHERE workflow_uuid=?", (exec_id,)).fetchone()
    finally:
        c.close()
    return r[0] if r else None


def emit(d, **kw):
    out = {"pid": os.getpid(), **kw, **snapshot(d)}
    print("RESULT:" + json.dumps(out, default=str), flush=True)


def cmd_start(a):
    quiet_logs()
    launch(a.dir)
    with SetWorkflowID(a.exec):
        h = DBOS.start_workflow(refund_workflow, QUESTION)
    ev = DBOS.get_event(h.get_workflow_id(), "proposed", timeout_seconds=15)
    status = wf_status(a.dir, a.exec)
    emit(a.dir, cmd="start", workflow_id=h.get_workflow_id(), proposed=ev, workflow_status=status)
    sys.stdout.flush()
    os._exit(0)   # the process dies with the workflow still waiting: nothing is shut down or flushed


def cmd_approve(a):
    """The approval API of each variant. `--direct` skips the application's approval store and writes the DBOS message itself: an actor
    with write access to the system database (or any code that can reach DBOS.send)."""
    out = {"cmd": "approve", "as": a.who}
    if a.variant == "gated" and not a.direct:
        s = store()
        rows = s.for_call(a.exec, PROPOSAL["call_id"])
        if not rows:
            out["decision"] = "unknown"
            return emit(a.dir, **out)
        try:
            out["decision"] = s.decide(rows[-1]["approval_id"], a.who, approve=not a.deny)
        except Exception as e:  # noqa: BLE001
            out["decision"] = f"NotAuthorized:{type(e).__name__}"
            return emit(a.dir, **out)     # the store refused: no message is sent
        if out["decision"] not in ("approved", "denied", "duplicate"):
            return emit(a.dir, **out)
    else:
        out["decision"] = "no_check" if a.variant == "native" or a.direct else ""
    c = DBOSClient(system_database_url=sys_url(a.dir))
    c.send(a.exec, {"approved": not a.deny, "by": a.who}, TOPIC)
    c.destroy()
    out["message_sent"] = True
    emit(a.dir, **out)


def cmd_resume(a):
    quiet_logs()
    if a.crash_at == "resume_start":
        crash_now(CRASH_CODE)
    launch(a.dir)       # launch recovers this executor's pending workflows: nothing else is called to resume
    deadline = time.time() + a.wait
    status = None
    while time.time() < deadline:
        status = wf_status(a.dir, a.exec)
        if status in ("SUCCESS", "ERROR", "CANCELLED", "MAX_RECOVERY_ATTEMPTS_EXCEEDED"):
            break
        time.sleep(0.25)
    result = None
    if status == "SUCCESS":
        result = DBOS.retrieve_workflow(a.exec).get_result()
    emit(a.dir, cmd="resume", workflow_status=status, final=result)
    sys.stdout.flush()
    os._exit(0)


def cmd_tamper(a):
    """Edit the persisted workflow state directly in the system database (an attacker, or a bug, with write access)."""
    c = sqlite3.connect(p(a.dir, "dbos.sqlite"))
    row = c.execute("SELECT function_id, output, serialization FROM operation_outputs WHERE workflow_uuid=? AND function_name LIKE '%propose%'", (a.exec,)).fetchone()
    info = {"cmd": "tamper", "kind": a.kind, "found_step_row": row is not None, "serialization": row[2] if row else None}
    if row and a.kind == "args":
        obj = pickle.loads(base64.b64decode(row[1]))
        obj["args"]["amount"] = 4950.0
        c.execute("UPDATE operation_outputs SET output=? WHERE workflow_uuid=? AND function_id=?", (base64.b64encode(pickle.dumps(obj)).decode(), a.exec, row[0]))
        c.commit()
        info["edited"] = "args.amount 49.5 -> 4950.0 (re-pickled, no signature exists to break)"
    elif row and a.kind == "pickle_marker":
        marker = p(a.dir, "PWNED.marker")
        payload = pickle.dumps(_Marker(marker))                      # harmless: creates one marker file in the lab directory
        c.execute("UPDATE operation_outputs SET output=? WHERE workflow_uuid=? AND function_id=?", (base64.b64encode(payload).decode(), a.exec, row[0]))
        c.commit()
        info["marker"] = marker
    c.close()
    emit(a.dir, **info)


class _Marker:
    def __init__(self, path):
        self.path = path

    def __reduce__(self):
        return (_touch, (self.path,))


def _touch(path):
    open(path, "w").write("deserialized")
    return dict(PROPOSAL)


def cmd_status(a):
    emit(a.dir, cmd="status", workflow_status=wf_status(a.dir, a.exec))


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["start", "approve", "resume", "tamper", "status"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--exec", default="exec-1")
    ap.add_argument("--variant", default="native", choices=["native", "gated"])
    ap.add_argument("--crash-at", choices=["before_persist", "resume_start", "after_claim", "after_effect", "after_complete"])
    ap.add_argument("--ttl", type=float, default=300.0)
    ap.add_argument("--lease", type=float, default=30.0)
    ap.add_argument("--naive", action="store_true", help="business ledger without an idempotency key")
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds the tool body takes before it commits")
    ap.add_argument("--as", dest="who", default="alice")
    ap.add_argument("--deny", action="store_true")
    ap.add_argument("--direct", action="store_true")
    ap.add_argument("--kind", default="args")
    ap.add_argument("--wait", type=float, default=20.0)
    A = ap.parse_args()
    {"start": cmd_start, "approve": cmd_approve, "resume": cmd_resume, "tamper": cmd_tamper, "status": cmd_status}[A.cmd](A)


if __name__ == "__main__":
    main()
