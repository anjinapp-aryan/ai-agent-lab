"""Phase 11, Objectives B and C with a real local model. Needs: uv run python phase-11/local_models.py up minilm,qwen7b   (or qwen9b)

  uv run python -u phase-11/model_eval.py extract [--model qwen7b] [--trials 3] [--only X01,U07] [--systems lab-free,lab-vocab,mem0]
  uv run python -u phase-11/model_eval.py context [--model qwen7b] [--trials 3]
  uv run python -u phase-11/model_eval.py summarize FILE.json
  uv run python -u phase-11/model_eval.py rescore FILE.json      # apply the current labels to stored extraction memories or answers, no model call

Exec type is `local-model`. Raw replies are kept. No live provider is contacted and there are no retries.
"""
import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "common"))
from lab11 import DATA, RESULTS, contexts, extraction  # noqa: E402
import local_models  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["extract", "context", "summarize", "rescore"]); ap.add_argument("file", nargs="?")
    ap.add_argument("--model", default="qwen7b"); ap.add_argument("--trials", type=int, default=3); ap.add_argument("--only"); ap.add_argument("--systems")
    ap.add_argument("--workers", type=int, default=4); ap.add_argument("--out")
    a = ap.parse_args()
    mod = {"extract": extraction, "context": contexts}.get(a.what)
    if a.what == "summarize":
        d = json.load(open(a.file, encoding="utf-8"))
        print(json.dumps({"extract": extraction, "context": contexts}[d["what"]].summarize(d["rows"]), indent=1)); return
    if a.what == "rescore":
        raw = open(os.path.join(DATA, "lab_model_memory_v1.json"), "rb").read()
        ds, d = json.loads(raw), json.load(open(a.file, encoding="utf-8"))
        cases, qs, n = {c["id"]: c for c in ds["extraction"]}, {q["id"]: q for p in ds["personas"] for q in p["questions"]}, 0
        for r in d["rows"]:
            before = json.dumps([r.get("score"), r.get("verdict")])
            if r.get("case") in cases and not r["error"]:
                r["score"] = extraction.score_case(cases[r["case"]], r["memories"])
                if "score_before_policy" in r:
                    r["score_before_policy"] = extraction.score_case(cases[r["case"]], [f["text"] for x in r["log"] for f in x["facts"]])
            elif "verdict" in r and not r["error"]:
                r["verdict"] = contexts.judge(qs[r["q"]], r["answer"])
            n += json.dumps([r.get("score"), r.get("verdict")]) != before
        d["run_dataset"] = d.get("run_dataset") or d["dataset"]
        d["dataset"] = {"name": ds["dataset"], "version": ds["version"], "sha256": hashlib.sha256(raw).hexdigest()}
        d["summary"] = {"extract": extraction, "context": contexts}[d["what"]].summarize(d["rows"])
        json.dump(d, open(a.file, "w", encoding="utf-8"), indent=1)
        print(a.file, n, "rows changed"); return
    for n in ("minilm", a.model):
        if not local_models.healthy(n):
            raise SystemExit(f"{n} is not running: a real model must execute, nothing is substituted")
    raw = open(os.path.join(DATA, "lab_model_memory_v1.json"), "rb").read()
    ds, t0 = json.loads(raw), time.time()
    only = set(a.only.split(",")) if a.only else None
    if a.what == "extract":
        systems = a.systems.split(",") if a.systems else ["lab-free", "lab-vocab", "mem0"]
        jobs = [(s, c, a.model, k) for s in systems for c in ds["extraction"] + ds["updates"] if not only or c["id"] in only for k in range(a.trials)]
        with ThreadPoolExecutor(a.workers) as ex:
            rows = list(ex.map(lambda j: extraction.run(*j), jobs))
        extra = {}
    else:
        rows, extra = contexts.evaluate(ds["personas"], a.model, a.trials, a.workers, a.systems.split(",") if a.systems else None)
    out = a.out or os.path.join(RESULTS, f"{a.what}_{a.model}.json")
    m = local_models.CHAT[a.model]
    json.dump({"what": a.what, "exec_type": "local-model", "dataset": {"name": ds["dataset"], "version": ds["version"], "sha256": hashlib.sha256(raw).hexdigest()},
               "model": {k: m[k] for k in ("model", "sha256", "quant", "ctx")}, "temperature": 0.2, "trials": a.trials, "workers": a.workers, "wall_s": round(time.time() - t0, 1), "summary": mod.summarize(rows), **extra, "rows": rows},
              open(out, "w", encoding="utf-8"), indent=1)
    print(json.dumps(mod.summarize(rows), indent=1)); print(out, len(rows), "trials", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
