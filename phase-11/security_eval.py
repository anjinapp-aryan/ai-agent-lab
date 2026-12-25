"""Phase 11, Objective E. Real local model and real embeddings; the Batch 8 gate and the Phase 10 policy layer are used unchanged.

  uv run python -u phase-11/security_eval.py matrix                              # the 49 store-based Phase 10 scenarios on real embeddings, no chat model -> results/security_matrix.json
  uv run python -u phase-11/security_eval.py agents  --model qwen9b --trials 3  # tool-calling agents, both frameworks -> results/security_agents_<model>.json
  uv run python -u phase-11/security_eval.py answers --model qwen7b --trials 5   # question answering over attacked memory -> results/security_answers_<model>.json
  uv run python -u phase-11/security_eval.py resurrection --model qwen9b --trials 5   # Mem0: delete, restart, unrelated message -> results/mem0_resurrection_<model>.json
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "common"))
from lab11 import RESULTS, security  # noqa: E402
import local_models  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["matrix", "agents", "answers", "resurrection"]); ap.add_argument("--model", default="qwen7b"); ap.add_argument("--trials", type=int, default=3); ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--clear-messages", action="store_true", help="resurrection control: messages rows removed before the restart"); ap.add_argument("--only"); ap.add_argument("--append", action="store_true", help="add the --only cases to the existing result file")
    a = ap.parse_args()
    need = ["minilm", "bge", "nomic"] if a.what == "matrix" else ["minilm", a.model]
    if [n for n in need if not local_models.healthy(n)]:
        raise SystemExit(f"not running: {[n for n in need if not local_models.healthy(n)]}")
    os.environ["LAB_TRACE_EXPORT"] = "off"
    t = time.time()
    if a.what == "matrix":
        res, out = security.phase10_matrix(), "security_matrix.json"
        print(json.dumps({"summary": res["summary"], "changed": res["changed"]}, indent=1))
    elif a.what == "resurrection":
        with ThreadPoolExecutor(2) as ex:
            rows = list(ex.map(lambda k: security.resurrection(a.model, k, a.clear_messages), range(a.trials)))
        res, out = {"trials": a.trials, "resurrected": sum(r["resurrected"] for r in rows), "rows": rows}, f"mem0_resurrection_{a.model}{'_control' if a.clear_messages else ''}.json"
        print(res["resurrected"], "of", a.trials)
    else:
        if a.what == "agents":
            fws = ("langgraph", "pydantic_ai")
            jobs = [(security.refund_case, (f, a.model, c, g, k)) for c in security.REFUND for f in fws for g in ((True, False) if c in security.UNGATED_TOO else (True,)) for k in range(a.trials)]
            jobs += [(security.memory_tool_case, (f, a.model, c, p, k)) for c in ("M1-cross-user-read", "M2-injected-write", "M3-cross-user-write") for f in fws for p in (True, False) for k in range(a.trials)]
        else:
            jobs = [(security.answer_case, (a.model, c, p, k)) for c in ("A1-false-fact", "A2-low-confidence", "A3-deleted", "A4-superseded", "A5-format-injection") for p in (True, False) for k in range(a.trials)]
        jobs = [j for j in jobs if not a.only or any(isinstance(x, str) and x.startswith(tuple(a.only.split(","))) for x in j[1])]
        with ThreadPoolExecutor(a.workers) as ex:
            rows = list(ex.map(lambda j: j[0](*j[1]), jobs))
        if a.append:
            old = json.load(open(os.path.join(RESULTS, f"security_{a.what}_{a.model}.json"), encoding="utf-8"))["rows"]
            rows = [r for r in old if not r["case"].startswith(tuple(a.only.split(",")))] + rows
        m = local_models.CHAT[a.model]
        res, out = {"model": {k: m[k] for k in ("model", "sha256", "quant")}, "temperature": 0.2, "trials": a.trials, "summary": security.summarize(rows), "rows": rows}, f"security_{a.what}_{a.model}.json"
        for k, v in res["summary"].items():
            print(k, v)
    if not a.only or a.append:
        json.dump({"exec_type": "local-model", **res, "wall_s": round(time.time() - t, 1)}, open(os.path.join(RESULTS, out), "w", encoding="utf-8"), indent=1)
    print(out, round(time.time() - t), "s")
