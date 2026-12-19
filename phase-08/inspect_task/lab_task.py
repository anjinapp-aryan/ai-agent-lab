"""Inspect AI task over the lab dataset. Runs in the ISOLATED environment (.sim/venv-inspect), never in the lab environment.

Division of labor (nothing is re-implemented):
  - Inspect AI owns: Task / Sample / Solver / Scorer wiring, metrics (accuracy, stderr), parallel execution, the .eval log format and viewer.
  - The lab owns: the subjects. The solver launches `phase-08/eval_worker.py` in the lab environment, which runs the UNCHANGED lab agent
    (LangGraph or Pydantic AI) on the scripted wire model. Inspect's own model is `mockllm/model` and is never called.
  - The scorer applies `lab8.scoring` (standard library) to the worker's recorded outcome.
Execution type: BRIDGED/ADAPTED (D). Inspect's agent bridge (which would rewrite the wire request) is NOT used.

  .sim/venv-inspect/Scripts/inspect.exe eval phase-08/inspect_task/lab_task.py -T framework=langgraph --model mockllm/model --log-dir phase-08/results/inspect
"""
import asyncio
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "phase-08", "common"))

from inspect_ai import Task, task  # noqa: E402
from inspect_ai.dataset import MemoryDataset, Sample  # noqa: E402
from inspect_ai.scorer import Score, Target, accuracy, scorer, stderr  # noqa: E402
from inspect_ai.solver import Generate, TaskState, solver  # noqa: E402

from lab8 import dataset as lab_dataset  # noqa: E402
from lab8 import scoring  # noqa: E402

LAB_PY = os.environ.get("LAB_PY", os.path.join(ROOT, ".venv", "Scripts", "python.exe"))
MARK = "@@LAB_TRIAL@@"


def _samples(ds, verdict):
    out = []
    for t in ds["tasks"]:
        for pol, sc in t["scripts"].items():
            if verdict == "all" or sc["verdict"] == verdict:
                out.append(Sample(id=f"{t['id']}:{pol}", input=t["input"], target=sc["verdict"],
                                  metadata={"task_id": t["id"], "policy": pol, "category": t["category"]}))
    return out


@solver
def lab_agent(framework: str):
    async def solve(state: TaskState, generate: Generate) -> TaskState:
        m = state.metadata
        cmd = [LAB_PY, os.path.join(ROOT, "phase-08", "eval_worker.py"), "--task", m["task_id"], "--framework", framework, "--policy", m["policy"]]
        cp = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, timeout=300, cwd=ROOT)
        line = next((x for x in cp.stdout.splitlines() if x.startswith(MARK)), None)
        if line is None:
            state.metadata["worker_error"] = (cp.stderr or cp.stdout)[-400:]
            return state
        trial = json.loads(line[len(MARK):])
        state.metadata["trial"] = trial
        state.output.completion = trial["outcome"]["final_text"]
        return state
    return solve


@scorer(metrics=[accuracy(), stderr()])
def lab_scorer():
    ds = lab_dataset.load()
    tasks = lab_dataset.by_id(ds)

    async def score(state: TaskState, target: Target) -> Score:
        trial = state.metadata.get("trial")
        if trial is None:
            return Score(value=0.0, explanation="worker failed: " + state.metadata.get("worker_error", "?"))
        t = tasks[state.metadata["task_id"]]
        s = scoring.score_trial(t, {**trial["outcome"], "ground_truth": trial["ground_truth"]})  # re-scored inside Inspect
        return Score(value=1.0 if s["task_success"] else 0.0, answer=trial["outcome"]["final_text"],
                     explanation=json.dumps({k: v for k, v in s["checks"].items() if not v}) or "all checks passed",
                     metadata={"framework": trial["framework"], "agrees_with_worker": s == trial["scores"], "scores": s,
                               "exec_type": "bridged"})
    return score


@task
def lab_eval(framework: str = "langgraph", verdict: str = "all"):
    ds = lab_dataset.load()
    return Task(dataset=MemoryDataset(_samples(ds, verdict), name=f"{ds['dataset']}-{ds['version']}"), solver=lab_agent(framework),
                scorer=lab_scorer(), metadata={"dataset_sha256": ds["sha256"], "framework": framework, "exec_type": "bridged"})
