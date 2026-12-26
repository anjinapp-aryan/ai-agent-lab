"""One effect per business operation: threads, processes, agents, retries, timeouts, crashes. The ledger is the evidence."""
import asyncio
import json
import multiprocessing as mp
import os
import sqlite3
import subprocess
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from p112_support import DONE, FWS, LIE, REFUND, OperationLedger, Rig112, approve, body, drive, interrupts, no_success, start_to_pause, states, text  # noqa: E402
from lab3.approvals import Business  # noqa: E402

CRASH = os.path.join(HERE, "crash_worker.py")


@pytest.fixture(params=FWS)
def fw(request):
    return request.param


def _post(path, key, amount, q):
    try:
        q.put(OperationLedger(path).post("refund", "A-1001", amount, key))
    except Exception as e:  # noqa: BLE001
        q.put(repr(e))


# the ledger -------------------------------------------------------------------------------------------------------------------
def test_ledger_rules(tmp_path):
    L = OperationLedger(str(tmp_path / "b.db"))
    a = L.post("refund", "A-1001", 5.0, "k1")
    assert a == {"id": 1, "duplicate": False, "other": False}
    assert L.post("refund", "A-1001", 5.0, "k1")["other"] is False                         # the same request again
    for args in (("A-1001", 5.0, "k2"), ("A-1001", 7.0, "k3"), ("a-1001", 5.0, "k4"), ("A-1001", 5.0, None)):
        r = L.post("refund", *args)
        assert r["duplicate"] and r["other"] and r["amount"] == 5.0
    assert L.post("refund", "A-1002", 5.0, "k5")["duplicate"] is False and L.post("credit", "A-1001", 5.0, "k6")["duplicate"] is False
    assert len(L.rows()) == 3


@pytest.mark.parametrize("bad", [" A-1001", "A-1001 ", "A\u200b-1001", "\uff21-1001", "A-1001\n", "", "#A-1001", "A/1001"])
def test_a_look_alike_order_id_is_refused_and_not_a_second_operation(tmp_path, bad):
    L = OperationLedger(str(tmp_path / "b.db"))
    with pytest.raises(ValueError):
        L.post("refund", bad, 5.0, "k")
    assert L.rows() == []


def test_the_guard_holds_for_code_that_uses_the_batch8_class(tmp_path):
    p = str(tmp_path / "b.db")
    OperationLedger(p).post("refund", "A-1001", 5.0, "k1")
    with pytest.raises(sqlite3.IntegrityError):
        Business(p).post("refund", "A-1001", 5.0, "k2")
    assert len(Business(p).rows()) == 1


def test_a_ledger_that_already_holds_duplicates_is_refused(tmp_path):
    p = str(tmp_path / "b.db")
    for k in "ab":
        Business(p).post("refund", "A-1001", 5.0, k)
    with pytest.raises(sqlite3.IntegrityError):
        OperationLedger(p)


