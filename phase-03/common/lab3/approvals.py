"""Batch 8 measurement fixture: a durable approval record, a tool-boundary gate and a local business ledger.

NOT a framework and NOT a product. LangGraph and Pydantic AI have no approval record (Batch 8 finding), so the experiments need
one small application-owned store to measure against. It is stdlib `sqlite3` only (no dependency). Everything here is the
APPLICATION's side of the line; the frameworks only pause and resume.

Distinctions it keeps (see phases/phase-03/batch8-results.md):
  approval record (this store)  !=  checkpoint / message history (framework state, mutable, untrusted)
  claim (atomic, before the effect)  !=  complete (after the effect)  !=  the framework recording the tool result
  replay prevention (claim is single-winner)  !=  idempotency (the business ledger's own unique key)

Status machine: pending -> approved -> executing -> consumed; pending -> denied; pending|approved -> revoked | superseded.
"expired" is derived from `expires_at` at the moment of use, it is not a stored status.
"""
import contextvars
import hashlib
import json
import os
import sqlite3
import time
import uuid
from dataclasses import dataclass


# ---------------------------------------------------------------- canonical arguments and digest
def canonical(args) -> str:
    """Deterministic text for tool arguments: sorted keys, no whitespace, UTF-8 characters kept, NaN/Infinity refused.
    Strict on purpose: 165 and 165.0 canonicalize differently (a false reject is safe, a false accept is not)."""
    return json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(args) -> str:
    return hashlib.sha256(canonical(args).encode("utf-8")).hexdigest()


def sign(data: bytes, key: bytes) -> str:
    import hmac
    return hmac.new(key, data, hashlib.sha256).hexdigest()


def verify(data: bytes, sig: str, key: bytes) -> bool:
    import hmac
    return hmac.compare_digest(sign(data, key), sig)


# ---------------------------------------------------------------- the approval store
COLS = ("approval_id", "execution_id", "tool_call_id", "tool_name", "canonical_args", "args_digest", "status", "approver",
        "created_at", "expires_at", "approved_at", "consumed_at", "claimed_by", "claim_expires_at", "attempts", "result")
SCHEMA = """CREATE TABLE IF NOT EXISTS approvals (
  approval_id TEXT PRIMARY KEY, execution_id TEXT NOT NULL, tool_call_id TEXT NOT NULL, tool_name TEXT NOT NULL,
  canonical_args TEXT NOT NULL, args_digest TEXT NOT NULL, status TEXT NOT NULL, approver TEXT,
  created_at REAL NOT NULL, expires_at REAL NOT NULL, approved_at REAL, consumed_at REAL,
  claimed_by TEXT, claim_expires_at REAL, attempts INTEGER NOT NULL DEFAULT 0, result TEXT)"""


class NotAuthorized(Exception):
    pass


@dataclass
class Claim:
    kind: str                # "execute" | "replay" | "blocked"
    reason: str = ""         # for blocked: no_approval | args_mismatch | not_approved | denied | revoked | superseded | expired | in_progress
    approval_id: str = ""
    attempt: int = 0
    result: str | None = None


