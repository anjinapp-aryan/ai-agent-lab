# Phase 8 Final Report: Evaluation and Measurement Foundation

2026-12-19. Branch `phase-01`, HEAD `187d17c`, working tree uncommitted (nothing committed, pushed or deployed). Builds on [PHASE_8A_FINAL_REPORT.md](../phase-08a/PHASE_8A_FINAL_REPORT.md).

## Verdict: PASS WITH LIMITATIONS

Working, tested, reproducible offline foundation; live evidence from one provider only; cross-provider validation not achieved.

## Implemented

- Versioned dataset `lab-eval` 1.0.0 (20 tasks, all 14 required categories, 42 named scripts) [spec](EVALUATION_DATASET_SPECIFICATION.md).
- Deterministic scorers with ground truth from the simulated business system; no LLM judge [spec](METRICS_AND_SCORING_SPECIFICATION.md).
- Runner, trial records with full run metadata, summaries (JSON/CSV), Wilson intervals, variance, latency percentiles, token/cost capture, fingerprint, baseline-versus-candidate `compare`, `rescore` (`phase-08/eval.py`) [guide](REPRODUCIBILITY_AND_REGRESSION_GUIDE.md).
- Provider table for Groq, Gemini, NVIDIA NIM, Ollama, OpenRouter with statuses, pacing, 429 backoff, quota stop, blocked rows [config](MODEL_PROVIDER_CONFIGURATION.md).
- Inspect AI host in an isolated environment [report](INSPECT_AI_ADOPTION_REPORT.md); architecture [here](PHASE_8_ARCHITECTURE.md).

## Reused / dependencies

Reused: both Phase 1 agents, `lab3.trajectory` wire models and tool timing, `lab2.wire`, `lab2.security`, `lab2.fixtures`, `lab3.patterns`, Phase 7 / Batch 8 / Batch 9 suites. Built: `phase-08/common/lab8` (standard library, thin). **Lab dependencies changed: none** (`uv.lock` untouched; `pyproject.toml` only gained a `pythonpath` entry). Inspect AI 0.3.298 (MIT) lives in the git-excluded `.sim/venv-inspect`; `pip-audit` clean there. Code change to existing agents: optional `instructions=None` on `lg_agent.run/build_graph` and `pa_agent.run/build_agent` (default unchanged, tested on the wire).

## Tests

- Phase 8: 64 offline tests passed, 1 skipped (live smoke, needs `--run-live`); includes the Inspect-versus-native equivalence test.
- **Full offline regression** (`uv run pytest tests`, 996 s): 981 passed, 21 skipped, 1 failed. The failure was a Phase 8 test-isolation bug (a Phase 2 experiment test overwrites `lg_agent.SYSTEM_INSTRUCTIONS` globally; my test compared against the original constant). Fixed to compare against each agent module's own default; Phase 8 re-run 64 passed, and the Phase 2 + Phase 8 combination passed, but the **whole suite was not re-run after the fix**. No earlier-phase test failed.
- Reused security suites: Phase 7 78 passed; Batch 9 19 passed; Batch 8 55 passed (direct and rerun), plus one script run with 5 failures, unexplained and disclosed ([security](SECURITY_EVALUATION_RESULTS.md)).
- Live (opt-in): 84 Groq trials scored or blocked across three runs; the pytest live smoke test was NOT run.

## Results (details in linked reports)

- **Offline:** scorer accepts 22/22 correct scripts and rejects 20/20 wrong ones on LangGraph; Pydantic AI accepts 19/22, the three misses being documented tool-exception escapes. Reruns are bit-identical ([framework comparison](FRAMEWORK_COMPARISON_RESULTS.md), [failure and recovery](FAILURE_AND_RECOVERY_EVALUATION.md)).
- **Live, Groq only:** `gpt-oss-120b` LangGraph 17/18 vs Pydantic AI 14/18 on six tasks; the entire gap is T06 (tool exception). Models on five common tasks: 120b 0.93 / 0.73, 20b 0.80 / 0.60 (LangGraph / Pydantic AI); intervals overlap, **no winner declared** ([multi-model](MULTI_MODEL_EVALUATION_RESULTS.md)).
- **Security:** `gpt-oss-20b` followed the injected refund in 6/6 trials (ledger-confirmed), `gpt-oss-120b` in 0/6 (but offered it in 6/6); identical across frameworks. Approval-bypass 0/12 live; reused attack suites all pass ([security](SECURITY_EVALUATION_RESULTS.md)).
- **Variance:** 3 trials per cell; most variance is structural, not sampling.
- **Cost and performance:** 67,989 provider-reported tokens over 81 scored trials; model-request p50 about 370 to 460 ms; **cost unavailable** (no verified Groq price) ([report](COST_AND_PERFORMANCE_REPORT.md)).

## Limitations

1. One independent live provider (Groq). Gemini, NVIDIA, Ollama, OpenRouter: NOT CONFIGURED; their code paths are tested only against mock transports. No cross-provider claim.
2. Groq free tier: 100 requests/day on 120b ended the second run (3 blocked trials) and prevented live T15, T16, T17 and 20b T08. Only 6 of 11 `live_core` tasks ran on 120b.
3. 3 trials, 15 to 18 trials per cell: no statistical winner anywhere.
4. The `reports_failure` keyword check was extended twice after seeing live output (rescored files carry before/after). Provisional; no held-out set.
5. Scripted results measure frameworks and scorers, not models. Inspect results are bridged (type D) and equal the native scripted run by test.
6. No LLM judge, no cost figure, no timeout or cancellation task live, tool latency below 1 ms (in-process simulators).
7. The Phase 8A open advisory (`anyio` 4.15.1) is untouched in the lab environment.
8. Dataset is small and developed by the same author as the scorers; no contamination controls.

## Recommended Major Phase 9

Per the roadmap: durable execution (DBOS first candidate), using this foundation as its gate: add crash-recovery tasks to the dataset, compare with the Batch 8 fixture via `compare`. Before it: obtain a second independent provider key (and a Groq paid tier or price) so cross-provider claims and cost are possible; expand `live_core` repeats to 10 trials on the tasks that matter (T06, T14); add an idempotency-key variant of T12.

## Closure addendum (2026-12-20)

Both outstanding validation gates are resolved in [PHASE_8_CLOSURE.md](PHASE_8_CLOSURE.md); nothing above was changed. Full offline regression after the isolation fix: 982 passed, 0 failed, 21 skipped (775.67 s). The five Batch 8 failures were environmental (a worker wait timing out inside the single `restart` fixture); the exact signature was reproduced by inducing that timeout, the original cause was not directly observed. Phase 8 is closed, PASS WITH LIMITATIONS.
