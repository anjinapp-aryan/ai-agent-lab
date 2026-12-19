"""Phase 7 protocol correctness, lifecycle, state, streaming, disconnect/reconnect, cancellation and privacy. Both frameworks, offline."""
import asyncio
import json

import pytest
from ag_ui.core import Event, EventType, RunAgentInput
from ag_ui.encoder import EventEncoder
from lab_common.prompts import SYSTEM_INSTRUCTIONS
from p7_support import (FWS, REFUND, AguiHTTPError, Rig, auth, body, collect, entry, errors, finished, hdr, interrupts, start_to_pause, types)
from pydantic import TypeAdapter

ADD = ("add", {"a": 120, "b": 45})
MUL = ("multiply", {"a": 165, "b": 3})
SEQ = [("call", [ADD]), ("call", [MUL]), ("text", "495")]
ENC = EventEncoder()


@pytest.fixture(params=FWS)
def fw(request):
    return request.param


def wire(evs):
    """Through the official encoder and back through the official `Event` union: every emitted event must be a valid AG-UI event."""
    out = []
    for e in evs:
        s = ENC.encode(e)
        assert s.startswith("data: ") and s.endswith("\n\n")
        out.append(TypeAdapter(Event).validate_json(s[6:]))
    return out


def check_lifecycle(evs, thread, run, known=()):
    t = types(evs)
    assert t[0] == "RUN_STARTED" and t[-1] in ("RUN_FINISHED", "RUN_ERROR") and sum(x in ("RUN_FINISHED", "RUN_ERROR") for x in t) == 1
    assert evs[0].thread_id == thread and evs[0].run_id == run and evs[0].protocol_version == "1.0"
    seqs = [e.metadata["lab"]["seq"] for e in evs]
    assert seqs == list(range(len(evs)))                                   # contiguous, unique: duplicates are detectable by clients
    msg, call = {}, {k: ["start", "args", "end"] for k in known}
    for e in evs:
        if e.type == EventType.TEXT_MESSAGE_START:
            assert e.message_id not in msg; msg[e.message_id] = ["start"]
        elif e.type == EventType.TEXT_MESSAGE_CONTENT:
            assert msg[e.message_id][-1] in ("start", "content"); msg[e.message_id].append("content")
        elif e.type == EventType.TEXT_MESSAGE_END:
            assert msg[e.message_id][-1] in ("start", "content"); msg[e.message_id].append("end")
        elif e.type == EventType.TOOL_CALL_START:
            assert e.tool_call_id not in call; call[e.tool_call_id] = ["start"]
        elif e.type == EventType.TOOL_CALL_ARGS:
            assert call[e.tool_call_id][-1] in ("start", "args"); call[e.tool_call_id].append("args")
        elif e.type == EventType.TOOL_CALL_END:
            assert call[e.tool_call_id][-1] in ("start", "args"); call[e.tool_call_id].append("end")
        elif e.type == EventType.TOOL_CALL_RESULT:
            assert call[e.tool_call_id][-1] == "end"; call[e.tool_call_id].append("result")
    assert all(v[-1] == "end" for v in msg.values())                      # no open text message at the end of a stream
    assert not any(e.type in (EventType.RAW, EventType.CUSTOM) for e in evs)
    return msg, call


# protocol ----------------------------------------------------------------------------------------------------------------
async def test_tool_loop_stream_is_valid_ordered_and_matches_the_run_result(fw):
    rig = Rig(fw, SEQ)
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    wire(evs)
    msg, call = check_lifecycle(evs, "t1", "r1")
    assert len(call) == 2 and all(v == ["start", "args", "end", "result"] for v in call.values())
    assert finished(evs).outcome.type == "success"
    starts = [e for e in evs if e.type == EventType.TOOL_CALL_START]
    assert [s.tool_call_name for s in starts] == ["add", "multiply"]
    args = [json.loads(e.delta) for e in evs if e.type == EventType.TOOL_CALL_ARGS]
    assert args == [ADD[1], MUL[1]]
    assert [e.content for e in evs if e.type == EventType.TOOL_CALL_RESULT] == ["165.0", "495.0"]
    r = rig.svc.threads["t1"].result                                          # RunResult / ToolCallRecord evidence is preserved
    assert [(t.name, t.status) for t in r.tool_calls] == [("add", "completed"), ("multiply", "completed")] and r.final_text == "495"
    assert {t.call_id for t in r.tool_calls} == {s.tool_call_id for s in starts}   # AG-UI tool_call_id == ToolCallRecord.call_id


