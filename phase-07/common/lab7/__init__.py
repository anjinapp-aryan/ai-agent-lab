"""Phase 7: AG-UI backend layer over the lab's two agents.

AG-UI transports interaction events (official `ag_ui` SDK types and encoder); the SERVER authorizes (Batch 8 `lab3.approvals`).
See docs/phase-07/PHASE_7_ARCHITECTURE.md.
"""
import os
import sys

_p = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "phase-11-1", "common"))
if _p not in sys.path:
    sys.path.append(_p)
import lab11_1  # noqa: E402,F401  (Phase 11.2: the service uses its action gate, outcomes and memory rules)
