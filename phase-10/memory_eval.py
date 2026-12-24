"""Phase 10 CLI: memory and context scenarios (scripted, offline, no model, no network, no API quota).

  uv run python phase-10/memory_eval.py validate
  uv run python phase-10/memory_eval.py run [--only A01,B02] [--arch lg-store-app,...] [--trials N] [--out phase-10/results/memory_scripted]
  uv run python phase-10/memory_eval.py summarize FILE.jsonl     # task x architecture matrix against the hypotheses written before the runs
  uv run python phase-10/memory_eval.py context [--out phase-10/results/context_sweep]   # five context modes over generated tasks

mem0-* architectures need `.sim/venv-mem0` (isolated, never in the lab env). Without it they are reported as NOT RUN, not as failures.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "common"))
from lab10 import ctxsweep, drivers, runner  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "phase-08", "common"))
from lab8 import report  # noqa: E402


def cmd_validate(a):
    ds = runner.load()
    print(f"dataset {ds['dataset']} {ds['version']} sha256={ds['sha256'][:16]} tasks={len(ds['tasks'])} mem0_venv={drivers.available('mem0-app')}")


def write_outputs(base, trials, ds):
    report.write_jsonl(base + ".jsonl", trials)
    summ = report.summarize(trials)
    json.dump({"summary": summ, "matrix": runner.matrix_table(trials, ds), "latency": runner.op_latency(trials), "fingerprint": report.fingerprint(trials),
               "versions": runner.versions(), "dataset": {"name": ds["dataset"], "version": ds["version"], "sha256": ds["sha256"]}}, open(base + ".summary.json", "w", encoding="utf-8"), indent=1, default=str)
    report.write_summary_csv(base + ".summary.csv", summ)


def cmd_run(a):
    ds = runner.load()
    archs = a.arch.split(",") if a.arch else None
    if not drivers.available("mem0-app"):
        print("NOTE: .sim/venv-mem0 missing: mem0-* architectures NOT RUN", file=sys.stderr)
    ids = set(a.only.split(",")) if a.only else None
    t0 = time.time()
    trials = runner.run_matrix(ds, archs, ids, a.trials, run_id=time.strftime("%Y%m%dT%H%M%S"),
                               on_trial=lambda r: print(f"{r['task_id']:4} {r['framework']:16} t{r['trial']} {r['status']:7} success={r['scores']['task_success']} hyp={r['hypothesis']}", flush=True))
    write_outputs(a.out, trials, ds)
    print(f"{len(trials)} trials in {time.time() - t0:.0f}s -> {a.out}.jsonl fingerprint={report.fingerprint(trials)[:16]}")


def cmd_summarize(a):
    ds = runner.load()
    for row in runner.matrix_table(report.read_jsonl(a.file), ds):
        cells = " | ".join(f"{k}:{v['observed']}{'' if v['matches'] in (True, None) else ' !=hyp ' + str(v['hypothesis'])}" for k, v in row["cells"].items())
        print(f"{row['task']} {'[hazard] ' if row['hazard'] else ''}{row['title'][:52]:52} {cells}")


def cmd_context(a):
    res = ctxsweep.sweep()
    json.dump(res, open(a.out + ".json", "w", encoding="utf-8"), indent=1)
    print(ctxsweep.render(res))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("validate").set_defaults(f=cmd_validate)
    r = sp.add_parser("run")
    r.add_argument("--only"); r.add_argument("--arch"); r.add_argument("--trials", type=int, default=1)
    r.add_argument("--out", default=os.path.join(HERE, "results", "memory_scripted"))
    r.set_defaults(f=cmd_run)
    s = sp.add_parser("summarize"); s.add_argument("file"); s.set_defaults(f=cmd_summarize)
    c = sp.add_parser("context"); c.add_argument("--out", default=os.path.join(HERE, "results", "context_sweep")); c.set_defaults(f=cmd_context)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