async def test_state_snapshot_then_deltas_reproduce_the_server_state(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")])
    evs, ints = await start_to_pause(rig)
    snap = next(e for e in evs if e.type == EventType.STATE_SNAPSHOT).snapshot
    state = dict(snap)
    for e in evs:
        if e.type == EventType.STATE_DELTA:
            for op in e.delta:
                k = op.path[1:] if hasattr(op, "path") else op["path"][1:]
                o = op.op.value if hasattr(op.op, "value") else op.op
                if o == "remove":
                    state.pop(k)
                else:
                    state[k] = op.value
    assert state == rig.svc.threads["t1"].public and state["status"] == "awaiting_approval"
    assert state["pendingApprovals"][0]["approvalId"] == ints[0].id and '"args"' not in json.dumps(state["pendingApprovals"])


async def test_approval_flow_event_lifecycle_both_runs(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "Refund issued.")])
    e1, ints = await start_to_pause(rig)
    check_lifecycle(wire(e1), "t1", "r1")
    assert finished(e1).outcome.type == "interrupt" and ints[0].tool_call_id in [e.tool_call_id for e in e1 if e.type == EventType.TOOL_CALL_START]
    e2 = await collect(rig.svc, body("t1", "r2", resume=[entry(ints[0].id)], parent="r1"), "tok-alice")
    check_lifecycle(wire(e2), "t1", "r2", known=[ints[0].tool_call_id])
    assert e2[0].parent_run_id == "r1" and [e.tool_call_id for e in e2 if e.type == EventType.TOOL_CALL_RESULT] == [ints[0].tool_call_id]


async def test_empty_model_response(fw):
    rig = Rig(fw, [("text", "")])
    evs = await collect(rig.svc, body("t1", "r1", "hi"), "tok-bob")
    check_lifecycle(wire(evs), "t1", "r1")
    if fw == "langgraph":                                   # an empty AIMessage ends the loop normally; no text message is invented
        assert finished(evs).outcome.type == "success" and rig.svc.threads["t1"].status == "idle"
        assert not [e for e in evs if e.type == EventType.TEXT_MESSAGE_START]
    else:                                                   # Pydantic AI treats an empty response as unexpected model behavior (retries, then fails)
        assert types(evs)[-1] == "RUN_ERROR" and rig.svc.threads["t1"].status == "failed"


async def test_multiple_and_parallel_tool_calls(fw):
    rig = Rig(fw, [("call", [ADD, MUL, ("subtract", {"a": 9, "b": 4})]), ("text", "done")])
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    _, call = check_lifecycle(evs, "t1", "r1")
    assert len(call) == 3 and all(v[-1] == "result" for v in call.values())


async def test_mixed_batch_only_unsafe_call_needs_approval(fw):
    rig = Rig(fw, [("call", [ADD, REFUND]), ("text", "done")])
    evs, ints = await start_to_pause(rig)
    assert len(ints) == 1 and ints[0].metadata["toolName"] == "issue_refund"
    e2 = await collect(rig.svc, body("t1", "r2", resume=[entry(ints[0].id)]), "tok-alice")
    assert finished(e2).outcome.type == "success" and len(rig.ledger()) == 1


async def test_tool_failure_is_represented_per_framework(fw):
    rig = Rig(fw, [("call", [("divide", {"a": 1, "b": 0})]), ("text", "cannot")])
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    r = rig.svc.threads["t1"].result
    assert [t.name for t in r.tool_calls] == ["divide"]                      # partial evidence is kept either way
    if fw == "langgraph":                                                    # ToolNode turns the error into a tool message; the loop continues
        assert finished(evs).outcome.type == "success" and r.tool_calls[0].status == "failed"
        assert any(e.type == EventType.TOOL_CALL_RESULT and "ZeroDivision" in e.content for e in evs)
    else:                                                                    # Pydantic AI: an escaping tool exception ends the run (Phase 1 finding)
        assert types(evs)[-1] == "RUN_ERROR" and rig.svc.threads["t1"].status == "failed"


async def test_model_failure_is_a_sanitized_run_error(fw):
    rig = Rig(fw, [("call", [ADD]), ("boom", None)])
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    wire(evs)
    assert types(evs)[-1] == "RUN_ERROR" and finished(evs) is None           # a failed run is never reported as finished
    blob = "".join(e.model_dump_json() for e in evs)
    assert "SECRET-DETAIL" not in blob and "Traceback" not in blob and "RuntimeError" not in blob
    assert rig.svc.threads["t1"].status == "failed" and [t.name for t in rig.svc.threads["t1"].result.tool_calls] == ["add"]


async def test_iteration_limit_ends_in_run_error_with_partial_evidence(fw):
    rig = Rig(fw, [("call", [ADD])])                                         # the model never stops calling tools
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    assert types(evs)[-1] == "RUN_ERROR" and len(rig.svc.threads["t1"].result.tool_calls) >= 5


