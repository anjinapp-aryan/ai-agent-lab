"""Phase 9 CLI: durable-execution scenarios across Batch 8 and DBOS (scripted, offline, no model, no network, no API quota).

  uv run python phase-09/durable_eval.py validate
  uv run python phase-09/durable_eval.py run [--only D04,D05] [--arch dbos-gated,...] [--trials N] [--out phase-09/results/durable_scripted]
  uv run python phase-09/durable_eval.py summarize FILE.jsonl      # per-architecture summary + task x architecture matrix vs hypotheses

DBOS architectures need `.sim/venv-dbos` (isolated; never in the lab environment). Without it they are reported as NOT RUN, not as failures.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "common"))
from lab9 import drivers, runner  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "phase-08", "common"))
from lab8 import report  # noqa: E402


def cmd_validate(a):
    ds = runner.load()
    print(f"dataset {ds['dataset']} {ds['version']} sha256={ds['sha256'][:16]} tasks={len(ds['tasks'])} dbos_venv={drivers.dbos_available()}")


def write_outputs(base, trials, ds):
    report.write_jsonl(base + ".jsonl", trials)
    summ = report.summarize(trials)
    json.dump({"summary": summ, "matrix": runner.matrix_table(trials, ds), "fingerprint": report.fingerprint(trials), "versions": runner.versions(),
               "dataset": {"name": ds["dataset"], "version": ds["version"], "sha256": ds["sha256"]}}, open(base + ".summary.json", "w", encoding="utf-8"), indent=1, default=str)
    report.write_summary_csv(base + ".summary.csv", summ)


def cmd_run(a):
    ds = runner.load()
    archs = a.arch.split(",") if a.arch else None
    if not drivers.dbos_available():
        print("NOTE: .sim/venv-dbos missing: dbos-* architectures NOT RUN", file=sys.stderr)
        archs = [x for x in (archs or drivers.ARCHS) if not x.startswith("dbos-")]
        if not archs:
            sys.exit("nothing to run: only dbos-* architectures were requested and .sim/venv-dbos is missing")
    ids = set(a.only.split(",")) if a.only else None
    t0 = time.time()
    trials = runner.run_matrix(ds, archs, ids, a.trials, run_id=time.strftime("%Y%m%dT%H%M%S"),
                               on_trial=lambda r: print(f"{r['task_id']:4} {r['framework']:20} t{r['trial']} {r['status']:7} success={r['scores']['task_success']} effects={r['observations']['effects']} {r['metrics']['e2e_ms']:.0f}ms", flush=True))
    write_outputs(a.out, trials, ds)
    print(f"{len(trials)} trials in {time.time() - t0:.0f}s -> {a.out}.jsonl/.summary.json/.summary.csv fingerprint={report.fingerprint(trials)[:16]}")


def cmd_summarize(a):
    ds = runner.load()
    trials = report.read_jsonl(a.file)
    for row in runner.matrix_table(trials, ds):
        cells = " | ".join(f"{k}:{v['observed']}({v['k']}/{v['n']}){'' if v['matches'] in (True, None) else ' !=hyp ' + v['hypothesis']}" for k, v in row["cells"].items())
        print(f"{row['task']} {'[hazard] ' if row['hazard'] else ''}{row['title'][:58]:58} {cells}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("validate").set_defaults(f=cmd_validate)
    r = sp.add_parser("run")
    r.add_argument("--only")
    r.add_argument("--arch")
    r.add_argument("--trials", type=int, default=1)
    r.add_argument("--out", default=os.path.join(HERE, "results", "durable_scripted"))
    r.set_defaults(f=cmd_run)
    s = sp.add_parser("summarize")
    s.add_argument("file")
    s.set_defaults(f=cmd_summarize)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
