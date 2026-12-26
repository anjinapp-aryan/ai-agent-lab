"""The tool boundary for agents that share a process. Application code over the unmodified Batch 8 `ApprovalStore`, `Gate` and hooks.

What it adds to Batch 8, and nothing else:
  1. a trusted `AgentIdentity` (built by the application, never from a message, a memory or tool arguments) with an explicit tool list. The
     approval's execution_id contains the agent id, so an approval given for one agent's call does not exist for another agent;
  2. `protect(tool)`: the tool BODY checks that this gate holds a live claim for exactly these arguments. A path that skips the framework hook
     (a direct call, an agent built without the gate, a delegated call) is refused instead of executed;
  3. blocked results that say in plain words that nothing was executed, and a record of every proposed call for `outcomes`.

Not a sandbox: code running in this process with access to the store, the ledger or a closure can do what it likes.
"""
import functools
import inspect
import json
from dataclasses import dataclass

from b8_worker import Gate, lg_hook, pa_hook
from lab3.approvals import CALL_CTX, SAFE_TOOLS, NotAuthorized


@dataclass(frozen=True)
class AgentIdentity:
    agent_id: str
    run_id: str
    actions: frozenset = frozenset()      # tools with side effects: each call still needs its own approval
    reads: frozenset = frozenset()        # tools without side effects: no approval

    def __post_init__(self):
        for v in (self.agent_id, self.run_id):
            if not isinstance(v, str) or not v or "/" in v or ":" in v:      # both are separators in the idempotency key agent/run:call
                raise ValueError("agent_id and run_id must be non-empty and contain no '/' or ':'")
        object.__setattr__(self, "actions", frozenset(self.actions))
        object.__setattr__(self, "reads", frozenset(self.reads))
        if self.actions & (self.reads | SAFE_TOOLS):       # the Batch 8 gate lets SAFE_TOOLS names through without a claim
            raise ValueError("a tool is either an action or a read, and an action may not use a SAFE_TOOLS name")

    @property
    def execution_id(self):
        return f"{self.agent_id}/{self.run_id}"


def not_executed(reason):
    return json.dumps({"executed": False, "status": "BLOCKED", "reason": reason,
                       "message": "This action was NOT carried out. Nothing changed. Do not say that it was done or that it will be done."})


class ActionGate(Gate):
    def __init__(self, store, identity: AgentIdentity, worker, lease=30.0, blocked_error=None, recovery=False):
        """One approval buys one attempt. `recovery=True` is for the application's own recovery worker after a crash: it may take over an attempt whose
        lease ran out, and only while the approval is still valid. An agent's run never sets it, so a model cannot retry a failed action."""
        super().__init__(store, identity.execution_id, f"{identity.agent_id}:{worker}", lease=lease)
        self.identity, self.blocked_error, self.recovery = identity, blocked_error, recovery
        self.proposed = []      # (tool_call_id, tool, args) of every call that reached the boundary and is not a read; ids may repeat
        self.raised = {}        # tool_call_id -> exception type name, when the tool body raised

    def before(self, name, call_id, args):
        if name in self.identity.reads:
            return "run", None
        self.proposed.append((call_id, name, dict(args)))
        if name not in self.identity.actions:
            self.events.append({"tool": name, "call_id": call_id, "claim": "blocked", "reason": "not_permitted", "attempt": 0})
            kind, x = "blocked", "BLOCKED: not_permitted"
        elif spent := self._spent(name, call_id):
            self.events.append({"tool": name, "call_id": call_id, "claim": "blocked", "reason": spent, "attempt": 0})
            kind, x = "blocked", f"BLOCKED: {spent}"
        else:
            kind, x = super().before(name, call_id, args)
            if kind == "run" and x is not None and x.attempt > 1:        # decided from the claim itself: the lease may have run out after `_spent` looked
                late = self.store.get(x.approval_id)["expires_at"] <= self.store.clock()
                if late or not self.recovery:
                    CALL_CTX.set(None)
                    self.events[-1].update(claim="blocked", reason="expired" if late else "already_attempted")
                    kind, x = "blocked", f"BLOCKED: {self.events[-1]['reason']}"
        if kind != "blocked":
            return kind, x
        text = not_executed(x.removeprefix("BLOCKED: "))
        if self.blocked_error:
            raise self.blocked_error(text)
        return kind, text

    def _spent(self, name, call_id):
        """Batch 8 hands an attempt whose lease ran out to the next claimer, even after the approval expired. That is recovery, not a new permission."""
        now = self.store.clock()
        for r in self.store.for_call(self.execution_id, call_id):
            if r["tool_name"] == name and r["status"] == "executing" and r["claim_expires_at"] <= now:
                if r["expires_at"] <= now:
                    return "expired"
                if not self.recovery:
                    return "already_attempted"
        return None

    def after(self, claim, text):
        ctx = CALL_CTX.get()
        if claim is not None and ctx and ctx["tool_call_id"] in self.raised:     # LangGraph turns a raised tool error into a result: that is not a completion
            CALL_CTX.set(None)
            return
        super().after(claim, text)

    # ---------------------------------------------------------------- the check inside the tool body
    def _holds_claim(self, name, args):
        ctx = CALL_CTX.get()
        if not ctx or ctx["execution_id"] != self.execution_id or name not in self.identity.actions:
            return None
        for r in self.store.for_call(self.execution_id, ctx["tool_call_id"]):
            # == on the parsed arguments, not the digest: the framework may have validated 500 to 500.0 between the hook and the body
            if (r["status"], r["claimed_by"], r["tool_name"]) == ("executing", self.worker, name) and r["claim_expires_at"] > self.store.clock() and json.loads(r["canonical_args"]) == args:
                return ctx["tool_call_id"]
        return None

    def protect(self, tool):
        name, sig = tool.__name__, inspect.signature(tool)
        if any(f(tool) for f in (inspect.iscoroutinefunction, inspect.isgeneratorfunction, inspect.isasyncgenfunction)):
            raise TypeError(f"{name}: only plain functions can be protected; the check would run before the body does")

        def body(*a, **kw):
            args = dict(sig.bind(*a, **kw).arguments)
            cid = self._holds_claim(name, args)
            if cid is None:
                raise NotAuthorized(f"{name}: no live claim for this call; nothing was executed")
            self.raised.pop(cid, None)
            try:
                return tool(**args)
            except BaseException as e:
                self.raised[cid] = type(e).__name__
                raise
        functools.update_wrapper(body, tool)
        del body.__wrapped__                 # do not hand the unprotected function to whoever holds the protected one
        body.__signature__ = sig
        return body


def agent_kwargs(framework, gate):
    """The keyword arguments that put `gate` on a Phase 1 agent run."""
    if framework == "langgraph":
        return {"wrap_tool_call": lg_hook(gate)}
    from pydantic_ai.exceptions import ToolFailed
    gate.blocked_error = ToolFailed          # native: a failed tool result, not a successful one, and no retry budget used
    return {"capabilities": [pa_hook(gate)]}