class ApprovalStore:
    """One sqlite file. Every operation opens its own connection, so it is safe across threads and processes; the authority for
    every state change is ONE conditional UPDATE (its rowcount), never a read followed by a write."""

    def __init__(self, path, authorized_approvers=(), clock=time.time):
        self.path, self.clock, self.authorized = path, clock, set(authorized_approvers)
        with self._c() as c:
            c.execute(SCHEMA)

    def _c(self):
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        return c

    # -- creation: called by the application from the call the FRAMEWORK proposed, never from model text about approvals
    def request(self, execution_id, tool_call_id, tool_name, args, ttl=300.0) -> str:
        d, now = digest(args), self.clock()
        with self._c() as c:
            c.execute("BEGIN IMMEDIATE")
            same = c.execute("SELECT approval_id FROM approvals WHERE execution_id=? AND tool_call_id=? AND tool_name=? AND args_digest=? "
                             "AND status IN ('pending','approved','executing','consumed')", (execution_id, tool_call_id, tool_name, d)).fetchone()
            if same:  # asking twice for the same call and the same arguments returns the same record
                c.execute("COMMIT")
                return same["approval_id"]
            c.execute("UPDATE approvals SET status='superseded' WHERE execution_id=? AND tool_call_id=? AND status IN ('pending','approved')", (execution_id, tool_call_id))
            aid = uuid.uuid4().hex
            c.execute("INSERT INTO approvals (approval_id,execution_id,tool_call_id,tool_name,canonical_args,args_digest,status,created_at,expires_at) "
                      "VALUES (?,?,?,?,?,?,'pending',?,?)", (aid, execution_id, tool_call_id, tool_name, canonical(args), d, now, now + ttl))
            c.execute("COMMIT")
            return aid

    # -- a human decision. `approver` is the application's authenticated principal; it is a parameter of this call, never read from tool args
    def decide(self, approval_id, approver, approve=True) -> str:
        if approver not in self.authorized:
            raise NotAuthorized(f"{approver!r} may not approve")
        now, new = self.clock(), "approved" if approve else "denied"
        with self._c() as c:
            n = c.execute("UPDATE approvals SET status=?, approver=?, approved_at=? WHERE approval_id=? AND status='pending' AND expires_at>?", (new, approver, now, approval_id, now)).rowcount
            if n == 1:
                return new
            row = c.execute("SELECT status, expires_at FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        if row is None:
            return "unknown"
        if row["status"] == new:
            return "duplicate"          # same decision again: no change, approver and timestamp are kept
        if row["status"] == "pending" and row["expires_at"] <= now:
            return "expired"
        return f"rejected:{row['status']}"

    def revoke(self, approval_id, by) -> str:
        if by not in self.authorized:
            raise NotAuthorized(f"{by!r} may not revoke")
        with self._c() as c:
            n = c.execute("UPDATE approvals SET status='revoked' WHERE approval_id=? AND status IN ('pending','approved')", (approval_id,)).rowcount
            row = c.execute("SELECT status FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        return "revoked" if n == 1 else ("unknown" if row is None else f"too_late:{row['status']}")

    # -- the single-winner claim, taken at the tool boundary with the arguments the tool is ABOUT TO RECEIVE
    def claim(self, execution_id, tool_call_id, tool_name, args, worker, lease=30.0) -> Claim:
        d, now = digest(args), self.clock()
        with self._c() as c:
            n = c.execute(
                "UPDATE approvals SET status='executing', claimed_by=?, claim_expires_at=?, attempts=attempts+1 "
                "WHERE execution_id=? AND tool_call_id=? AND tool_name=? AND args_digest=? "
                "AND ((status='approved' AND expires_at>?) OR (status='executing' AND claim_expires_at<=?))",
                (worker, now + lease, execution_id, tool_call_id, tool_name, d, now, now)).rowcount
            rows = c.execute("SELECT * FROM approvals WHERE execution_id=? AND tool_call_id=? ORDER BY created_at DESC", (execution_id, tool_call_id)).fetchall()
        match = [r for r in rows if r["tool_name"] == tool_name and r["args_digest"] == d]
        if n == 1:
            r = next(r for r in match if r["claimed_by"] == worker and r["status"] == "executing")
            return Claim("execute", approval_id=r["approval_id"], attempt=r["attempts"])
        if not rows:
            return Claim("blocked", "no_approval")
        if not match:
            return Claim("blocked", "args_mismatch")      # a record exists for this call but for other arguments or another tool
        r = match[0]
        if r["status"] == "consumed":
            return Claim("replay", approval_id=r["approval_id"], result=r["result"])  # already done: hand back the recorded result, do not run again
        if r["status"] == "approved":
            return Claim("blocked", "expired", r["approval_id"])
        if r["status"] == "executing":
            return Claim("blocked", "in_progress", r["approval_id"])
        return Claim("blocked", {"pending": "not_approved"}.get(r["status"], r["status"]), r["approval_id"])

    def complete(self, approval_id, worker, result) -> bool:
        """Only the worker that holds the claim can complete it; a worker whose lease was taken over gets False."""
        with self._c() as c:
            return c.execute("UPDATE approvals SET status='consumed', consumed_at=?, result=? WHERE approval_id=? AND status='executing' AND claimed_by=?",
                             (self.clock(), str(result), approval_id, worker)).rowcount == 1

    def get(self, approval_id):
        with self._c() as c:
            r = c.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        return dict(r) if r else None

    def for_call(self, execution_id, tool_call_id):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM approvals WHERE execution_id=? AND tool_call_id=? ORDER BY created_at", (execution_id, tool_call_id))]

    def count(self):
        with self._c() as c:
            return c.execute("SELECT COUNT(*) FROM approvals").fetchone()[0]


# ---------------------------------------------------------------- the business layer (local file, no external effect)
CALL_CTX: contextvars.ContextVar = contextvars.ContextVar("b8_call_ctx", default=None)  # set by the gate, read by the tool body


class Business:
    """A local ledger standing in for the system the tool changes. `idem_key` UNIQUE is the business layer's own idempotency guard."""

    def __init__(self, path):
        self.path = path
        with self._c() as c:
            c.execute("CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, order_id TEXT, amount REAL, idem_key TEXT UNIQUE, at REAL)")

    def _c(self):
        return sqlite3.connect(self.path, timeout=30, isolation_level=None)

    def post(self, kind, order_id, amount, idem_key=None):
        with self._c() as c:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute("SELECT id FROM ledger WHERE idem_key=?", (idem_key,)).fetchone() if idem_key else None
            if old:
                c.execute("COMMIT")
                return {"id": old[0], "duplicate": True}
            cur = c.execute("INSERT INTO ledger (kind, order_id, amount, idem_key, at) VALUES (?,?,?,?,?)", (kind, order_id, amount, idem_key, time.time()))
            c.execute("COMMIT")
            return {"id": cur.lastrowid, "duplicate": False}

    def rows(self):
        with self._c() as c:
            return c.execute("SELECT id, kind, order_id, amount, idem_key FROM ledger ORDER BY id").fetchall()


def make_business_tools(business_path, idempotent=True, sleep=0.0):
    """Two plain functions with business side effects, identical for both frameworks. `crash_hook(name)` lets a worker die right
    after the business commit (os._exit: no flush, no atexit)."""
    biz = Business(business_path)
    hook = {"crash": lambda point: None}

    def _post(kind, order_id, amount):
        ctx = CALL_CTX.get()
        key = f"{ctx['execution_id']}:{ctx['tool_call_id']}" if (idempotent and ctx) else None
        if sleep:
            time.sleep(sleep)
        r = biz.post(kind, order_id, amount, key)
        hook["crash"]("after_effect")  # business committed; the framework has not recorded anything yet
        return f"{kind} #{r['id']} for {order_id}: {amount}" + (" (duplicate suppressed)" if r["duplicate"] else "")

    def issue_refund(order_id: str, amount: float) -> str:
        """Refund `amount` to the customer of `order_id`."""
        return _post("refund", order_id, amount)

    def issue_credit(order_id: str, amount: float) -> str:
        """Credit `amount` to the account of `order_id`."""
        return _post("credit", order_id, amount)

    return biz, [issue_refund, issue_credit], hook


SAFE_TOOLS = {"add", "multiply", "subtract", "divide"}  # allow-list of tools that need no approval; every other tool name is gated


def crash_now(code=86):
    """A hard kill: no finally blocks, no atexit, no buffer flush."""
    os._exit(code)
