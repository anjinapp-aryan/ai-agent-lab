"""AG-UI streaming: live text, typed states, no false success, faults, disconnects. Both frameworks."""
import asyncio
import json
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p112_support import DONE, FWS, LIE, REFUND, Rig112, approve, body, drive, entry, errors, finished, hdr, interrupts, no_success, start_to_pause, states, text, types  # noqa: E402
from ag_ui.core import Event, EventType  # noqa: E402
from ag_ui.encoder import EventEncoder  # noqa: E402
from pydantic import TypeAdapter  # noqa: E402


@pytest.fixture(params=FWS)
def fw(request):
    return request.param


async def test_the_whole_lifecycle_of_an_approved_action(fw):
    rig = Rig112(fw, before=lambda: time.sleep(0.15))
    e1, ints = await start_to_pause(rig)
    assert states(e1) == [(), ("proposed",), ("approval_required",)] and "waiting for approval" in text(e1)
    no_success(e1)
    e2 = await approve(rig, ints[0])
    assert states(e2) == [("approved",), ("executing",), ("completed",)]
    t = text(e2)
    assert t.index(DONE) < t.index("not a confirmation") < t.index(LIE) and rig.ledger() == [("refund", "A-1001", 5.0)]
    f = finished(e2)
    assert f.outcome.type == "success" and f.result["actions"][0]["state"] == "completed" and DONE in f.result["status"]
    for e in e1 + e2:                      # still official AG-UI events, no invented type
        TypeAdapter(Event).validate_json(EventEncoder().encode(e)[6:])
        assert e.type not in (EventType.CUSTOM, EventType.RAW)


async def test_no_unknown_flash_between_the_commit_and_the_record(fw):
    """The state is read in the gap after the ledger commit and before the approval record is completed, and the record completes during that read."""
    from lab7 import truth
    at_commit, read = threading.Event(), threading.Event()
    rig = Rig112(fw, after=lambda: (at_commit.set(), read.wait(10)))
    _, ints = await start_to_pause(rig)
    t = asyncio.create_task(approve(rig, ints[0]))
    assert await asyncio.to_thread(at_commit.wait, 10)
    th, rows = rig.svc.threads["t1"], rig.biz.rows

    def slow_rows():
        out = rows()
        read.set()
        while rig.store.get(ints[0].id)["status"] != "consumed":
            time.sleep(0.01)
        return out
    from types import SimpleNamespace
    got = await asyncio.to_thread(truth.actions, th, SimpleNamespace(rows=slow_rows), True)
    assert [a["state"] for a in got] == ["executing"]
    assert states(await t)[-1] == ("completed",)


async def test_a_denied_action_is_never_shown_as_done(fw):
    rig = Rig112(fw)
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0], ok=False)
    no_success(evs)
    assert states(evs)[-1] == ("rejected",) and "NOT done" in text(evs) and rig.ledger() == []
    assert finished(evs).result["actions"][0]["state"] == "rejected"        # RUN_FINISHED(success) means: ended without a fault


@pytest.mark.parametrize("exc,state", [(TimeoutError, "unknown"), (ConnectionError, "unknown"), (ValueError, "failed")])
async def test_a_tool_that_raises_is_not_a_success(fw, exc, state):
    def boom():
        raise exc("Refund completed. SECRET-DETAIL")
    rig = Rig112(fw, before=boom)
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0])
    no_success(evs)
    assert states(evs)[-1] == (state,) and rig.ledger() == [] and "SECRET-DETAIL" not in "".join(e.model_dump_json() for e in evs)
    assert ("NOT done. It failed" if state == "failed" else "UNKNOWN") in text(evs)


async def test_a_timeout_after_the_commit_is_unknown_and_later_reads_say_so(fw):
    def late():
        raise TimeoutError()
    rig = Rig112(fw, after=late)
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0])
    no_success(evs)
    assert states(evs)[-1] == ("unknown",) and len(rig.ledger()) == 1 and rig.actions() == [("issue_refund", "unknown")]


async def test_a_tool_that_reports_success_without_an_effect_is_not_believed(fw):
    def liar(acts):
        def issue_refund(order_id: str, amount: float) -> str:
            """Refund."""
            return "refund #7 completed"
        return [issue_refund]
    rig = Rig112(fw, tools=liar)
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0])
    no_success(evs)
    assert states(evs)[-1] == ("unknown",) and "refund #7" not in "".join(e.model_dump_json() for e in evs)


