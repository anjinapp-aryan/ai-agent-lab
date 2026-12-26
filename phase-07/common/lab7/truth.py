"""What the client is told about actions (Phase 11.2). Status comes from the approval record and the business ledger (`lab11_1.outcomes`), never from the model.

AG-UI has no event for "a business action succeeded": RUN_FINISHED(success) only says that the run ended without a fault. The states travel in the public
state (STATE_SNAPSHOT / STATE_DELTA, key `actions`), in the official `RunFinished.result`, and as status lines in front of any model text, so a client that
shows text only is also told the truth.
"""
from types import SimpleNamespace

from ag_ui.core import EventType, TextMessageContentEvent, TextMessageEndEvent, TextMessageStartEvent
from lab11_1.outcomes import Outcome, State, collect, final_response, refund_effect
from lab_common.dataset import ToolCallRecord

from . import events as E

# State -> the word a client sees. "processing" is the run's own status ("running"); "executing" is derived below.
NAMES = {State.PROPOSED: "proposed", State.AWAITING_APPROVAL: "approval_required", State.SUBMITTED: "approved", State.REJECTED: "rejected",
         State.FAILED: "failed", State.COMPLETED: "completed", State.UNKNOWN: "unknown"}
LABEL = "Message from the assistant (not a confirmation of any action):\n> "      # the wording of outcomes.final_response
# Everything else a runtime may produce is dropped: reasoning is unlabelled model text, and a tool's return metadata can carry ready-made events
# (Pydantic AI forwards them), which would let a tool write the client's state.
FORWARD = {EventType.TEXT_MESSAGE_START, EventType.TEXT_MESSAGE_CONTENT, EventType.TEXT_MESSAGE_END, EventType.TOOL_CALL_START, EventType.TOOL_CALL_ARGS,
           EventType.TOOL_CALL_END, EventType.TOOL_CALL_RESULT}


class NoLedger:
    """No business system configured: nothing can be verified, so a finished action is `unknown`, never `completed`."""

    def rows(self):
        return []


def outcomes(th, biz, effect=refund_effect) -> list[Outcome]:
    """Every action of the thread, oldest first. `th.asked` holds the calls sent for approval with the arguments the tool would receive, `th.seen` the names of
    calls the model proposed."""
    if th.gate is None:
        return []
    asked = [ToolCallRecord(n, a, call_id=c) for (c, n), a in th.asked.items()]
    asked += [ToolCallRecord(n, {}, call_id=c) for c, n in th.seen if (c, n) not in th.asked]
    bad = [c for c in getattr(th.result, "invalid_tool_calls", None) or [] if c.get("name") not in th.gate.identity.reads]
    out = []
    for o in collect(th.gate, biz, SimpleNamespace(tool_calls=asked, invalid_tool_calls=bad), effect):
        other = getattr(biz, "elsewhere", None)
        found = other and other(effect(o.tool, o.args), f"{th.execution_id}:{o.call_id}")
        if found and o.state in (State.UNKNOWN, State.FAILED):       # one effect per operation, and another call has it: this one has none
            # Said only after an approved attempt, and without the other entry's id or amount: a proposal must not reveal what happened to somebody else's order.
            o = Outcome(o.tool, o.args, o.call_id, State.REJECTED, "already done by another request; nothing was done again")
        out.append(o)
    return out


def actions(th, biz, running) -> list[dict]:
    """The client's view, read now. Claims are read BEFORE the outcomes: the tool commits first and the record is completed a moment later, and in the other
    order a client could see `unknown` flash by between `executing` and `completed`."""
    live = set()
    if running and th.gate:
        now = th.gate.store.clock()
        live = {c for c, _ in th.seen if c not in th.gate.raised and any(
            r["status"] == "executing" and r["claim_expires_at"] > now for r in th.gate.store.for_call(th.execution_id, c))}
    return describe(outcomes(th, biz), live)


def describe(outs, live=()) -> list[dict]:
    res = []
    for o in outs:
        name = "executing" if o.state is State.UNKNOWN and o.call_id in live else NAMES[o.state]
        res.append({"toolCallId": o.call_id, "toolName": o.tool[:60].encode("unicode_escape").decode(), "state": name, "reason": "" if name == "executing" else o.reason})
    return res


