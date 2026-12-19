"""One trial in the lab environment, JSON on stdout. Used by the isolated Inspect AI environment (phase-08/inspect_task/lab_task.py).

  python phase-08/eval_worker.py --task T01 --framework langgraph --policy reference     (scripted, offline)
"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in ("phase-08/common", "phase-03/common", "phase-02/common", "phase-01/common", "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent"):
    sys.path.insert(0, os.path.join(ROOT, p))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ["LAB_NO_ENV_FILES"] = "1"  # the worker never reads env files or credentials: scripted only

from lab8 import dataset, runner  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--task", required=True)
ap.add_argument("--framework", required=True, choices=["langgraph", "pydantic_ai"])
ap.add_argument("--policy", required=True)
ap.add_argument("--trial", type=int, default=0)
a = ap.parse_args()
ds = dataset.load()
rec = runner.run_trial(dataset.by_id(ds)[a.task], ds, a.framework, exec_type="scripted", policy=a.policy, trial=a.trial, run_id="inspect-bridge")
rec["exec_type"] = "scripted"
sys.stdout.write("\n@@LAB_TRIAL@@" + json.dumps(rec, default=str) + "\n")
