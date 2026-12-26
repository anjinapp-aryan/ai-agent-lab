"""Phase 11.2: one business effect per business operation. The Phase 7 service integration itself lives in phase-07/common/lab7."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
_p = os.path.join(ROOT, "phase-11-1", "common")
if _p not in sys.path:
    sys.path.append(_p)
import lab11_1  # noqa: E402,F401  (bootstraps the paths of the phases it reuses)