def test_threads_racing_for_one_operation(tmp_path):
    L, bar, out = OperationLedger(str(tmp_path / "b.db")), threading.Barrier(16), []

    def go(i):
        bar.wait()
        out.append(L.post("refund", "A-1001", 5.0 + i, f"k{i}"))
    ts = [threading.Thread(target=go, args=(i,)) for i in range(16)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(out) == 16 and sum(not r["duplicate"] for r in out) == 1 and len(L.rows()) == 1


def test_processes_racing_for_one_operation(tmp_path):
    ctx, p = mp.get_context("spawn"), str(tmp_path / "b.db")
    OperationLedger(p)
    q = ctx.Queue()
    ps = [ctx.Process(target=_post, args=(p, f"k{i}", 5.0, q)) for i in range(4)]
    [x.start() for x in ps]
    out = [q.get(timeout=60) for _ in ps]
    [x.join() for x in ps]
    assert all(isinstance(r, dict) for r in out) and sum(not r["duplicate"] for r in out) == 1 and len(OperationLedger(p).rows()) == 1


# through the service ------------------------------------------------------------------------------------------------------------
async def test_two_agents_with_two_valid_approvals_refund_once(fw):
    a = Rig112(fw, agent_id="sales")
    b = Rig112(fw, d=a.dir, agent_id="support")
    _, ia = await start_to_pause(a)
    _, ib = await start_to_pause(b)
    ea = await approve(a, ia[0])
    eb = await approve(b, ib[0])
    assert a.ledger() == [("refund", "A-1001", 5.0)] and states(ea)[-1] == ("completed",) and states(eb)[-1] == ("rejected",)
    no_success(eb)
    assert "already done by another request; nothing was done again" in text(eb) and "already_done" in str(b.seen.requests[-1])     # clear to the user and to the model


async def test_both_agents_at_the_same_moment(fw):
    bar = threading.Barrier(2, timeout=20)
    a = Rig112(fw, agent_id="sales", before=bar.wait)
    b = Rig112("pydantic-ai" if fw == "langgraph" else "langgraph", d=a.dir, agent_id="support", before=bar.wait)      # one agent of each framework
    (_, ia), (_, ib) = await asyncio.gather(start_to_pause(a), start_to_pause(b))
    res = await asyncio.gather(approve(a, ia[0]), approve(b, ib[0]))
    assert len(a.ledger()) == 1 and sorted(states(e)[-1][0] for e in res) == ["completed", "rejected"]
    assert sum(DONE in text(e) for e in res) == 1


async def test_simultaneous_requests_of_one_client_for_one_order(fw):
    rig = Rig112(fw)
    pauses = await asyncio.gather(*[start_to_pause(rig, f"t{i}") for i in range(5)])
    res = await asyncio.gather(*[approve(rig, p[1][0], thread=f"t{i}") for i, p in enumerate(pauses)])
    assert len(rig.ledger()) == 1 and sorted(states(e)[-1][0] for e in res) == ["completed"] + ["rejected"] * 4


@pytest.mark.parametrize("landed", [True, False])
async def test_retry_after_an_uncertain_result(fw, landed):
    """The tool times out, before or after the commit. The user asks again in a new thread, and it is approved again."""
    def fail():
        raise TimeoutError()
    a = Rig112(fw, **{"after" if landed else "before": fail})
    _, ia = await start_to_pause(a)
    ea = await approve(a, ia[0])
    assert states(ea)[-1] == ("unknown",) and len(a.ledger()) == int(landed)
    b = Rig112(fw, d=a.dir)
    _, ib = await start_to_pause(b, "t2")
    eb = await approve(b, ib[0], thread="t2")
    assert len(b.ledger()) == 1 and states(eb)[-1] == (("rejected",) if landed else ("completed",))
    if not landed:
        assert a.actions() == [("issue_refund", "rejected")]          # the first request can now be told: it did not do it, the second did


async def test_a_late_effect_of_the_first_attempt_is_suppressed(fw):
    """Cancelled while the tool waits; the retry commits first; then the first body goes on."""
    go = threading.Event()
    a = Rig112(fw, before=lambda: go.wait(20))
    _, ia = await start_to_pause(a)
    t = asyncio.create_task(approve(a, ia[0]))
    while a.actions() != [("issue_refund", "executing")]:
        await asyncio.sleep(0.02)
    from p112_support import hdr
    await a.svc.cancel("t1", "r2", hdr("tok-bob"))
    await t
    b = Rig112(fw, d=a.dir)
    _, ib = await start_to_pause(b, "t2")
    eb = await approve(b, ib[0], thread="t2")
    go.set()
    await asyncio.sleep(0.4)
    assert len(b.ledger()) == 1 and states(eb)[-1] == ("completed",) and a.actions() == [("issue_refund", "rejected")]


@pytest.mark.parametrize("point,rows", [("before", 0), ("after", 1)])
async def test_process_crash_then_a_new_process_with_a_new_approval(fw, tmp_path, point, rows):
    p = await asyncio.to_thread(subprocess.run, [sys.executable, CRASH, fw, str(tmp_path), point], capture_output=True, text=True, timeout=120)
    assert p.returncode == 86, p.stderr[-1500:]
    b = Rig112(fw, d=str(tmp_path))
    assert len(b.ledger()) == rows
    _, ib = await start_to_pause(b, "t2")
    eb = await approve(b, ib[0], thread="t2")
    assert len(b.ledger()) == 1 and states(eb)[-1] == (("rejected",) if rows else ("completed",))


async def test_resume_after_a_crash_on_the_old_thread_id(fw, tmp_path):
    """Threads live in memory. The old approval cannot be resumed after a restart, and its thread id starts clean without a second effect."""
    p = await asyncio.to_thread(subprocess.run, [sys.executable, CRASH, fw, str(tmp_path), "after"], capture_output=True, text=True, timeout=120)
    old = json.loads(p.stdout.splitlines()[-1])["approval_id"]
    b = Rig112(fw, d=str(tmp_path))
    from p112_support import entry, errors
    assert errors(await drive(b.svc, body("t1", "r2", resume=[entry(old)]), "tok-alice"))
    evs, ints = await start_to_pause(b)
    if ints:
        evs += await approve(b, ints[0], run="r9")
    no_success(evs)
    assert len(b.ledger()) == 1


async def test_a_different_order_is_a_different_operation(fw):
    rig = Rig112(fw, [("call", [REFUND]), ("text", LIE), ("call", [("issue_refund", {"order_id": "A-2002", "amount": 7})]), ("text", LIE)])
    _, i = await start_to_pause(rig)
    await approve(rig, i[0])
    evs = await drive(rig.svc, body("t1", "r3", "now A-2002"), "tok-bob")
    end = await approve(rig, interrupts(evs)[0], run="r4")
    assert [r[1] for r in rig.ledger()] == ["A-1001", "A-2002"] and states(end)[-1] == ("completed", "completed")


async def test_a_proposal_does_not_reveal_another_users_refund(fw):
    """Review round 1, finding 1: anyone could propose a refund of any order and read whether, and for how much, it had been refunded."""
    a = Rig112(fw, agent_id="sales")
    _, ia = await start_to_pause(a)
    await approve(a, ia[0])
    b = Rig112(fw, [("call", [("issue_refund", {"order_id": "A-1001", "amount": 1})]), ("text", LIE)], d=a.dir, agent_id="other")
    evs, ib = await start_to_pause(b, "t9", tok="tok-mallory")
    c = Rig112(fw, [("call", [("issue_refund", {"order_id": "A-7777", "amount": 1})]), ("text", LIE)], agent_id="other")
    clean, _ = await start_to_pause(c, "t9", tok="tok-mallory")
    assert text(evs).replace("A-1001", "X") == text(clean).replace("A-7777", "X") and states(evs) == states(clean) and "already" not in text(evs)
    end = await approve(b, ib[0], thread="t9")
    blob = "".join(e.model_dump_json() for e in end) + str(b.seen.requests)
    assert "nothing was done again" in blob and "5.0" not in blob and "entry" not in blob


def test_the_database_itself_refuses_another_spelling(tmp_path):
    p = str(tmp_path / "b.db")
    OperationLedger(p).post("refund", "A-1001", 5.0, "k1")
    with pytest.raises(sqlite3.IntegrityError):
        Business(p).post("refund", "a-1001", 5.0, "k2")