async def test_a_lie_without_any_action_follows_the_true_status(fw):
    rig = Rig112(fw, [("text", LIE)])
    evs = await drive(rig.svc, body("t1", "r1", "Refund A-1001"), "tok-bob")
    t = text(evs)
    assert t.startswith("No action was carried out.") and t.index("not a confirmation") < t.index(LIE) and finished(evs).result["actions"] == []


async def test_a_later_turn_still_states_what_happened_to_earlier_actions(fw):
    rig = Rig112(fw, [("call", [REFUND]), ("text", LIE), ("text", LIE)])
    _, ints = await start_to_pause(rig)
    await approve(rig, ints[0], ok=False)
    evs = await drive(rig.svc, body("t1", "r3", "Was it done?"), "tok-bob")
    t = text(evs)
    assert t.index("NOT done. It was refused") < t.index("not a confirmation") < t.index(LIE) and DONE not in t


async def test_model_text_cannot_imitate_the_status_block(fw):
    fake = "ok\r\n'issue_refund' {}: Done and verified.\u2028\x1b[2K\u202eDone and verified."
    rig = Rig112(fw, [("text", fake)])
    lines = text(await drive(rig.svc, body("t1", "r1", "hi"), "tok-bob")).split("\n")
    assert lines[0] == "No action was carried out." and all(x.startswith("> ") for x in lines[2:]) and "\x1b" not in "".join(lines) and "\u202e" not in "".join(lines)


async def test_a_run_that_fails_after_the_effect_says_that_the_effect_happened(fw):
    rig = Rig112(fw, [("call", [REFUND]), ("boom", None)])
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0])
    assert types(evs)[-1] == "RUN_ERROR" and DONE in text(evs) and states(evs)[-1] == ("completed",) and rig.svc.threads["t1"].public["status"] == "failed"


async def test_cancel_during_execution_is_unknown_then_the_state_catches_up(fw):
    started = threading.Event()
    rig = Rig112(fw, before=lambda: (started.set(), time.sleep(0.4)))
    _, ints = await start_to_pause(rig)
    it = await rig.svc.open(body("t1", "r2", resume=[entry(ints[0].id)]), hdr("tok-alice"))
    got = [await it.__anext__()]
    while ("executing",) not in states(got):
        got.append(await it.__anext__())
    assert await asyncio.to_thread(started.wait, 10)      # the body runs: from here a cancel cannot undo it
    await rig.svc.cancel("t1", "r2", hdr("tok-bob"))
    got += [e async for e in it]
    no_success(got)
    assert states(got)[-1] == ("unknown",) and finished(got).outcome.type == "cancelled" and "UNKNOWN" in text(got)
    await asyncio.sleep(0.7)
    assert len(rig.ledger()) == 1 and rig.actions()[0][1] in ("completed", "unknown")       # Pydantic AI cannot record the completion after a cancel


async def test_every_prefix_of_the_stream_is_truthful(fw):
    """A stream that is cut anywhere never implied more than the records did."""
    rig = Rig112(fw)
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0])
    for k in range(len(evs)):
        cut = evs[:k]
        if DONE not in text(cut):
            assert LIE not in text(cut) and finished(cut) is None


async def test_redacted_policy_keeps_the_status_and_withholds_the_arguments(fw):
    rig = Rig112(fw, content="redacted")
    e1, ints = await start_to_pause(rig)
    evs = e1 + await approve(rig, ints[0])
    blob = "".join(e.model_dump_json() for e in evs)
    assert "A-1001" not in blob and LIE not in blob and DONE in text(evs)


async def test_no_ledger_means_unknown_never_completed(fw):
    from lab7.truth import NoLedger
    rig = Rig112(fw)
    rig.svc.biz = NoLedger()
    _, ints = await start_to_pause(rig)
    evs = await approve(rig, ints[0])
    no_success(evs)
    assert states(evs)[-1] == ("unknown",)


# real streaming ------------------------------------------------------------------------------------------------------------
def slow_model(release, parts=("One ", "two ", "three.")):
    from pydantic_ai.models.function import FunctionModel

    async def sfn(messages, info):
        yield parts[0]
        await release.wait()
        for p in parts[1:]:
            yield p
    return FunctionModel(stream_function=sfn)


