# Reproducibility and Regression Guide

All commands from the repository root, Python 3.12, `uv sync` done.

## Offline (no credentials, no network)

```
uv run python phase-08/eval.py validate
uv run python phase-08/eval.py scripted --out phase-08/results --name scripted      # 84 trials: 42 scripts x 2 frameworks
uv run python phase-08/eval.py summarize phase-08/results/scripted.jsonl
uv run pytest tests/phase_08 -q                                                       # 61 offline tests (+1 live, skipped)
```

Isolated Inspect AI (optional): `uv venv .sim/venv-inspect --python 3.12` then `uv pip install --python .sim/venv-inspect/Scripts/python.exe inspect-ai` (0.3.298 used), then
`.sim/venv-inspect/Scripts/inspect.exe eval phase-08/inspect_task/lab_task.py -T framework=langgraph --model mockllm/model --log-dir phase-08/results/inspect`.

## Live (explicit opt-in, uses provider quota)

```
LAB_EVAL_LIVE=1 PYTHONIOENCODING=utf-8 uv run python -u phase-08/eval.py live --provider groq --yes-live --trials 3 --tag live_core
uv run pytest tests --run-live -m live          # includes the Phase 8 live smoke test
```

Check statuses first: `LAB_EVAL_LIVE=1 uv run python phase-08/eval.py providers --probe`.

## What a record pins

Dataset name/version/sha256; framework and its installed version; exec type; provider, exact model ID, parameters (temperature 0, step cap 8, Pydantic AI reasoning mode); system prompt hash; tool names; git commit and dirty flag; trial index; the list of request transformations; tokens, cost, latency, attempts. The summary JSON adds a **fingerprint**: a sha256 over the timing-free part of every record.

## Reproducibility guarantee

Scripted runs are deterministic: two runs give the same fingerprint (tested), so any change in the fingerprint is a behavior change in a framework, the scorer, the dataset or the environment. Live runs are not deterministic (temperature 0 does not make providers deterministic); repeat trials and read intervals.

## Regression check

```
uv run python phase-08/eval.py compare BASE.jsonl CAND.jsonl     # exit 1 when a task regressed
```

Refuses to compare different dataset hashes or execution types. Scripted: any task success change is reported (`regression` or `improvement`). Sampled: only when the Wilson intervals of baseline and candidate separate. Missing tasks are listed, not ignored. Typical use: run `scripted` before and after a framework upgrade or a scorer change, then `compare`.

## Security suites reused as regression gates

`uv run python phase-08/security_eval.py [--batch8]` runs Phase 7 approval attacks and Batch 9 AgentDojo (and with `--batch8`, Batch 8) and writes per-test outcomes to `phase-08/results/security_reuse.json`.

## Housekeeping

Result files are in `phase-08/results/` (git status shows them as new files; nothing is committed by this phase). Never delete earlier phases' results. New dataset hashes need a new baseline.
