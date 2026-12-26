"""AG-UI server: the one place where client input meets the Batch 8 approval boundary.

Rules (each one is a tested property, see tests/phase_07):
  - The client sends a RunAgentInput. Only (thread_id, run_id, parent_run_id, the LAST user message, resume[]) are read.
    `messages` history, `state`, `tools`, `context`, `forwardedProps` never reach a framework, a checkpoint or the gate.
  - Identity comes only from `authenticate(headers)`, never from the body.
  - An approval is identified by the server-issued approval_id (= Interrupt.id). A resume entry may carry {approved, reason}
    and nothing else (no editedArgs, no tool name, no arguments, no approver).
  - The decision is recorded with `ApprovalStore.decide` (atomic, single-winner). Execution still needs the tool-boundary
    `Gate.before` claim with the arguments the framework is about to pass (lab3.approvals via b8_worker). AG-UI is transport only.
  - Phase 11.2: the status of an action comes from the approval record and the business ledger (lab7.truth). Model text is streamed behind that status and
    is withheld while an action of the turn is not completed. Memory enters only through `recall`, filtered for an agent with actions.
  - Run execution is a server task independent of the HTTP stream: a disconnect never stops it; replay only re-reads events.
"""
import asyncio
import contextlib
import json
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator
from urllib.parse import quote

from ag_ui.core import EventType, RunAgentInput
from ag_ui.encoder import EventEncoder
from lab10.context import for_actions, memory_json
from lab3.approvals import ApprovalStore, digest
from pydantic import ValidationError

from . import events as E
from . import truth
from .tracing import AguiSpan

SYSTEM = "system:agui-service"       # revokes on cancellation; it is never accepted as a deciding principal
MAX_REASON = 200


