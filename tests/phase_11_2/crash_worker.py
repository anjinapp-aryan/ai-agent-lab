"""Runs an approved refund through the AG-UI service and dies hard (os._exit 86) before or after the business commit."""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
for p in ("phase-07/common", "phase-03", "phase-03/common", "phase-02", "phase-02/common", "phase-01", "phase-01/common", "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent"):
    sys.path.insert(0, os.path.join(ROOT, *p.split("/")))


async def main(fw, d, point):
    from p112_support import Rig112, approve, start_to_pause
    rig = Rig112(fw, d=d, **{point: lambda: os._exit(86)})
    _, ints = await start_to_pause(rig)
    print(json.dumps({"approval_id": ints[0].id}), flush=True)
    await approve(rig, ints[0])

if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:4]))
