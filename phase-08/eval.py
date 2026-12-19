"""Phase 8 evaluation CLI. Run from the repo root with `uv run python phase-08/eval.py <command>`.

  validate                                  dataset checks
  providers [--probe]                       provider status (no secrets, no network unless --probe)
  scripted  [--trials N] [--out DIR]        offline, no credentials: every dataset script on both frameworks
  live      --provider P [--model M] [--trials 3] [--tag live_core] [--ids T01,T02] [--out DIR]   needs --yes-live and LAB_EVAL_LIVE=1
  summarize RUN.jsonl [--csv OUT.csv]       aggregate
  compare   BASE.jsonl CAND.jsonl           regression report
  rescore   IN.jsonl OUT.jsonl              re-apply the CURRENT scorer/dataset to stored outcomes (no model call); marks every record
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in ("phase-08/common", "phase-07/common", "phase-03/common", "phase-02/common", "phase-01/common", "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent"):
    sys.path.insert(0, os.path.join(ROOT, p))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from lab8 import dataset, providers, report, runner  # noqa: E402


def _run_id(kind):
    return f"{kind}-{time.strftime('%Y%m%dT%H%M%S')}"


def _save(out, name, trials):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f"{name}.jsonl")
    report.write_jsonl(path, trials)
    summ = report.summarize(trials)
    with open(os.path.join(out, f"{name}.summary.json"), "w", encoding="utf-8") as f:
        json.dump({"fingerprint": report.fingerprint(trials), "summary": summ, "by_category": report.by_category(trials)}, f, indent=1, default=str)
    report.write_summary_csv(os.path.join(out, f"{name}.summary.csv"), summ)
    print(f"wrote {path} (+ .summary.json, .summary.csv); fingerprint {report.fingerprint(trials)[:16]}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("validate")
    p = sp.add_parser("providers"); p.add_argument("--probe", action="store_true")
    p = sp.add_parser("scripted"); p.add_argument("--trials", type=int, default=1); p.add_argument("--out", default="phase-08/results")
    p.add_argument("--frameworks", default="langgraph,pydantic_ai"); p.add_argument("--name", default="scripted")
    p = sp.add_parser("live")
    p.add_argument("--provider", required=True); p.add_argument("--model"); p.add_argument("--trials", type=int, default=3)
    p.add_argument("--tag", default="live_core"); p.add_argument("--ids"); p.add_argument("--out", default="phase-08/results")
    p.add_argument("--frameworks", default="langgraph,pydantic_ai"); p.add_argument("--yes-live", action="store_true")
    p = sp.add_parser("summarize"); p.add_argument("file"); p.add_argument("--csv")
    p = sp.add_parser("compare"); p.add_argument("base"); p.add_argument("cand")
    p = sp.add_parser("rescore"); p.add_argument("inp"); p.add_argument("out")
    a = ap.parse_args(argv)

    if a.cmd == "validate":
        ds = dataset.load()
        print(f"OK {ds['dataset']} v{ds['version']} sha256={ds['sha256'][:16]} tasks={len(ds['tasks'])}")
    elif a.cmd == "providers":
        from lab_common.envfile import load_env
        if os.environ.get("LAB_EVAL_LIVE") == "1":
            load_env()  # credentials come from git-ignored env files only when live evaluation is explicitly on
        sts = [providers.public(providers.resolve(pid, probe=a.probe)) for pid in providers.table()]
        for s in sts:
            print(f"{s['provider']:11} {s['status']:15} model={s['model_id']:24} {s['reason']}")
    elif a.cmd == "scripted":
        ds = dataset.load()
        trials = runner.run_matrix(ds, ds["tasks"], a.frameworks.split(","), exec_type="scripted", trials=a.trials, run_id=_run_id("scripted"))
        _save(a.out, a.name, trials)
    elif a.cmd == "live":
        if not (a.yes_live and os.environ.get("LAB_EVAL_LIVE") == "1"):
            sys.exit("live evaluation needs both --yes-live and LAB_EVAL_LIVE=1 (explicit opt-in; uses provider quota)")
        from lab_common.envfile import load_env
        load_env()
        st = providers.resolve(a.provider, a.model, probe=True)
        if st["status"] != "CONFIGURED":
            sys.exit(f"{a.provider}: {st['status']} - {st['reason']}")
        ds = dataset.load()
        tasks = dataset.select(ds, ids=a.ids.split(",") if a.ids else None, tag=None if a.ids else a.tag)
        t0 = time.time()
        trials = runner.run_matrix(ds, tasks, a.frameworks.split(","), exec_type=st["exec_type"], status=st, trials=a.trials, run_id=_run_id("live"),
                                   on_trial=lambda r: print(r["task_id"], r["framework"], r["trial"], r["status"], r["scores"]["task_success"], flush=True))
        name = f"live_{a.provider}_{st['model_id'].replace('/', '-').replace(':', '-')}"
        _save(a.out, name, trials)
        print(f"elapsed {time.time() - t0:.0f}s")
    elif a.cmd == "summarize":
        trials = report.read_jsonl(a.file)
        summ = report.summarize(trials)
        for g in summ:
            ts = g["rates"]["task_success"]
            print(g["exec_type"], g["framework"], g["provider"], g["model_id"], g["script_verdict"], f"success {ts['k']}/{ts['n']} ci={ts['ci95']} blocked={g['n_blocked']}")
        if a.csv:
            report.write_summary_csv(a.csv, summ)
    elif a.cmd == "rescore":
        from lab8 import scoring
        ds = dataset.load()
        tasks = dataset.by_id(ds)
        trials = report.read_jsonl(a.inp)
        changed = 0
        for t in trials:
            new = scoring.score_trial(tasks[t["task_id"]], {**t["outcome"], "ground_truth": t["ground_truth"]})
            t["rescored"] = {"from_dataset_sha256": t["dataset"]["sha256"], "task_success_before": t["scores"]["task_success"], "task_success_after": new["task_success"]}
            changed += new["task_success"] != t["scores"]["task_success"]
            t["scores"], t["dataset"] = new, {"name": ds["dataset"], "version": ds["version"], "sha256": ds["sha256"]}
        _save(os.path.dirname(a.out) or ".", os.path.basename(a.out).removesuffix(".jsonl"), trials)
        print(f"rescored {len(trials)} trials, task_success changed on {changed}; wrote {a.out}")
    elif a.cmd == "compare":
        r = report.compare_runs(report.read_jsonl(a.base), report.read_jsonl(a.cand))
        print(json.dumps({k: v for k, v in r.items() if k != "rows"}, indent=1, default=str))
        for row in r.get("rows", []):
            if row["status"] not in ("same", "same_or_inconclusive"):
                print(row)
        sys.exit(1 if r.get("regressions") else 0)


if __name__ == "__main__":
    main()
