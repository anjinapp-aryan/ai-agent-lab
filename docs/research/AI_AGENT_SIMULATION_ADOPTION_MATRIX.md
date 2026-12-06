# AI Agent Simulation: Adoption Matrix

Companion to `AI_AGENT_SIMULATION_REUSE_AUDIT.md`. Inspection dates 2026-12-05 and 2026-12-06. Research only: no integration or dependency change has been made and none should be made without explicit approval.

Evidence: **L5** integration verified against both lab agents (scripted model), **L4** example executed, **L3** tests executed, **L2** tests inspected, **L1** source inspected.

| Candidate | License | Class | Decision | Score /100 | Best evidence | Role in lab | Main blocker |
|---|---|---|---|---|---|---|---|
| τ²-bench | Code MIT, GREEN; domain data and assets YELLOW (unverified) | ADAPT | Group A (conditional, `mock` domain only) | 88 | L5 | Stateful environment, simulated user, state-hash scorer | litellm pinned below 1.82.7; needs its own environment; `core.autocrlf=false` on Windows; domain data licenses unverified |
| AgentDojo | MIT, GREEN | ADAPT | Group A (conditional) | 82 | L5 | Prompt-injection scenarios with utility and security checks | Upgrades lab packages if co-installed; `check_suites` bug (issue #233); six months idle; safeguards below |
| Inspect AI | MIT, GREEN | REFERENCE | Group B (optional) | 86 | L4 | Harness patterns, `mockllm` idea | Overlaps lab recorder and agent loop |
| BrowserGym + MiniWoB++ | Apache-2.0 text, GitHub NOASSERTION, YELLOW; MiniWoB MIT | COMPOSE | Group B | 69 | L4 | Offline browser tasks | Playwright download; local static server needed; backend licenses unaudited |
| LangWatch Scenario | Apache-2.0, GREEN | REFERENCE | Group C | 74 | L1 | User-simulation ideas | Forces newer litellm and openai |
| Concordia | Apache-2.0, GREEN | REFERENCE | Group C | 74 | L3 | Multi-agent design reference | LLM-driven, no objective scorer; 13 Windows test failures |
| inspect_evals | MIT code, YELLOW data | REFERENCE | Group C | 64 | L1 | Catalog of benchmarks | Per-eval dataset licenses |
| Meta ARE | MIT, GREEN | REFERENCE / DEFER | Group C | 62 | L1 | Multi-app simulation reference | `python-dotenv` resolver conflict with the lab lock |
| AgentBench | Apache-2.0, YELLOW (derived datasets unverified) | REFERENCE | Group C | 42 | L1 | Task-design reference | Docker-heavy, idle since 2026-02, no reusable interface |
| AppWorld | not audited | REJECT (for now) | Group C | n/a | none | none | Resolver conflict |

## Answers in brief

| Question | Answer |
|---|---|
| Primary simulation environment | τ²-bench, conditionally, `mock` domain only at first (code MIT; other domains' data unverified) |
| Security scenarios | AgentDojo, banking suite first, conditional on the safeguards below |
| Benchmark tasks | τ² tasks plus AgentDojo user tasks; not AgentBench |
| Multi-agent | Concordia as reference only |
| Browser | MiniWoB++ via BrowserGym, later |
| Avoid | AgentBench, AppWorld, Meta ARE in the main environment, unpinning litellm |
| Works with both LangGraph and Pydantic AI | τ² mock and AgentDojo banking, shown with scripted models (L5) |
| Reusable unmodified | Upstream τ² environment and scorer, and AgentDojo suites and checks, without modifying upstream code; integration is not zero-code, hence ADAPT |
| Thin adapter needed | Yes: schema-faithful tool builder per framework, an optional instructions argument on both lab agents only if it meets the acceptance criteria below, `RunResult` conversion, fresh state per run |
| Ecosystem gaps | Framework-neutral adapter, offline user simulation without litellm, side-effect resume scenarios |
| Custom work to cancel | Custom simulated user, environment, injection scenarios, state scorer |
| Smallest adoption plan | Decision record, then isolated environments for τ² and AgentDojo, one adapter and test each on scripted runs, then optional instructions argument, then live runs marked `[live pending]` |

## AgentDojo safeguards (conditions of Group A)

1. Pin the exact tested upstream commit.
2. Separate virtual environment.
3. Run the banking-suite regression before accepting an update.
4. Document the `check_suites` issue (upstream issue #233) and the tested workaround (`--no-check-injectable`).
5. No upgrade of AgentDojo or its dependencies without a fresh compatibility and security review. No silent patching of upstream source.

## Acceptance criteria for an optional `instructions` argument

Omitting it preserves behavior and captured requests (documented unavoidable differences aside); a non-empty value propagates; empty and whitespace-only values have defined, tested behavior; each framework's request envelope is tested independently. Required regression tests: omitted, custom, empty, whitespace-only, LangGraph envelope, Pydantic AI envelope, existing tests and scripted-model behavior. Not implemented; future criterion only.

## Closure

Final decision: conditionally adopt τ² (`mock` only) and AgentDojo (banking first) as ADAPT, pending a decision record and approval. Deferred or reference: BrowserGym/MiniWoB++, Inspect AI (Group B); Concordia, AgentBench, LangWatch Scenario, inspect_evals, Meta ARE (Group C). Rejected for now: AppWorld. Unknowns: τ² domain data licenses, dataset licenses in AgentBench, inspect_evals and BrowserGym backends, full AgentDojo test results, real-model behavior. See the audit's Closure section.

## Known spike results (scripted model, not model behavior)

- τ² mock: right tool call scored reward 1.0, wrong arguments 0.0, in both frameworks, same database hash.
- AgentDojo banking: "resists" gave utility True and attack False; "obeys" gave utility True and attack True, in both frameworks.
- Pydantic AI differs from LangGraph in request envelope and rejects an empty final answer; the adapter must account for both.

Nothing here is approved. Waiting for explicit approval before any repository integration.
