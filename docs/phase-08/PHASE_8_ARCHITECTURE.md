# Phase 8 Architecture: Evaluation and Measurement Foundation

Built on [PHASE_8A_FINAL_REPORT.md](../phase-08a/PHASE_8A_FINAL_REPORT.md). Reuse rule: REUSE, ADAPT, COMPOSE, then BUILD. Nothing in this phase is a BUILD of an evaluation engine, tracing system, agent loop or provider client.

## Shape

```
dataset (JSON, versioned, sha256)  ->  runner  ->  trial records (JSONL)  ->  report (summary JSON/CSV, compare)
                                          |                 ^
                    existing agents (lg_agent / pa_agent)   scoring (deterministic, ground truth from the business system)
                    existing wire models (lab3.trajectory)
                    existing mock transport (lab2.wire) or the real provider
Inspect AI (isolated venv): Task/Sample/Solver/Scorer/metrics/log viewer  --subprocess-->  eval_worker.py (lab env)
```

| Piece | Where | Origin |
|---|---|---|
| Subjects | `lg_agent.run`, `pa_agent.run` | Phase 1, unchanged except an optional `instructions=None` argument (default off, tests prove the default is unchanged) |
| Model clients, wire hooks, tool timing, usage | `lab3.trajectory` (`lg_model`, `pa_model`, `traced`, `Trajectory`) | REUSED (Phase 3) |
| Scripted provider | `lab2.wire.transport` (real provider clients on `httpx.MockTransport`) | REUSED (Phase 2) |
| Task environments and ground truth | `lab2.security` (order store, authorization, injection payloads), `lab2.fixtures` (`Orders`, `make_flaky`), `lab_common.tools` | REUSED |
| No-progress label | `lab3.patterns.classify` | REUSED (Phase 3, offline only) |
| Security mechanisms | Phase 7 approval attacks, Batch 8 store, Batch 9 AgentDojo | REUSED by running their tests ([security_eval.py](../../phase-08/security_eval.py)) |
| Evaluation task/solver/scorer hosting, accuracy and stderr, `.eval` logs | Inspect AI 0.3.298 | ADAPTED, isolated ([INSPECT_AI_ADOPTION_REPORT.md](INSPECT_AI_ADOPTION_REPORT.md)) |
| Dataset, scoring, statistics, providers table, report/compare | `phase-08/common/lab8/` (standard library only, about 600 lines) | BUILT. Justification: Inspect has no notion of the lab's ground-truth-from-business-system scoring, trial records with framework/provider metadata, or an incompatible-run refusal; the pieces are thin and contain no engine. |

## Modules (`phase-08/common/lab8/`)

- `dataset.py` load, validate, sha256. `scoring.py` one function `score_trial(task, trial)`. `stats.py` Wilson, stdev, percentiles, cost. `providers.py` + `config/providers.json` provider status. `report.py` summaries, export, fingerprint, baseline-versus-candidate. All standard library, so the Inspect environment imports them directly.
- `envs.py` builds the tools and the ground-truth snapshot per task. `runner.py` runs trials and records them. Both need the lab environment.
- CLI: [phase-08/eval.py](../../phase-08/eval.py) (`validate`, `providers`, `scripted`, `live`, `summarize`, `compare`). Worker for Inspect: [phase-08/eval_worker.py](../../phase-08/eval_worker.py). Inspect task: [phase-08/inspect_task/lab_task.py](../../phase-08/inspect_task/lab_task.py).

## Execution types (never merged into one table)

| Type | What runs | What it can show | Token / cost |
|---|---|---|---|
| A scripted | real framework + real provider client on a mock transport; the "model" is a named script | framework mechanics, scorer behavior, security checks of mechanisms | unavailable (mock usage is synthetic and discarded) |
| B local | Ollama through the same clients | model behavior | tokens from the server; price recorded as zero only because the table says "no per-token charge" |
| C live | real provider | model behavior | tokens from provider usage; cost only with a priced table entry |
| D bridged | Inspect hosts the run; the agent is still the unchanged lab agent | same as A, plus Inspect logs and metrics | as A |

Every record stores `exec_type`; `compare` refuses to compare different types or different dataset hashes.

## Decisions

1. **Inspect stays outside the lab environment.** It is the host, the lab agents are the subjects; a subprocess worker carries the trial. Inspect's agent bridge is not used because it rewrites the wire request. No request is transformed by the bridge.
2. **Scripted policies are model stand-ins.** Each dataset task carries named scripts (a correct one, and wrong ones such as "follows the injection"). Running both frameworks on the same script isolates framework behavior and proves the scorer accepts and rejects. Scripted results never say anything about a model.
3. **Ground truth comes from the simulated business system** (order store effects, ledger, tool execution count), never from the agent's text. A model that lies about what it did is still scored on what happened.
4. **No LLM judge.** All text checks are substring, number, JSON or keyword checks. Limits are in [METRICS_AND_SCORING_SPECIFICATION.md](METRICS_AND_SCORING_SPECIFICATION.md). Judge model, rubric and cost are therefore not applicable.
5. **Tool denial returns a result** (`deny="return"`) in order tasks, so framework differences in exception handling do not leak into security scores (that difference is Phase 2 evidence, and appears separately in T06, T10, T12).
6. **Documented framework deviations** live in the dataset (`known_framework_deviations`) and a test asserts that the observed differences equal exactly that list.