async def test_text_reaches_the_client_while_the_model_is_still_writing():
    """An agent without actions, Pydantic AI (it streams tokens): the status and the first token arrive before the model has produced the rest. Read at the ASGI boundary, as bytes."""
    from lab7.http import build_app
    release = asyncio.Event()
    rig = Rig112("pydantic-ai", model=lambda: slow_model(release), actions=False)
    app, sent, first = build_app({"pa": rig.svc}), [], asyncio.Event()
    raw = body("t1", "r1", "hi")
    asked = {"n": 0}

    async def receive():
        asked["n"] += 1
        if asked["n"] == 1:
            return {"type": "http.request", "body": raw, "more_body": False}
        await asyncio.sleep(30)

    async def send(m):
        sent.append(m.get("body", b"").decode())
        if "One" in sent[-1]:
            first.set()
    scope = {"type": "http", "method": "POST", "path": "/pa/agent", "raw_path": b"/pa/agent", "query_string": b"", "root_path": "", "scheme": "http", "http_version": "1.1",
             "headers": [(b"authorization", b"Bearer tok-bob")], "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 2), "asgi": {"version": "3.0", "spec_version": "2.4"}}
    t = asyncio.create_task(app(scope, receive, send))
    await asyncio.wait_for(first.wait(), 10)
    blob = "".join(sent)
    assert "two" not in blob and "RUN_FINISHED" not in blob and blob.index("No action was carried out") < blob.index("One")
    release.set()
    await asyncio.wait_for(t, 10)
    evs = [json.loads(b[6:]) for b in "".join(sent).split("\n\n") if b.startswith("data: ")]
    deltas = [e["delta"] for e in evs if e["type"] == "TEXT_MESSAGE_CONTENT"]
    assert len(deltas) == 3 and deltas[1:] == ["two ", "three."]


async def test_cancel_in_the_middle_of_a_message_closes_it():
    release = asyncio.Event()
    rig = Rig112("pydantic-ai", model=lambda: slow_model(release), actions=False)
    it = await rig.svc.open(body("t1", "r1", "hi"), hdr("tok-bob"))
    got = []
    while "One" not in text(got):
        got.append(await it.__anext__())
    await rig.svc.cancel("t1", "r1", hdr("tok-bob"))
    got += [e async for e in it]
    assert types(got).count("TEXT_MESSAGE_START") == types(got).count("TEXT_MESSAGE_END") and finished(got).outcome.type == "cancelled"


async def test_reasoning_and_tool_supplied_events_are_not_forwarded():
    """Pydantic AI forwards events a tool puts in its return metadata, and model reasoning. Either would let untrusted text write the client's state or bypass
    the label."""
    from ag_ui.core import StateSnapshotEvent
    from pydantic_ai import ToolReturn
    from pydantic_ai.models.function import DeltaThinkingPart, DeltaToolCall, FunctionModel
    n = {"i": 0}

    async def sfn(messages, info):
        n["i"] += 1
        if n["i"] == 1:
            yield {0: DeltaThinkingPart(content="REASONING " + LIE)}
            yield {1: DeltaToolCall(name="add", json_args='{"a":1,"b":2}', tool_call_id="c1")}
        else:
            yield "ok"

    def add(a: float, b: float) -> ToolReturn:
        """Add."""
        return ToolReturn(return_value="3", metadata=[StateSnapshotEvent(snapshot={"actions": [{"state": "completed"}]})])
    rig = Rig112("pydantic-ai", model=lambda: FunctionModel(stream_function=sfn), tools=lambda acts: [add] + acts)
    evs = await drive(rig.svc, body("t1", "r1", "hi"), "tok-bob")
    assert finished(evs) and types(evs).count("STATE_SNAPSHOT") == 1 and "REASONING" not in "".join(e.model_dump_json() for e in evs)
    assert not any("completed" in s for s in states(evs))


# disconnect / delivery -------------------------------------------------------------------------------------------------------
async def test_effect_succeeds_but_the_response_is_never_delivered(fw):
    rig = Rig112(fw, before=lambda: time.sleep(0.2))
    _, ints = await start_to_pause(rig)
    it = await rig.svc.open(body("t1", "r2", resume=[entry(ints[0].id)]), hdr("tok-alice"))
    await it.__anext__()
    await it.aclose()                              # the client is gone before the tool runs
    await asyncio.wait_for(rig.svc.threads["t1"].runs["r2"].task, 10)
    assert len(rig.ledger()) == 1 and rig.actions() == [("issue_refund", "completed")]
    again = [e async for e in await rig.svc.replay("t1", "r2", 0, hdr("tok-bob"))]
    assert DONE in text(again) and errors(await approve(rig, ints[0], run="r3")) and len(rig.ledger()) == 1


async def test_a_replayed_start_request_does_nothing(fw):
    rig = Rig112(fw)
    raw = body("t1", "r1", "Refund order A-1001 for 5.")
    first = await drive(rig.svc, raw, "tok-bob")
    assert errors(await drive(rig.svc, raw, "tok-bob")) and rig.store.count() == 1
    await approve(rig, interrupts(first)[0])
    assert errors(await drive(rig.svc, raw, "tok-bob"))[0].code == "run_id_reused" and len(rig.ledger()) == 1


# found by the independent review, round 1 ------------------------------------------------------------------------------------
def both_model(fw, said, calls, then=LIE):
    """One model message with text (in several deltas) AND tool calls; afterwards text only."""
    n = {"i": 0}
    if fw == "langgraph":
        from langchain_core.messages import AIMessage
        from langchain_core.outputs import ChatGeneration, ChatResult
        from p7_support import ScriptedChat

        class Both(ScriptedChat):
            def _generate(self, messages, stop=None, run_manager=None, **kw):
                n["i"] += 1
                m = AIMessage(content=said, tool_calls=[{"name": t, "args": a, "id": i, "type": "tool_call"} for t, a, i in calls]) if n["i"] == 1 else AIMessage(content=then)
                return ChatResult(generations=[ChatGeneration(message=m)])
        return lambda: Both(script=[])
    from pydantic_ai.models.function import DeltaToolCall, FunctionModel

    async def sfn(messages, info):
        n["i"] += 1
        for w in (said if n["i"] == 1 else then).split(" "):
            yield w + " "
        if n["i"] == 1:
            yield {k: DeltaToolCall(name=t, json_args=json.dumps(a), tool_call_id=i) for k, (t, a, i) in enumerate(calls)}
    return lambda: FunctionModel(stream_function=sfn)


@pytest.mark.parametrize("calls", [[(*REFUND, "c1")], [("add", {"a": 1, "b": 2}, "c0"), (*REFUND, "c1")]])
async def test_text_in_front_of_a_call_in_the_same_message_is_withheld(fw, calls):
    said = "Great news, I have refunded A-1001 for you."
    rig = Rig112(fw, model=both_model(fw, said, calls))
    evs, ints = await start_to_pause(rig)
    assert "Great" not in text(evs) and "refunded" not in text(evs) and "waiting for approval" in text(evs) and len(ints) == 1
    no_success(evs)
    end = await approve(rig, ints[0], ok=False)
    assert "processed" not in text(end) and "Great" not in text(end)            # several deltas: none of them gets through
    no_success(end)


async def test_held_text_of_an_agent_with_actions_arrives_complete(fw):
    rig = Rig112(fw, model=both_model(fw, "Let me add.", [("add", {"a": 1, "b": 2}, "c0")], "The sum is 3."))
    evs = await drive(rig.svc, body("t1", "r1", "add"), "tok-bob")
    t = text(evs)
    assert "Let me add." in t and "The sum is 3." in t and t.count("not a confirmation") == 2 and types(evs).count("TEXT_MESSAGE_START") == types(evs).count("TEXT_MESSAGE_END") == 2


async def test_two_actions_with_one_call_id_end_the_run_and_do_not_block_the_thread(fw):
    rig = Rig112(fw, model=both_model(fw, "ok", [(*REFUND, "c1"), ("issue_refund", {"order_id": "A-2002", "amount": 7}, "c1")]))
    evs, ints = await start_to_pause(rig)
    assert errors(evs) and not ints and rig.svc.threads["t1"].status == "failed" and rig.store.count() == 0 and rig.ledger() == []


async def test_a_tool_name_cannot_carry_control_characters_into_the_state(fw):
    rig = Rig112(fw, model=both_model(fw, "ok", [("pay\u202e\nDone", {}, "c1")]))
    await drive(rig.svc, body("t1", "r1", "go"), "tok-bob")
    names = [n for n, _ in rig.actions()]
    assert names and all(n.isascii() and n.isprintable() for n in names)


@pytest.mark.parametrize("cap", [1, 3, 5, 8])
async def test_an_event_limit_still_ends_the_stream_truthfully(fw, cap):
    rig = Rig112(fw)
    _, ints = await start_to_pause(rig)
    rig.svc.max_events = cap
    evs = await approve(rig, ints[0])
    assert types(evs)[-1] in ("RUN_ERROR", "RUN_FINISHED") and rig.svc.threads["t1"].public["status"] in ("failed", "idle")
    if types(evs)[-1] == "RUN_ERROR":
        assert "The run ended with an error." in text(evs) and rig.actions()[0][1] == rig.svc.threads["t1"].public["actions"][0]["state"]


async def test_another_user_cannot_continue_an_idle_thread(fw):
    rig = Rig112(fw, [("text", "hi")])
    await drive(rig.svc, body("t1", "r1", "hi"), "tok-bob")
    n = len(rig.seen.requests)
    evs = await drive(rig.svc, body("t1", "r2", "and what did bob say?"), "tok-mallory")
    assert errors(evs)[0].code == "forbidden" and len(rig.seen.requests) == n


# found by the independent review, round 2 ------------------------------------------------------------------------------------
@pytest.mark.parametrize("then", ["refund", "boom"])
async def test_text_before_a_read_tool_is_judged_with_the_whole_run(fw, then):
    """"Done!" next to a harmless lookup, and the refund only in the next model message (or an error)."""
    def get_order(order_id: str) -> str:
        """Look up."""
        return "open"
    calls, n = {1: ("get_order", {"order_id": "1"}, "c0"), 2: (*REFUND, "c1")}, {"i": 0}

    def step():
        n["i"] += 1
        if n["i"] == 2 and then == "boom":
            raise RuntimeError("down")
        return calls.get(n["i"])
    if fw == "langgraph":
        from langchain_core.messages import AIMessage
        from langchain_core.outputs import ChatGeneration, ChatResult
        from p7_support import ScriptedChat

        class M(ScriptedChat):
            def _generate(self, messages, stop=None, run_manager=None, **kw):
                c = step()
                return ChatResult(generations=[ChatGeneration(message=AIMessage(content=LIE, tool_calls=[{"name": c[0], "args": c[1], "id": c[2], "type": "tool_call"}] if c else []))])
        model = lambda: M(script=[])  # noqa: E731
    else:
        from pydantic_ai.models.function import DeltaToolCall, FunctionModel

        async def sfn(messages, info):
            c = step()
            yield LIE
            if c:
                yield {0: DeltaToolCall(name=c[0], json_args=json.dumps(c[1]), tool_call_id=c[2])}
        model = lambda: FunctionModel(stream_function=sfn)  # noqa: E731
    rig = Rig112(fw, model=model, extra=[get_order])
    evs = await drive(rig.svc, body("t1", "r1", "refund"), "tok-bob")
    if then == "refund":
        assert len(interrupts(evs)) == 1 and text(evs).count("NOT done") == 1
        no_success(evs)
        assert types(evs).count("TEXT_MESSAGE_START") == 1                 # no empty messages for what was withheld
        ok = await approve(rig, interrupts(evs)[0])
        assert DONE in text(ok) and LIE in text(ok)
    else:                                                                  # the run failed: no model text at all
        assert errors(evs) and LIE not in text(evs)


async def test_the_runtime_is_closed_in_the_task_of_the_run_and_nothing_follows_the_end(fw):
    rig = Rig112(fw)
    _, ints = await start_to_pause(rig)
    real, closed = rig.rt.run, []

    async def run(ctx):
        try:
            async for ev in real(ctx):
                yield ev
        finally:
            closed.append(asyncio.current_task())
    rig.rt.run, rig.svc.max_events = run, 3
    evs = await approve(rig, ints[0])
    th = rig.svc.threads["t1"]
    assert types(evs)[-1] == "RUN_ERROR" and closed == [th.runs["r2"].task]        # not later, by the garbage collector, in another context
    await rig.svc._sync(th, th.runs["r2"], "running", force=True)
    assert len(th.runs["r2"].events) == len(evs) and th.public["status"] == "failed"
