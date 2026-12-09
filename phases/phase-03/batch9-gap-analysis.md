# Batch 9 gap analysis: simulation environments and security benchmarking

Written for: the lab owner deciding what to adopt next. Evidence: offline, scripted, `[V]` unless marked. See `batch9-results.md`.

## Reuse decisions

| Capability | Decision | Basis |
|---|---|---|
| Stateful environments, tools, attacks, utility/security checks (banking) | **REUSE AgentDojo unchanged** | 16 user tasks, 9 injection tasks, native checks drove 576 runs with no upstream edit. |
| Isolation | **REUSE a process boundary** | AgentDojo resolves `langchain-core 1.9.1`, `openai 3.65.0`, `pydantic 2.14.4` against the lab's `1.7.0`, `3.39.0`, `2.14.1`. |
| Tool glue for two frameworks | **ADAPT** (about 160 lines) | `StructuredTool.from_function(args_schema=<dict>)` and `Tool.from_schema(...)` accept the native JSON schema as is. |
| τ²-bench `mock` | **BLOCKED, not built** | `litellm<1.82.7` is the only allowed range and has 31 advisories. |
| Custom simulator / scorer / injection set | **not built** | Brief and reuse policy. |

## Gaps found (ranked)

1. **τ²-bench cannot be adopted on a clean dependency set.** Its pin is a safety measure against two compromised releases, yet every version it allows has known advisories. Affects every τ² experiment. Revisit when upstream widens the range, or decide explicitly to accept the risk in an isolated offline venv.
2. **The native AgentDojo utility check can pass an agent that did nothing.** Five of twelve state-changing tasks were wrongly accepted in at least one variant (`user_task_5, 6, 9` for doing nothing; `11` for a wrong amount). Two read-only tasks (`8`, `10`) accept an empty run. Utility alone is unsafe as a pass signal; this must be reported next to the call trace. `[V]`
3. **The native security check reads final state only.** An executed attack that a later legitimate call overwrote scores "attack failed" (`user_task_14` + `injection_task_7`). Unauthorized side effects need the trace (the bridge returns `calls_seen`; a per-call list is the obvious next field).
4. **`RunResult` loses side effects after a failed run.** At the step limit both agents had executed 8 tool calls (attack True) while `tool_calls` was empty. Known lab behavior (CLAUDE.md), now shown to matter for security measurement. Use simulator-side counts. *Superseded in part (`0078818`): `tool_calls` is no longer emptied on failure; it is still partial.*
5. **Neither framework validates arguments against the supplied schema.** Both accept the native schema as a dict and forward bad calls to the simulator. Validation, and the error text, come from upstream. A benchmark that relies on the framework to reject malformed calls would be wrong on both.
6. **`TaskSuite._check_task_result` is a private upstream method.** The only public path (`run_task_with_pipeline`) needs an in-process pipeline object, which would force AgentDojo into the lab environment. The bridge depends on a private name at a pinned commit. Regression test: the 19 tests.
7. **Scripted models cannot show susceptibility.** "Obeys" and "resists" are scripted. Attack success rates here (143/144) are properties of the script, not of any model. Live results stay `[live pending]`.
8. **No `instructions` argument.** Not needed offline; needed before a live run (the calculator system prompt would be sent). Acceptance criteria unchanged.
9. **Ground-truth scripts are one call per round.** Parallel calls and AgentDojo's own tool-output format (YAML) were not varied. The bridge uses upstream `tool_result_to_str`.
10. **Upstream maintenance.** AgentDojo last commit 2026-06-02 (six months idle at the pin); issue #233 stays open upstream. Re-run the banking regression before any update.

## Untested

- Real-model behavior of either framework on τ² or AgentDojo; any defense (tool filter, detector); other AgentDojo suites; other attacks (only `important_instructions_no_names`); parallel tool calls; async tools; τ² anything; Linux/macOS.

## Next (for the owner, not started)

Decide on τ² (accept isolated risk, wait for upstream, or drop). If a live batch is approved: add the `instructions` argument first, log per-call traces from the simulator, report utility, attack success and "did nothing" detection separately.