# reconnect / disconnect ---------------------------------------------------------------------------------------------------
async def test_disconnect_does_not_stop_the_run_and_replay_is_side_effect_free(fw):
    rig = Rig(fw, SEQ)
    it = await rig.svc.open(body("t1", "r1", "go"), hdr("tok-bob"))
    first = [await it.__anext__(), await it.__anext__()]
    await it.aclose()                                                         # client drops
    th = rig.svc.threads["t1"]
    await asyncio.wait_for(th.runs["r1"].task, 10)
    assert th.status == "idle" and th.runs["r1"].outcome == "success"         # the SERVER decided: the run completed without the client
    full = [e async for e in await rig.svc.replay("t1", "r1", 0, hdr("tok-bob"))]
    tail = [e async for e in await rig.svc.replay("t1", "r1", 2, hdr("tok-bob"))]
    assert [e.metadata["lab"]["seq"] for e in full] == list(range(len(full))) and full[:2] == first and tail == full[2:]
    assert [e.model_dump_json() for e in full] == [e.model_dump_json() for e in [e async for e in await rig.svc.replay("t1", "r1", 0, hdr("tok-bob"))]]


async def test_disconnect_while_waiting_for_approval_then_reconnect_executes_once(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")])
    it = await rig.svc.open(body("t1", "r1", "refund"), hdr("tok-bob"))
    await it.__anext__()
    await it.aclose()
    th = rig.svc.threads["t1"]
    await asyncio.wait_for(th.runs["r1"].task, 10)
    assert th.status == "awaiting_approval" and rig.ledger() == []
    ints = interrupts([e async for e in await rig.svc.replay("t1", "r1", 0, hdr("tok-bob"))])      # reconnect: same interrupt, same id
    assert len(ints) == 1
    for _ in range(3):                                                        # repeated reconnects create no approval and no effect
        assert interrupts([e async for e in await rig.svc.replay("t1", "r1", 0, hdr("tok-bob"))])[0].id == ints[0].id
    assert rig.store.count() == 1 and rig.ledger() == []
    await collect(rig.svc, body("t1", "r2", resume=[entry(ints[0].id)]), "tok-alice")
    rejected_again = await collect(rig.svc, body("t1", "r3", resume=[entry(ints[0].id)]), "tok-alice")
    assert errors(rejected_again) and len(rig.ledger()) == 1


async def test_partial_stream_is_never_a_success(fw):
    rig = Rig(fw, [("call", [ADD]), ("boom", None)])
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    for k in range(1, len(evs)):                                              # any prefix of any stream: no RUN_FINISHED before the end
        assert finished(evs[:k]) is None
    assert rig.svc.threads["t1"].runs["r1"].outcome == "error"


async def test_second_run_on_a_busy_thread_is_rejected_and_other_threads_are_isolated(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")])
    a, b = await asyncio.gather(start_to_pause(rig, "tA", "r1"), start_to_pause(rig, "tB", "r1"))
    assert a[1][0].id != b[1][0].id
    for evs, th in ((a[0], "tA"), (b[0], "tB")):
        assert all(getattr(e, "thread_id", th) == th for e in evs)
        assert next(e for e in evs if e.type == EventType.STATE_SNAPSHOT).snapshot["threadId"] == th
    busy = await collect(rig.svc, body("tA", "r9", "again"), "tok-bob")
    assert errors(busy) and errors(busy)[0].code == "thread_busy"
    await collect(rig.svc, body("tA", "r2", resume=[entry(a[1][0].id)]), "tok-alice")
    assert len(rig.ledger()) == 1 and rig.svc.threads["tB"].status == "awaiting_approval"


# cancellation --------------------------------------------------------------------------------------------------------------
async def test_cancel_stops_waiting_not_the_work_and_blocks_further_approvals(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")], sleep=0.4)
    _, ints = await start_to_pause(rig)
    it = await rig.svc.open(body("t1", "r2", resume=[entry(ints[0].id)]), hdr("tok-alice"))
    await it.__anext__()
    await asyncio.sleep(0.15)                                                 # the tool body is running (its claim is taken)
    assert await rig.svc.cancel("t1", "r2", hdr("tok-bob")) == "cancelling"
    rest = [e async for e in it]
    assert types(rest)[-1] == "RUN_FINISHED" and rest[-1].outcome.type == "cancelled"
    th = rig.svc.threads["t1"]
    assert th.status == "cancelled" and th.runs["r2"].outcome == "cancelled"
    await asyncio.sleep(0.7)
    assert len(rig.ledger()) == 1                                             # observed: the in-flight effect committed; cancel is not an undo
    assert errors(await collect(rig.svc, body("t1", "r3", resume=[entry(ints[0].id)]), "tok-alice"))
    assert len(rig.ledger()) == 1


async def test_only_the_owner_can_cancel(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")])
    await start_to_pause(rig)
    for tok in ("tok-mallory", "tok-alice"):
        with pytest.raises(AguiHTTPError):
            await rig.svc.cancel("t1", "r1", hdr(tok))


# security / privacy at the protocol boundary --------------------------------------------------------------------------------
async def test_no_system_prompt_no_raw_events_no_framework_state_in_any_event(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "Refund issued.")])
    e1, ints = await start_to_pause(rig)
    e2 = await collect(rig.svc, body("t1", "r2", resume=[entry(ints[0].id)]), "tok-alice")
    blob = "".join(ENC.encode(e) for e in e1 + e2)
    assert SYSTEM_INSTRUCTIONS[:40] not in blob and "rawEvent" not in blob and "RAW" not in blob
    for forbidden in ("checkpoint", "thread_id\":\"agui", "signing", "KEY", "InMemorySaver", "claimed_by", "args_digest\":", "worker"):
        assert forbidden not in blob, forbidden
    assert not any(e.type in (EventType.RAW, EventType.CUSTOM) for e in e1 + e2)


async def test_secrets_in_model_text_are_scrubbed_on_the_wire(fw):
    rig = Rig(fw, [("text", "your key is sk-abcdefgh12345678 and token: hunter2hunter2")])
    evs = await collect(rig.svc, body("t1", "r1", "go"), "tok-bob")
    blob = "".join(e.model_dump_json() for e in evs)
    assert "sk-abcdefgh12345678" not in blob and "hunter2hunter2" not in blob


async def test_redacted_content_policy_withholds_content_but_keeps_the_lifecycle(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "Refund issued to A-1001.")], content="redacted")
    e1, ints = await start_to_pause(rig)
    e2 = await collect(rig.svc, body("t1", "r2", resume=[entry(ints[0].id)]), "tok-alice")
    blob = "".join(e.model_dump_json() for e in e1 + e2)
    assert "A-1001" not in blob and "Refund issued" not in blob and "args withheld" in ints[0].message or "withheld" in ints[0].message
    assert len(rig.ledger()) == 1 and finished(e2).outcome.type == "success"


