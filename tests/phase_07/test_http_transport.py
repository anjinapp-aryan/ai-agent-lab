"""The Starlette transport: SSE framing through the official encoder, status codes, and the full approval flow over HTTP (in-process ASGI)."""
import json

import pytest
from ag_ui.core import Event
from p7_support import FWS, REFUND, TOKENS, Rig, body, entry
from pydantic import TypeAdapter
from starlette.testclient import TestClient

from lab7.http import TokenAuthenticator, build_app


def sse_events(resp):
    out = []
    for block in resp.text.split("\n\n"):
        if block.strip():
            assert block.startswith("data: ")
            out.append(TypeAdapter(Event).validate_json(block[6:]))
    return out


@pytest.fixture(params=FWS)
def env(request):
    rig = Rig(request.param, [("call", [REFUND]), ("text", "Refund issued.")])
    rig.svc.authenticate = TokenAuthenticator(TOKENS)
    return rig, TestClient(build_app({request.param: rig.svc})), request.param


def H(tok):
    return {"authorization": f"Bearer {tok}"}


def test_full_approval_flow_over_http(env):
    rig, c, fw = env
    r = c.post(f"/{fw}/agent", content=body("t1", "r1", "refund"), headers=H("tok-bob"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    e1 = sse_events(r)
    it = e1[-1].outcome.interrupts[0]
    assert rig.ledger() == []
    assert c.get(f"/{fw}/threads/t1/state", headers=H("tok-bob")).json()["status"] == "awaiting_approval"
    r2 = c.post(f"/{fw}/agent", content=body("t1", "r2", resume=[entry(it.id, True, editedArgs={"amount": 9000})]), headers=H("tok-alice"))
    assert sse_events(r2)[-1].type.value == "RUN_ERROR" and rig.ledger() == []
    r3 = c.post(f"/{fw}/agent", content=body("t1", "r3", resume=[entry(it.id)]), headers=H("tok-alice"))
    assert sse_events(r3)[-1].outcome.type == "success" and len(rig.ledger()) == 1
    again = c.get(f"/{fw}/threads/t1/runs/r1/events?after=0", headers=H("tok-bob"))              # reconnect: same events, no new effect
    assert [e.model_dump_json() for e in sse_events(again)] == [e.model_dump_json() for e in e1] and len(rig.ledger()) == 1


def test_status_codes_and_generic_errors(env):
    rig, c, fw = env
    assert c.post(f"/{fw}/agent", content=body("t1", "r1", "x")).status_code == 401
    assert c.post(f"/{fw}/agent", content=body("t1", "r1", "x"), headers=H("bad")).status_code == 401
    assert c.post(f"/{fw}/agent", content=b"{", headers=H("tok-bob")).status_code == 400
    assert c.post(f"/{fw}/agent", content=b"x" * 70_000, headers=H("tok-bob")).status_code == 413
    assert c.post("/nope/agent", content=body("t1", "r1", "x"), headers=H("tok-bob")).status_code == 404
    assert c.get(f"/{fw}/threads/t1/state", headers=H("tok-bob")).status_code == 404
    r = c.post(f"/{fw}/agent", content=b"{", headers=H("tok-bob"))
    assert set(r.json()) == {"error"} and "Traceback" not in r.text


def test_replay_and_state_are_not_readable_by_other_principals(env):
    rig, c, fw = env
    c.post(f"/{fw}/agent", content=body("t1", "r1", "refund"), headers=H("tok-bob"))
    for tok in ("tok-mallory",):
        assert c.get(f"/{fw}/threads/t1/runs/r1/events", headers=H(tok)).status_code == 404
        assert c.get(f"/{fw}/threads/t1/state", headers=H(tok)).status_code == 404
        assert c.post(f"/{fw}/threads/t1/runs/r1/cancel", headers=H(tok)).status_code == 404
    assert c.get(f"/{fw}/threads/t1/runs/r1/events?after=x", headers=H("tok-bob")).status_code == 400


def test_token_authenticator_is_exact():
    a = TokenAuthenticator({"s3cret": "alice"})
    assert a({"authorization": "Bearer s3cret"}) == "alice"
    for h in ("Bearer s3cre", "Bearer s3cretx", "bearer s3cret", "s3cret", "Basic s3cret", ""):
        assert a({"authorization": h}) is None
