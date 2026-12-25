"""Phase 11, Objective A. Needs the local embedding servers: uv run python phase-11/local_models.py up minilm,bge,nomic

  uv run python phase-11/embed_eval.py lab                     # lab-semantic dataset -> results/embeddings_lab.json
  uv run python phase-11/embed_eval.py locomo                  # external check, needs .sim/locomo/locomo10.json -> results/embeddings_locomo.json
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "common"))
from lab11 import RESULTS, ROOT, retrieval  # noqa: E402
import local_models  # noqa: E402

if __name__ == "__main__":
    down = [n for n in local_models.EMBED if not local_models.healthy(n)]
    if down:
        raise SystemExit(f"embedding servers not running: {down}. A real model must execute; nothing is substituted.")
    t = time.time()
    what = sys.argv[1] if len(sys.argv) > 1 else "lab"
    res = retrieval.evaluate(retrieval.load()) if what == "lab" else retrieval.locomo(os.path.join(ROOT, ".sim", "locomo", "locomo10.json"))
    p = os.path.join(RESULTS, f"embeddings_{what}.json")
    json.dump({"exec_type": "local-model", **res, "wall_s": round(time.time() - t, 1)}, open(p, "w", encoding="utf-8"), indent=1)
    print(p, f"{time.time() - t:.0f}s")