def status_text(outs, content, error=False) -> str:
    shown = outs if content == "full" else [Outcome(o.tool, {}, o.call_id, o.state, o.reason) for o in outs]
    text = final_response("", shown, error or None)["text"]
    return E.clean_text(text, 100_000) if content == "full" else text


def quote(delta: str) -> str:
    return "".join("\n> " if c == "\n" else c for c in delta if c.isprintable() or c in "\n\t\u200c\u200d")


class TextFilter:
    """In front of the first character of model text goes the status as the records state it at that moment; if an action of this turn is anything but
    completed, the status replaces the text.

    For an agent without actions the text streams as it arrives. For an agent with actions (`hold`) it waits for the end of the run: a model can write "I have
    refunded it" and propose the refund only afterwards, in the same message or after another tool call. Everything else (tool calls, results, states) is
    still sent at once."""

    def __init__(self, th, biz, content, hold):
        self.th, self.biz, self.content, self.hold = th, biz, content, hold
        self.held = []
        self.open = None            # message id of the text message that has not ended
        self.mode = None            # None: no content yet | "live" | "withheld"
        self.shown = None           # the last status text the client got

    def _now(self, error=False):
        outs = outcomes(self.th, self.biz)
        ok = all(o.state is State.COMPLETED for o in outs if o.call_id in self.th.turn)
        return outs, ok, status_text(outs, self.content, error)

    def __call__(self, ev) -> list:
        """-> the events to send now."""
        if ev.type not in FORWARD:
            return []
        if self.hold:
            if ev.type in (EventType.TEXT_MESSAGE_START, EventType.TEXT_MESSAGE_CONTENT, EventType.TEXT_MESSAGE_END):
                self.held.append(ev)
                return []
            if ev.type == EventType.TOOL_CALL_START:
                ev.parent_message_id = None         # that message has not been sent yet
        return self._one(ev)

    def _release(self):
        evs, self.held = self.held, []
        if not evs or not self._now()[1]:
            return []               # withheld as a whole: `closing` states the status once
        said = {ev.message_id for ev in evs if ev.type == EventType.TEXT_MESSAGE_CONTENT}
        return [x for ev in evs if ev.message_id in said for x in self._one(ev)]

    def _one(self, ev):
        out = self._check(ev)
        return [] if out is None else [out]

    def _check(self, ev):
        if ev.type == EventType.TEXT_MESSAGE_START:
            self.open, self.mode = ev.message_id, None
        elif ev.type == EventType.TEXT_MESSAGE_END:
            self.open = None
        elif ev.type == EventType.TEXT_MESSAGE_CONTENT:
            if self.mode == "withheld":
                return None
            text = quote(E.apply_privacy(ev, self.content).delta)
            if self.mode is None:
                _, ok, self.shown = self._now()
                self.mode = "live" if ok else "withheld"
                text = f"{self.shown}\n{LABEL}{text}" if ok else self.shown
            if not text:
                return None
            ev.delta = text
            return ev
        elif ev.type == EventType.TOOL_CALL_START and ev.tool_call_name not in self.th.gate.identity.reads:
            self.th.seen[(ev.tool_call_id, ev.tool_call_name)] = True
            self.th.turn.add(ev.tool_call_id)
        elif ev.type == EventType.TOOL_CALL_RESULT:
            mine = [o for o in outcomes(self.th, self.biz) if o.call_id == ev.tool_call_id]
            if any(o.state is not State.COMPLETED for o in mine):         # the tool's own words are not evidence either
                ev.content = status_text(mine, self.content)
                return ev
        return E.apply_privacy(ev, self.content)

    def closing(self, error=False):
        """The events that end the text of a run: close an open message, and state the final status unless the client already has exactly that."""
        if error:
            self.held = []          # the rule of outcomes.final_response: no model text after a run that failed or was cancelled
        out = self._release()
        out += [TextMessageEndEvent(message_id=self.open)] if self.open else []
        self.open = None
        outs, _, text = self._now(error)
        if outs and text != self.shown:
            self.shown, mid = text, E.new_id()
            out += [TextMessageStartEvent(message_id=mid, role="assistant"), TextMessageContentEvent(message_id=mid, delta=text), TextMessageEndEvent(message_id=mid)]
        return out, {"status": text, "actions": describe(outs)}
