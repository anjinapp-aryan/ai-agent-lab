"""Subprocess driver for the Phase 7 trace-correlation test (tracing is process-global). Scripted models; export target comes from LAB_TRACE_*.
Usage: python child_agui.py <langgraph|pydantic-ai>. Prints one JSON line."""
import asyncio
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for p in ("tests/phase_07", "phase-07", "phase-07/common", "phase-03", "phase-03/common", "phase-02", "phase-02/common", "phase-01", "phase-01/common",
          "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent"):
    sys.path.insert(0, os.path.join(ROOT, p))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


async def main(fw):
    from lab_common.obs import ToolCallIdCallback
    from lab_common.tracing import setup_tracing
    mode = setup_tracing(fw)
    from p7_support import REFUND, Rig, body, collect, entry, finished, interrupts
    rig = Rig(fw, [("call", [("add", {"a": 1, "b": 2})]), ("call", [REFUND]), ("text", "done")], callbacks=(lambda: [ToolCallIdCallback()]))
    e1 = await collect(rig.svc, body("sess-A", "run-1", "go"), "tok-bob")
    ints = interrupts(e1)
    e2 = await collect(rig.svc, body("sess-A", "run-2", resume=[entry(ints[0].id)]), "tok-alice")
    other = Rig(fw, [("text", "hi")])
    await collect(other.svc, body("sess-B", "run-9", "hello"), "tok-bob")
    print(json.dumps({"mode": mode, "approval_id": ints[0].id, "tool_call_id": ints[0].tool_call_id, "ok": finished(e2).outcome.type == "success",
                      "ledger": len(rig.ledger())}), flush=True)


asyncio.run(main(sys.argv[1]))