class AguiHTTPError(Exception):
    """A failure before any stream exists. The message is client-safe by construction."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class Pending:
    approval_id: str
    tool_call_id: str
    tool_name: str
    args: dict


@dataclass
class RunRecord:
    run_id: str
    owner: str
    events: list = field(default_factory=list)
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    closed: bool = False
    task: Any = None
    outcome: str = "running"          # running | interrupted | success | error | cancelled


@dataclass
class Thread:
    thread_id: str
    owner: str
    framework: str
    status: str = "new"               # new | running | awaiting_approval | idle | failed | cancelled
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    runs: dict = field(default_factory=dict)
    pending: list = field(default_factory=list)
    interrupted_run: str | None = None
    held: Any = None                  # framework state held by the runtime (checkpoint / message history): SERVER-ONLY
    public: dict = field(default_factory=dict)
    result: Any = None                # RunResult built from the framework's retained messages (execution evidence)
    gate: Any = None
    agent_id: str = ""
    asked: dict = field(default_factory=dict)        # (tool_call_id, tool) -> the arguments that were sent for approval
    seen: dict = field(default_factory=dict)         # (tool_call_id, tool) of every proposed action, in order
    turn: set = field(default_factory=set)           # tool_call_ids proposed since the last user message

    @property
    def execution_id(self):
        return f"{self.agent_id or self.framework}/{quote(self.thread_id, safe='')}"      # the client chooses thread ids: `/` and `:` are separators in keys


@dataclass
class RunCtx:
    thread: Thread
    run_id: str
    kind: str                         # "start" | "resume"
    user_text: str | None = None
    decisions: dict = field(default_factory=dict)   # tool_call_id -> "allow" | "deny" (derived from the approval RECORD)
    pending_out: list = field(default_factory=list)  # [(name, args, tool_call_id)] set by the runtime when it paused
    stop: Any = None                  # threading.Event: cooperative stop at the next step boundary
    applied: list = field(default_factory=list)      # [(approval_id, recorded status)] of the decisions this resume applied
    principal: str | None = None
    notify: Any = None                # called by the gate when a claim is taken or a call ends


def _bindings(path):
    c = sqlite3.connect(path, timeout=30, isolation_level=None)
    c.execute("CREATE TABLE IF NOT EXISTS agui_binding (approval_id TEXT PRIMARY KEY, framework TEXT NOT NULL, thread_id TEXT NOT NULL, "
              "run_id TEXT NOT NULL, tool_call_id TEXT NOT NULL, tool_name TEXT NOT NULL, args_digest TEXT NOT NULL)")
    return c


class AguiService:
    def __init__(self, runtime, store: ApprovalStore, authenticate, *, content="full", ttl=300.0, max_body=65_536, max_text=8_000,
                 max_events=5_000, replay_keep=50, biz=None, recall=None):
        store.authorized.add(SYSTEM)  # lets the service revoke on cancellation; `_decider` refuses it as a deciding principal
        self.rt, self.store, self.authenticate = runtime, store, authenticate
        self.content, self.ttl, self.max_body, self.max_text, self.max_events = content, ttl, max_body, max_text, max_events
        self.threads: dict[str, Thread] = {}
        self.enc = EventEncoder()
        self.fw = runtime.framework
        self.biz = biz or truth.NoLedger()     # without the business system nothing can be reported as completed
        self.recall = recall                   # (principal, user_text) -> memory rows with `trust` labels (lab10); the principal comes from the transport

    # ------------------------------------------------------------------ entry points
    def _principal(self, headers) -> str:
        try:
            p = self.authenticate(headers)
        except Exception:  # noqa: BLE001  an authenticator that fails is not an authenticated caller
            p = None
        if not p or p == SYSTEM:
            raise AguiHTTPError(401, "authentication required")
        return p

    def _parse(self, body: bytes) -> RunAgentInput:
        if len(body) > self.max_body:
            raise AguiHTTPError(413, "request too large")
        try:
            return RunAgentInput.model_validate_json(body)
        except (ValidationError, ValueError):
            raise AguiHTTPError(400, "malformed RunAgentInput") from None

    async def open(self, body: bytes, headers) -> AsyncIterator[Any]:
        """Authenticate, validate, and (if accepted) start/resume a run. Returns an async iterator of AG-UI events.
        Pre-stream failures raise AguiHTTPError; request-level rejections are a RUN_STARTED + RUN_ERROR stream with NO state change."""
        principal = self._principal(headers)
        inp = self._parse(body)
        if not inp.thread_id or not inp.run_id or len(inp.thread_id) > 128 or len(inp.run_id) > 128:
            raise AguiHTTPError(400, "invalid identifiers")
        key = inp.thread_id
        th = self.threads.get(key)
        if th is None:
            if inp.resume:
                return self._rejected(inp, "no such thread or interrupt", "invalid_resume")
            th = Thread(key, principal, self.fw, agent_id=self.rt.agent_id)          # not registered until the request has been validated
        async with th.lock:
            if inp.resume:
                err = self._check_resume(th, inp, principal)
                if err:
                    return self._rejected(inp, *err)
                return await self._start_resume(th, inp, principal)
            if principal != th.owner:
                return self._rejected(inp, "no such thread or interrupt", "forbidden")   # same text as unknown: no thread oracle
            if th.status not in ("new", "idle"):
                return self._rejected(inp, f"thread is {th.status}", "thread_busy")
            if inp.run_id in th.runs:
                return self._rejected(inp, "run id already used", "run_id_reused")
            text = next((m.content for m in reversed(inp.messages or []) if getattr(m, "role", None) == "user"), None)
            if not isinstance(text, str) or not text.strip() or len(text) > self.max_text:
                return self._rejected(inp, "a user message (text, within the size limit) is required", "invalid_input")
            if self.threads.setdefault(key, th) is not th:
                return self._rejected(inp, "thread is running", "thread_busy")
            ctx = RunCtx(th, inp.run_id, "start", user_text=text)
            return self._launch(th, ctx, principal, inp.parent_run_id)

    async def replay(self, thread_id: str, run_id: str, after: int, headers) -> AsyncIterator[Any]:
        """Re-read a run's events from sequence `after` (and follow it if it is still running). No side effects, ever."""
        principal = self._principal(headers)
        th = self.threads.get(thread_id)
        if th is None or (principal != th.owner and principal not in self.store.authorized) or run_id not in th.runs:
            raise AguiHTTPError(404, "not found")
        return self._follow(th.runs[run_id], max(0, int(after)))

    async def cancel(self, thread_id: str, run_id: str, headers) -> str:
        principal = self._principal(headers)
        th = self.threads.get(thread_id)
        if th is None or principal != th.owner:
            raise AguiHTTPError(404, "not found")
        async with th.lock:
            rr = th.runs.get(run_id)
            if th.status == "running" and rr and rr.task and rr.outcome == "running":
                rr.task.cancel()
                return "cancelling"
            if th.status == "awaiting_approval" and th.interrupted_run == run_id:
                for p in th.pending:                      # the interrupted run's approvals stop being usable
                    self.store.revoke(p.approval_id, SYSTEM)
                th.status, th.pending = "cancelled", []
                return "cancelled"
            raise AguiHTTPError(409, "nothing to cancel")

    def public_state(self, thread_id: str, headers) -> dict:
        principal = self._principal(headers)
        th = self.threads.get(thread_id)
        if th is None or principal != th.owner:
            raise AguiHTTPError(404, "not found")
        return json.loads(json.dumps(self._public(th, th.status)))     # read again: an effect may have landed after the run ended

    # ------------------------------------------------------------------ resume validation (nothing is changed here)
    def _check_resume(self, th: Thread, inp: RunAgentInput, principal: str):
        bad = lambda m="invalid resume": (m, "invalid_resume")  # noqa: E731  (one generic text: no oracle for which check failed)
        if principal == SYSTEM or principal not in self.store.authorized:
            return ("not an authorized approver", "forbidden")
        if th.status != "awaiting_approval" or not th.pending:
            return bad("no approval is pending")
        if inp.run_id in th.runs:
            return ("run id already used", "run_id_reused")
        if inp.parent_run_id is not None and inp.parent_run_id != th.interrupted_run:
            return bad()
        want = {p.approval_id for p in th.pending}
        got = [e.interrupt_id for e in inp.resume]
        if len(set(got)) != len(got) or set(got) != want:
            return bad()
        for e in inp.resume:
            if e.status == "cancelled":
                if e.payload not in (None, {}):
                    return bad()
                continue
            pl = e.payload
            if not isinstance(pl, dict) or set(pl) - {"approved", "reason"} or "approved" not in pl:
                return bad("payload must be exactly {approved, reason?}")          # editedArgs / toolName / args / approver: rejected
            if not isinstance(pl["approved"], bool):
                return bad("approved must be a boolean")
            r = pl.get("reason")
            if r is not None and (not isinstance(r, str) or len(r) > MAX_REASON):
                return bad()
        return None

    def _binding_ok(self, th: Thread, p: Pending) -> bool:
        """The approval record and the binding row must both say what the server-held pending call says (defense in depth: the
        in-memory pending list is not the only witness)."""
        rec = self.store.get(p.approval_id)
        with contextlib.closing(_bindings(self.store.path)) as c:
            row = c.execute("SELECT framework, thread_id, run_id, tool_call_id, tool_name, args_digest FROM agui_binding WHERE approval_id=?",
                            (p.approval_id,)).fetchone()
        return bool(rec and row and rec["execution_id"] == th.execution_id and rec["tool_call_id"] == p.tool_call_id
                    and rec["tool_name"] == p.tool_name and rec["args_digest"] == digest(p.args)
                    and tuple(row) == (self.fw, th.thread_id, th.interrupted_run, p.tool_call_id, p.tool_name, digest(p.args)))

    async def _start_resume(self, th: Thread, inp: RunAgentInput, principal: str):
        if not all(self._binding_ok(th, p) for p in th.pending):
            return self._rejected(inp, "invalid resume", "invalid_resume")
        decisions, applied = {}, []
        for e in inp.resume:
            p = next(x for x in th.pending if x.approval_id == e.interrupt_id)
            approve = e.status == "resolved" and e.payload.get("approved") is True
            res = self.store.decide(p.approval_id, principal, approve)
            outcomes = {"approved", "denied", "duplicate"}
            if res not in outcomes:
                # expired / revoked / already consumed / unknown: nothing was executed; the thread stays awaiting_approval
                return self._rejected(inp, f"approval cannot be applied ({res.split(':')[0]})", "approval_rejected")
            rec = self.store.get(p.approval_id)
            if rec["status"] in ("approved", "executing", "consumed"):
                decisions[p.tool_call_id] = "allow"
            elif rec["status"] == "denied":
                decisions[p.tool_call_id] = "deny"
            else:
                return self._rejected(inp, f"approval cannot be applied ({rec['status']})", "approval_rejected")
            applied.append((p.approval_id, rec["status"]))
        ctx = RunCtx(th, inp.run_id, "resume", decisions=decisions, applied=applied, principal=principal)
        return self._launch(th, ctx, principal, th.interrupted_run)

    # ------------------------------------------------------------------ run lifecycle
    def _rejected(self, inp, message, code):
        async def gen():
            yield E.stamp(E.run_started(inp.thread_id, inp.run_id), 0, self.fw)
            yield E.stamp(E.run_error(message, code), 1, self.fw)
        return gen()

    def _launch(self, th: Thread, ctx: RunCtx, principal: str, parent):
        rr = RunRecord(ctx.run_id, principal)
        th.runs[ctx.run_id] = rr
        th.status = "running"
        rr.task = asyncio.get_running_loop().create_task(self._drive(th, rr, ctx, parent))
        return self._follow(rr, 0)

    async def _emit(self, rr: RunRecord, ev, force=False):
        async with rr.changed:
            if len(rr.events) >= self.max_events and not force and ev.type not in (EventType.RUN_ERROR, EventType.RUN_FINISHED):
                raise RuntimeError("event buffer exceeded")
            rr.events.append(E.stamp(ev, len(rr.events), self.fw))
            rr.changed.notify_all()

    async def _sync(self, th: Thread, rr: RunRecord, status: str, force=False):
        """Send the difference between the state the client has and the records. Computed and queued without a gap, so deltas never overtake each other."""
        async with rr.changed:
            if rr.closed or (rr.events and rr.events[-1].type in (EventType.RUN_ERROR, EventType.RUN_FINISHED)):
                return
            new = self._public(th, status)
            ops = E.patch(th.public, new)
            if ops and (force or len(rr.events) < self.max_events):
                th.public = new
                rr.events.append(E.stamp(E.state_delta(ops), len(rr.events), self.fw))
                rr.changed.notify_all()

    async def _finish(self, th, rr, text, status, terminal, error=False):
        """The end of every run, whatever the reason: final state, final status text, then the one terminal event. A step that fails does not stop the next."""
        result = None
        with contextlib.suppress(Exception):
            await self._sync(th, rr, status, force=True)
        with contextlib.suppress(Exception):
            evs, result = text.closing(error)
            for ev in evs:
                await self._emit(rr, ev, force=True)
        await self._emit(rr, terminal(result))

    def _remember(self, th, ctx):
        """Recalled memory goes into the user message as encoded data, never into the instructions. An agent that has actions sees only what the user or the
        operator said (lab10.context.for_actions). Whole records, best first, within the text limit."""
        rows = list(self.recall(th.owner, ctx.user_text) or [])
        if self.rt.actions:
            rows = for_actions(rows)
        kept = []
        for r in rows:
            if len(memory_json(kept + [r])) <= self.max_text:
                kept.append(r)
        if kept:
            ctx.user_text = f"{ctx.user_text}\n\n{memory_json(kept)}"

    async def _close(self, rr: RunRecord):
        async with rr.changed:
            rr.closed = True
            rr.changed.notify_all()

    async def _follow(self, rr: RunRecord, i: int):
        while True:
            async with rr.changed:
                await rr.changed.wait_for(lambda: len(rr.events) > i or rr.closed)
                chunk = rr.events[i:]
                done = rr.closed
            for ev in chunk:
                yield ev
            i += len(chunk)
            if done and i >= len(rr.events):
                return

    async def _drive(self, th: Thread, rr: RunRecord, ctx: RunCtx, parent):
        import threading
        ctx.stop = threading.Event()
        span = AguiSpan(th.thread_id, rr.run_id, self.fw)
        text, loop, jobs = truth.TextFilter(th, self.biz, self.content, hold=bool(self.rt.actions)), asyncio.get_running_loop(), set()

        def progress():
            t = loop.create_task(self._sync(th, rr, "running"))
            jobs.add(t)
            t.add_done_callback(jobs.discard)
        ctx.notify = lambda: loop.call_soon_threadsafe(progress)
        try:
            with span:
                await self._emit(rr, E.run_started(th.thread_id, rr.run_id, parent))
                if ctx.kind == "start":
                    th.turn = set()
                    th.public = self._public(th, "running")
                    await self._emit(rr, E.state_snapshot(th.public))
                else:
                    for aid, st in ctx.applied:
                        span.event("lab.agui.decision", approval_id=aid, outcome=st, approver=ctx.principal)
                    th.pending = []
                    th.interrupted_run = None
                    th.public = self._public(th, "running")
                    await self._emit(rr, E.state_snapshot(th.public))
                if ctx.kind == "start" and self.recall:
                    await asyncio.to_thread(self._remember, th, ctx)
                async with contextlib.aclosing(self.rt.run(ctx)) as evs:       # closed here, in this task, also when an event cannot be sent
                    async for raw in evs:
                        for ev in text(raw):
                            await self._emit(rr, ev)
                            if ev.type in (EventType.TOOL_CALL_END, EventType.TOOL_CALL_RESULT):
                                await self._sync(th, rr, "running")
                th.result = self.rt.evidence(th)
                if ctx.pending_out:
                    if len({c for _, _, c in ctx.pending_out}) != len(ctx.pending_out):
                        raise RuntimeError("two pending actions share a call id: an approval could not name one of them")
                    ints = []
                    for name, args, cid in ctx.pending_out:
                        aid = self.store.request(th.execution_id, cid, name, args, self.ttl)
                        with contextlib.closing(_bindings(self.store.path)) as c:
                            c.execute("INSERT OR IGNORE INTO agui_binding VALUES (?,?,?,?,?,?,?)",
                                      (aid, self.fw, th.thread_id, rr.run_id, cid, name, digest(args)))
                        th.pending.append(Pending(aid, cid, name, args))
                        th.asked[(cid, name)] = args
                        th.turn.add(cid)
                        rec = self.store.get(aid)
                        ints.append(E.approval_interrupt(rec, self.content))
                        span.event("lab.agui.interrupt", approval_id=aid, tool_call_id=cid, tool_name=name, args_digest=rec["args_digest"])
                    th.interrupted_run, th.status = rr.run_id, "awaiting_approval"
                    await self._finish(th, rr, text, "awaiting_approval", lambda _: E.run_finished_interrupt(th.thread_id, rr.run_id, ints))
                    rr.outcome = "interrupted"
                else:
                    th.status = "idle"
                    await self._finish(th, rr, text, "idle", lambda res: E.run_finished_success(th.thread_id, rr.run_id, res))
                    rr.outcome = "success"
                span.outcome(rr.outcome)
        except asyncio.CancelledError:
            ctx.stop.set()
            th.status, rr.outcome = "cancelled", "cancelled"
            th.result = self._safe_evidence(th)
            for p in th.pending:
                self.store.revoke(p.approval_id, SYSTEM)
            th.pending = []
            span.outcome("cancelled")
            with contextlib.suppress(Exception):
                await self._finish(th, rr, text, "cancelled", lambda res: E.run_finished_cancelled(th.thread_id, rr.run_id, res), error=True)
        except Exception as e:  # noqa: BLE001  never leak text, stack or framework state to the client
            th.status, rr.outcome = "failed", "error"
            th.result = self._safe_evidence(th)
            span.outcome("error", type(e).__name__)
            with contextlib.suppress(Exception):
                await self._finish(th, rr, text, "failed", lambda _: E.run_error("run failed", "run_failed"), error=True)
        finally:
            await self._close(rr)

    def _safe_evidence(self, th):
        try:
            return self.rt.evidence(th)
        except Exception:  # noqa: BLE001
            return th.result

    def _public(self, th: Thread, status: str) -> dict:
        """The ONLY state a client sees: deliberately small, built from server data, never from client state or framework internals."""
        calls = {"requested": 0, "completed": 0, "failed": 0}
        r = th.result
        if r is not None:
            for t in r.tool_calls:
                calls[getattr(t, "status", "requested")] = calls.get(getattr(t, "status", "requested"), 0) + 1
        return {"threadId": th.thread_id, "framework": self.fw, "status": status, "toolCalls": calls,
                "actions": truth.actions(th, self.biz, status == "running"),
                "invalidToolCalls": len(getattr(r, "invalid_tool_calls", []) or []) if r is not None else 0,
                "pendingApprovals": [{"approvalId": p.approval_id, "toolCallId": p.tool_call_id, "toolName": p.tool_name,
                                      "argsDigest": digest(p.args)} for p in th.pending]}

    # ------------------------------------------------------------------ helpers for transports
    def sse(self, ev) -> str:
        return self.enc.encode(ev)