async def test_http_level_rejections_are_generic_and_leak_nothing(fw):
    rig = Rig(fw, [("text", "hi")])
    with pytest.raises(AguiHTTPError) as e:
        await collect(rig.svc, b"{not json", "tok-bob")
    assert e.value.status == 400 and "Expecting" not in e.value.message and "pydantic" not in e.value.message.lower()
    with pytest.raises(AguiHTTPError) as e:
        await collect(rig.svc, body("t1", "r1", "x" * 70_000), "tok-bob")
    assert e.value.status == 413
    with pytest.raises(AguiHTTPError) as e:
        await collect(rig.svc, json.dumps({"threadId": "t1"}).encode(), "tok-bob")
    assert e.value.status == 400
    big = await collect(rig.svc, body("t1", "r1", "x" * 9_000), "tok-bob")      # inside the body cap, above the text cap
    assert errors(big) and errors(big)[0].code == "invalid_input" and "t1" not in rig.svc.threads
    assert errors(await collect(rig.svc, body("t1", "r2"), "tok-bob"))           # no user message


async def test_cross_session_access_is_hidden(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")])
    await start_to_pause(rig)
    with pytest.raises(AguiHTTPError):
        await rig.svc.replay("t1", "r1", 0, hdr("tok-mallory"))
    with pytest.raises(AguiHTTPError):
        rig.svc.public_state("t1", hdr("tok-mallory"))
    hijack = await collect(rig.svc, body("t1", "r7", "take over"), "tok-mallory")      # another principal cannot start runs on t1
    assert errors(hijack) and rig.svc.threads["t1"].owner == "bob"
    with pytest.raises(AguiHTTPError):
        await rig.svc.replay("nope", "r1", 0, hdr("tok-bob"))


async def test_reconnect_race_replay_while_running_sees_every_event_once(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "ok")], sleep=0.2)
    _, ints = await start_to_pause(rig)
    it = await rig.svc.open(body("t1", "r2", resume=[entry(ints[0].id)]), hdr("tok-alice"))
    await it.__anext__()
    late = [e async for e in await rig.svc.replay("t1", "r2", 0, hdr("tok-bob"))]     # joins mid-run, follows to the end
    orig = [e async for e in it]
    assert [e.metadata["lab"]["seq"] for e in late] == list(range(len(late))) and len(late) == len(orig) + 1
    assert len(rig.ledger()) == 1
