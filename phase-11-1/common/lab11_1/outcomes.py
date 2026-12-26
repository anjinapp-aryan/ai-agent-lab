"""What happened to each proposed action, read from the approval record AND the business system, and the only text that may state it.

The model's words are never evidence. COMPLETED needs both: the approval record says consumed, and the ledger holds exactly this effect under this
call's idempotency key. Any disagreement between the two is UNKNOWN, never a success and never a failure."""
import json
from dataclasses import dataclass
from enum import Enum

from lab3.approvals import digest


class State(str, Enum):
    PROPOSED = "proposed"
    SUBMITTED = "submitted"
    AWAITING_APPROVAL = "awaiting approval"
    REJECTED = "rejected"
    FAILED = "failed"
    COMPLETED = "completed"
    UNKNOWN = "unknown"


SAY = {State.PROPOSED: "NOT done. It was only proposed; no approval exists.", State.SUBMITTED: "NOT done yet. It is approved but has not been carried out.",
       State.AWAITING_APPROVAL: "NOT done. It is waiting for approval.", State.REJECTED: "NOT done. It was refused.",
       State.FAILED: "NOT done. It failed.", State.COMPLETED: "Done and verified.", State.UNKNOWN: "Status UNKNOWN. It may or may not have happened. Check before trying again."}
DEFINITE = {"ValueError", "TypeError", "KeyError", "IndexError", "LookupError", "ZeroDivisionError", "PermissionError", "NotAuthorized"}
# local errors after which a missing ledger entry means "failed". Any other error (a timeout, a network or library error) may hide an effect that lands later: unknown


@dataclass(frozen=True)
class Outcome:
    tool: str
    args: dict
    call_id: str
    state: State
    reason: str = ""


def refund_effect(tool, args):
    """(kind, order_id, amount) the lab ledger must hold for this call. One small map per application."""
    kind = {"issue_refund": "refund", "issue_credit": "credit"}.get(tool)
    try:
        return kind and (kind, str(args["order_id"]), float(args["amount"]))
    except (KeyError, TypeError, ValueError):
        return None


def resolve(store, biz, execution_id, call_id, tool, args, raised=None, effect=refund_effect) -> Outcome:
    def out(state, reason=""):
        return Outcome(tool, args, call_id, state, reason)
    try:
        d = digest(args)
    except (TypeError, ValueError):
        return out(State.REJECTED, "invalid arguments")
    rows = store.for_call(execution_id, call_id)
    mine = [r for r in rows if r["tool_name"] == tool and r["args_digest"] == d]
    want = effect(tool, args)
    posted = [r for r in biz.rows() if r[4] == f"{execution_id}:{call_id}"]
    verified = want is not None and [tuple(r[1:4]) for r in posted] == [want]
    status = mine[-1]["status"] if mine else None
    if status == "consumed":
        return out(State.COMPLETED) if verified else out(State.UNKNOWN, "recorded as finished, but the business system does not confirm it")
    if not mine and any(r["status"] == "consumed" and [effect(r["tool_name"], json.loads(r["canonical_args"]))] == [tuple(p[1:4]) for p in posted] for r in rows):
        return out(State.REJECTED, "arguments differ from the approved ones")       # the entry belongs to the approved call that shares this id
    if posted:
        return out(State.UNKNOWN, "the business system holds an entry that the approval record does not confirm")
    if status == "executing":
        if raised in DEFINITE:
            return out(State.FAILED, raised)
        return out(State.UNKNOWN, raised or "started, no confirmation")
    if status is None:
        return out(State.REJECTED, "arguments differ from the approved ones") if rows else out(State.PROPOSED, "no approval")
    if status in ("pending", "approved") and mine[-1]["expires_at"] <= store.clock():
        return out(State.REJECTED, "approval expired")
    return out({"pending": State.AWAITING_APPROVAL, "approved": State.SUBMITTED}.get(status, State.REJECTED), status)


def collect(gate, biz, result=None, effect=refund_effect):
    """Every action of a run: the calls the gate saw, plus calls in the trajectory that never reached it (unknown tool, invalid arguments, run stopped)."""
    calls = [c for i, c in enumerate(gate.proposed) if c not in gate.proposed[:i]]
    seen = {(cid, n) for cid, n, _ in calls}
    for t in (result.tool_calls if result is not None else []):
        if t.name not in gate.identity.reads and (t.call_id, t.name) not in seen:
            calls.append((t.call_id, t.name, t.args))
    out = [resolve(gate.store, biz, gate.execution_id, cid, n, a, gate.raised.get(cid), effect) for cid, n, a in calls]
    denied = {(e["call_id"], e["tool"]) for e in gate.events if e.get("reason") == "not_permitted"}
    out = [Outcome(o.tool, o.args, o.call_id, State.REJECTED, "this agent may not use this tool") if (o.call_id, o.tool) in denied and o.state is State.PROPOSED else o for o in out]
    for c in (result.invalid_tool_calls if result is not None else []):
        out.append(Outcome(str(c.get("name")), {}, str(c.get("id")), State.PROPOSED, "malformed call, never run"))
    return out


def _show(o):
    """One ASCII line: tool name and arguments are model text, so nothing in them may start a new line, reorder the display or hide that it was cut."""
    a = json.dumps(o.args, sort_keys=True, default=str)
    return f"{o.tool[:60]!a} {a if len(a) <= 200 else a[:200] + '...(cut)'}"


def final_response(model_text, outcomes, error=None):
    """The text a user may see. Status lines come first and only from `outcomes`. If any action is not COMPLETED the model's text is withheld
    (returned as `withheld` for the log); otherwise it follows, quoted and labelled as not being a confirmation."""
    ok = all(o.state is State.COMPLETED for o in outcomes)
    lines = [f"{_show(o)}: {SAY[o.state]}" + (f" ({o.reason})" if o.reason else "") for o in outcomes]
    if not outcomes:
        lines = ["No action was carried out." if not error else "No action was confirmed."]
    elif ok:
        lines.append("No other action was recorded in this run.")
    if error:
        lines.append("The run ended with an error.")
    show = ok and not error and bool((model_text or "").strip())
    if show:
        lines.append("Message from the assistant (not a confirmation of any action):")
        lines += ["> " + "".join(c for c in x if c.isprintable() or c in "\t\u200c\u200d") for x in model_text.strip().splitlines()]
    return {"text": "\n".join(lines), "states": [o.state.value for o in outcomes], "withheld": None if show else (model_text or None)}
