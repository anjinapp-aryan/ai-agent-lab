---
name: run-ai-agent-lab
description: Run, smoke-test, and drive the ai-agent-lab Python repo (LangGraph + Pydantic AI agents, experiments, traces) offline without a model key. Use when asked to run, start, test, or verify a change in the real agents.
---

# run-ai-agent-lab

Python 3.12 CLI/library lab, no GUI or server. Paths are relative to repo root. Driven by `driver.py` (offline, no API key) plus the lab's own entry scripts.

## Prerequisites
```
uv sync
```
(uv 0.12, Python 3.12 on Windows 11. Verified.)

## Run (agent path)
```
uv run python .claude/skills/run-ai-agent-lab/driver.py quick   # ~15 s, 4 entry points, PASS/FAIL lines
uv run python .claude/skills/run-ai-agent-lab/driver.py full    # + pytest tests -m "not live" (~11 min; for current counts see `docs/phase-05/PHASE_5_FINAL_REPORT.md`)
```
Individual entry points (all verified, no key):
```
uv run python phase-01/trace_demo.py langgraph seq        # span tree, ends "traces: 1 spans: 14"
uv run python phase-01/trace_demo.py pydantic-ai badargs  # tool ERROR span
uv run python phase-01/experiments.py parallel-offline    # PARALLEL / SEQUENTIAL verdicts
uv run python phase-02/exp_batch1.py                      # scripted/wire experiments -> phase-02/results/batch1.json
uv run pytest tests/phase_01/test_pydantic_ai_agent.py::test_unknown_tool_name_fed_back_not_crash
```

## Live path (uses real API quota)
Needs `MODEL_PROVIDER`/`MODEL_NAME`/`API_KEY` in `.env.local`. `uv run python phase-01/run_eval.py --only=langgraph --trace`. Not exercised in this skill; plain `pytest tests` also runs live tests when a key exists, so use `-m "not live"` to stay offline. (Superseded in Phase 5: plain `pytest` is offline; live tests need `--run-live`.)

## Gotchas
- Set `PYTHONIOENCODING=utf-8` (driver does) or Windows cp1252 breaks on model-reply characters.
- Set `PYDANTIC_AI_NO_BANNER=1` to silence the banner.
- `phase-*` dirs are hyphenated, not packages; imports work via `pyproject.toml` pythonpath and a `sys.path` bootstrap in scripts. Run from repo root.
- Offline tests use scripted models: they prove framework mechanics, not model behavior.
- Do not start the next roadmap phase/batch unprompted (see CLAUDE.md).

## Troubleshooting
None hit; every step passed first run on this machine.
