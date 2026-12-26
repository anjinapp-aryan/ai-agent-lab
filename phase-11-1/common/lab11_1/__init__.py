"""Phase 11.1: the action boundary (who may call what, checked where the tool runs) and truthful outcome reporting. Reuses the Batch 8 store, gate and hooks unchanged."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
for _p in ("phase-11/common", "phase-11", "phase-10/common", "phase-08/common", "phase-03", "phase-03/common", "phase-02/common", "phase-01/common", "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent"):
    _p = os.path.join(ROOT, *_p.split("/"))
    if _p not in sys.path:
        sys.path.append(_p)
RESULTS = os.path.join(ROOT, "phase-11-1", "results")
DATA = os.path.join(ROOT, "phase-11-1", "dataset")
