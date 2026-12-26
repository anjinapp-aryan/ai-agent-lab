"""Official AG-UI event construction and the content-privacy filter. Nothing here invents an event type or payload schema."""
import time
import uuid
from datetime import datetime, timezone

from ag_ui.core import (Interrupt, RunErrorEvent, RunFinishedCancelledOutcome, RunFinishedEvent, RunFinishedInterruptOutcome,
                        RunFinishedSuccessOutcome, RunStartedEvent, StateDeltaEvent, StateSnapshotEvent, TextMessageContentEvent,
                        ToolCallArgsEvent, ToolCallResultEvent)
from ag_ui.core.version import PROTOCOL_VERSION
from lab_common.redact import clean_text

REDACTED_TEXT = "[redacted]"
REDACTED_ARGS = '{"redacted":true}'
# What a client may send to resolve an approval interrupt. NO editedArgs: execution arguments are never client-supplied.
RESPONSE_SCHEMA = {"type": "object", "properties": {"approved": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 200}},
                   "required": ["approved"], "additionalProperties": False}


def new_id() -> str:
    return uuid.uuid4().hex


def run_started(thread_id, run_id, parent_run_id=None):
    return RunStartedEvent(thread_id=thread_id, run_id=run_id, parent_run_id=parent_run_id, protocol_version=PROTOCOL_VERSION)


def run_finished_success(thread_id, run_id, result=None):
    """success: the run ended without a fault. It says nothing about any action: see `result` (lab7.truth)."""
    return RunFinishedEvent(thread_id=thread_id, run_id=run_id, result=result, outcome=RunFinishedSuccessOutcome(type="success"))


def run_finished_cancelled(thread_id, run_id, result=None):
    return RunFinishedEvent(thread_id=thread_id, run_id=run_id, result=result, outcome=RunFinishedCancelledOutcome(type="cancelled"))


def run_finished_interrupt(thread_id, run_id, interrupts):
    return RunFinishedEvent(thread_id=thread_id, run_id=run_id, outcome=RunFinishedInterruptOutcome(type="interrupt", interrupts=list(interrupts)))


def run_error(message, code):
    return RunErrorEvent(message=message, code=code)


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def approval_interrupt(rec: dict, content: str) -> Interrupt:
    """From a SERVER-HELD approval record. `id` is the approval reference; nothing secret is in it."""
    shown = f"Approve {rec['tool_name']}({rec['canonical_args']})?" if content == "full" else \
        f"Approve {rec['tool_name']}? (arguments withheld by content policy; digest {rec['args_digest'][:12]})"
    return Interrupt(id=rec["approval_id"], reason="tool_call", message=shown, tool_call_id=rec["tool_call_id"],
                     response_schema=RESPONSE_SCHEMA, expires_at=iso(rec["expires_at"]),
                     metadata={"toolName": rec["tool_name"], "argsDigest": rec["args_digest"]})


def patch(old: dict, new: dict) -> list[dict]:
    """RFC 6902 operations turning `old` into `new` (flat top-level keys: the public state is deliberately small)."""
    ops = [{"op": "remove", "path": f"/{k}"} for k in old if k not in new]
    ops += [{"op": "add" if k not in old else "replace", "path": f"/{k}", "value": v} for k, v in new.items() if old.get(k, object()) != v]
    return ops


def state_snapshot(state: dict):
    return StateSnapshotEvent(snapshot=state)


def state_delta(ops: list[dict]):
    return StateDeltaEvent(delta=ops)


def apply_privacy(ev, content: str):
    """The content policy at the wire. 'full': secrets scrubbed (lab_common.redact); 'redacted': no model or tool content leaves."""
    if isinstance(ev, TextMessageContentEvent):
        ev.delta = REDACTED_TEXT if content != "full" else clean_text(ev.delta, 100_000)
    elif isinstance(ev, ToolCallArgsEvent):
        ev.delta = REDACTED_ARGS if content != "full" else clean_text(ev.delta, 100_000)
    elif isinstance(ev, ToolCallResultEvent):
        ev.content = REDACTED_TEXT if content != "full" else clean_text(str(ev.content), 100_000)
    return ev


def stamp(ev, seq: int, framework: str):
    ev.timestamp = int(time.time() * 1000)
    ev.metadata = {**(ev.metadata or {}), "lab": {"seq": seq, "framework": framework}}
    return ev
