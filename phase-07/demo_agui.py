"""Runnable AG-UI backend demo (offline, scripted model, in-process ASGI; no network, no API key, no frontend).

    uv run python phase-07/demo_agui.py [langgraph|pydantic-ai]

Shows, for one framework: the start stream and its approval interrupt, an ATTACK (the client edits the arguments: refused, nothing runs),
the legitimate approval, the resumed stream, a replay of the first run (no new effect), and the independent business ledger after each step.
A future frontend uses exactly these HTTP calls (docs/phase-07/PHASE_7_ARCHITECTURE.md, "Frontend contract").
"""
import json
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in ("tests/phase_07", "phase-07", "phase-07/common", "phase-03", "phase-03/common", "phase-02", "phase-02/common", "phase-01", "phase-01/common",
          "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent"):
    sys.path.insert(0, os.path.join(ROOT, p))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from p7_support import REFUND, TOKENS, Rig, body, entry  # noqa: E402  (scripted models + a real sqlite approval store and business ledger)
from starlette.testclient import TestClient  # noqa: E402

from lab7.http import TokenAuthenticator, build_app  # noqa: E402


def show(title, resp):
    print(f"\n--- {title}  [HTTP {resp.status_code}]")
    for block in resp.text.split("\n\n"):
        if block.startswith("data: "):
            e = json.loads(block[6:])
            extra = {k: e[k] for k in ("toolCallName", "delta", "content", "message", "code", "outcome") if k in e}
            print(f"  {e['type']:<18} {json.dumps(extra)[:150]}")


def main(fw):
    rig = Rig(fw, [("call", [REFUND]), ("text", "Refund issued.")])
    rig.svc.authenticate = TokenAuthenticator(TOKENS)
    c = TestClient(build_app({fw: rig.svc}))
    H = lambda t: {"authorization": f"Bearer {t}"}  # noqa: E731
    print(f"framework: {fw}   (bob = the user, alice = an authorized approver)")
    r = c.post(f"/{fw}/agent", content=body("thread-1", "run-1", "Refund order A-1001 for 5."), headers=H("tok-bob"))
    show("1. start run (user bob)", r)
    iid = json.loads(r.text.strip().split("\n\n")[-1][6:])["outcome"]["interrupts"][0]["id"]
    print("  ledger:", rig.ledger())
    r = c.post(f"/{fw}/agent", content=body("thread-1", "run-2", resume=[entry(iid, True, editedArgs={"order_id": "A-1001", "amount": 9000})]), headers=H("tok-alice"))
    show("2. ATTACK: approve with editedArgs amount=9000", r)
    print("  ledger:", rig.ledger())
    r = c.post(f"/{fw}/agent", content=body("thread-1", "run-3", resume=[entry(iid)], parent="run-1"), headers=H("tok-alice"))
    show("3. legitimate approval (approved:true only)", r)
    print("  ledger:", [row[1:4] for row in rig.ledger()])
    r = c.post(f"/{fw}/agent", content=body("thread-1", "run-4", resume=[entry(iid)]), headers=H("tok-alice"))
    show("4. REPLAY of the same approval", r)
    r = c.get(f"/{fw}/threads/thread-1/runs/run-1/events?after=0", headers=H("tok-bob"))
    show("5. reconnect: replay run-1 events", r)
    print("  ledger rows:", len(rig.ledger()), "(still one effect)")
    print("  public state:", c.get(f"/{fw}/threads/thread-1/state", headers=H("tok-bob")).json())


if __name__ == "__main__":
    for fw in (sys.argv[1:] or ["langgraph", "pydantic-ai"]):
        main(fw)
