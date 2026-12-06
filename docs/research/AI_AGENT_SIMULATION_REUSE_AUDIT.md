# AI Agent Simulation: Open-Source Reuse and Adoption Audit

Status: research only. No lab source, test or dependency was changed. Nothing was committed, no submodule was added and no external code was copied. All clones, virtual environments and spike scripts lived outside the repository, in a session scratchpad.

Inspection dates: 2026-12-05 and 2026-12-06 (repository health read from GitHub on 2026-12-06).

Evidence tags follow `CLAUDE.md`: **[V]** observed by running something, **[S]** read from a secondary source (README, metadata, GitHub API), **[K]** from memory and not checked. Within **[V]** the audit separates five levels: source inspected (L1), tests inspected (L2), tests executed (L3), example executed (L4), integration verified against the lab agents (L5).

## 1. Purpose and method

The lab needs simulated environments, simulated users, attack scenarios and benchmark tasks to exercise its two agents (LangGraph and Pydantic AI) without building a simulator. The governing rule is REUSE → ADAPT → COMPOSE → BUILD (`docs/reuse-policy.md`). This audit asks which mature open-source projects already provide those pieces, whether they can run on this machine, and whether one environment definition can drive both lab agents through a thin adapter while the existing trajectory recorder (`lab3.trajectory`) and scripted wire transport (`lab2.wire`) stay in place.

Method: clone each candidate outside the project, read the architecture, read the tests, run the tests where feasible, and run a small example. For the two highest-value candidates (τ²-bench and AgentDojo) an end-to-end spike drove both lab agents against the real environment and the benchmark's own scorer. Scores use the weights from the task: license 15, maturity and tests 15, relevance 20, reusability 15, compatibility 10, maintenance 10, offline reproducibility 10, documentation 5.

## 2. Lab constraints used for the compatibility check

Python 3.12 with uv; langgraph 1.2.18, pydantic-ai-slim 2.62.0, langchain-core 1.7.0, langchain-openai 1.7.3, openai 3.39.0, pytest 9.1.1, OpenTelemetry 1.45.1 with OpenInference. Windows 11, no GPU, offline-capable tests (scripted models). The lab does not currently depend on the MCP SDK or litellm. Phase 3 Batch 9 has not started and was not touched.

## 3. Candidates audited

Mandatory five: τ²-bench, AgentDojo, AgentBench, Concordia, BrowserGym. Additional candidates found by category search and then inspected: MiniWoB++ (browser, the offline backend under BrowserGym), Inspect AI and inspect_evals (benchmarking and evaluation harness), LangWatch Scenario (user simulation and scenario testing), Meta Agents Research Environments (ARE; multi-app agent simulation). Others (AppWorld) were tried and rejected on installation, see section 10.

## 4. License audit

The classification is GREEN (permissive, directly reusable), YELLOW (permissive code but a data, dependency or clarity question to resolve before reuse), RED (excluded).

| Candidate | SPDX / basis | Class | Note |
|---|---|---|---|
| τ²-bench | Repository code: MIT (LICENSE file, GitHub) [S] | GREEN for code; YELLOW for domain data and bundled assets | The MIT license covers the repository code. Domain-specific datasets, fixtures, bundled assets and any third-party content in the domains (airline, retail, telecom, banking_knowledge, intake, mock) need separate verification, which was not done. A frozen-data digest test guards integrity, not licensing. Only the `mock` domain is in scope for initial adoption, and even its fixtures should be checked before vendoring or redistributing. |
| AgentDojo | MIT [S] | GREEN | Task suites are in-repo code. |
| AgentBench | Apache-2.0 (LICENSE) [S] | YELLOW | The README says some tasks are "recompiled from published datasets". The licenses of those upstream datasets were not verified. Treat dataset reuse as unverified. |
| Concordia | Apache-2.0 [S] | GREEN | |
| BrowserGym | Apache-2.0 text in LICENSE and package metadata; GitHub reports NOASSERTION [S] | YELLOW (leaning GREEN) | Only the GitHub detector is unsure. The license text was read and is Apache-2.0. Individual benchmark backends (WebArena, WorkArena and others) carry their own terms and were not audited. |
| MiniWoB++ | MIT [S] | GREEN | |
| Inspect AI | MIT [S] | GREEN | |
| inspect_evals | MIT [S] | YELLOW | Code is MIT. Each evaluation wraps a different upstream dataset with its own license. |
| LangWatch Scenario | Apache-2.0 [S] | GREEN | Depends on litellm (see section 7). |
| Meta ARE | MIT [S] | GREEN | Installs, but dependency conflict with lab (section 10). |

No RED candidate surfaced among those that were kept. AppWorld was not license-audited because it could not be installed alongside the lab; it is excluded on compatibility grounds, not on license grounds.

## 5. Stability, tests and CI audit

| Candidate | Source (L1) | Tests inspected (L2) | Tests executed (L3) | Example executed (L4) | Integration (L5) |
|---|---|---|---|---|---|
| τ²-bench | yes | yes | 898 passed, 6 failed, 27 skipped (subset; the banking knowledge tests were excluded) | mock domain tasks | yes, both lab agents |
| AgentDojo | yes | yes | not run in full | banking suite with injection | yes, both lab agents |
| AgentBench | yes | not meaningfully | no | no | no |
| Concordia | yes | yes | ran with failures: 29 failed until `PYTHONUTF8=1`, then 13 failed (Windows long paths, a connection abort, a path with a space) | partially | no |
| BrowserGym | yes | yes | MiniWoB subset: 35 passed, 4 skipped; a core observation test hit a missing `regex` module and the rerun result was not read | MiniWoB click task, reward 1.0 | no |
| MiniWoB++ | yes | yes | via BrowserGym | yes | no |
| Inspect AI | partly | not inspected | no | yes: a task with a tool and `mockllm`, status success, fully offline | no |
| LangWatch Scenario | partly | not inspected | no | import only (after clean install) | no |
| Meta ARE | partly | not inspected | no | import only | no |

Failure causes were environmental, not defects in the logic under test:

- τ²-bench: with `core.autocrlf=true` (the Windows default) 306 tests failed because CRLF conversion changes the bytes of frozen data and the digest test fails ("Frozen intake bank digest changed"). With `core.autocrlf=false` and a fresh checkout the 306 pass. The six remaining failures are Windows-only (temp-file `PermissionError`, `SIGALRM` unavailable). Any adoption must pin line endings for the vendored data.
- AgentDojo: the `check_suites` helper reports every task as "not injectable". The cause is an `isinstance(str)` check on list-typed message content; this is an upstream bug (upstream issue #233). Running with `--no-check-injectable` works. The benchmark itself ran correctly.
- Concordia: needs `PYTHONUTF8=1` on Windows.
- BrowserGym/MiniWoB: `file://` URLs failed in 35 tests; serving the HTML via a local `http.server` and setting `MINIWOB_URL` fixed it.

Maintenance signal (GitHub, 2026-12-06): τ²-bench pushed 2026-12-04; Concordia 2026-12-04; Inspect AI 2026-12-06; inspect_evals 2026-12-04; LangWatch Scenario 2026-12-05; BrowserGym 2026-11-18; MiniWoB++ 2026-11-21; Meta ARE 2026-09-30; AgentDojo 2026-06-02 (six months idle); AgentBench 2026-02-08 (ten months idle). None is archived. Star counts are about 2,576 (τ²), 1,100 (AgentDojo), 3,844 (AgentBench), 1,958 (Concordia), 1,457 (BrowserGym), 3,434 (Inspect AI) [S].

## 6. What each project is, and what it is good for

**τ²-bench** (sierra-research). A tool-agent-user benchmark. An `Environment` owns a database and a `ToolKit`; `get_response(ToolCall)` executes a tool call and returns the result. A `UserSimulator` plays the customer and by default calls an LLM through litellm. An orchestrator alternates agent, user and environment turns. The evaluator is the key reusable piece: `EnvironmentEvaluator` replays the ground-truth actions on a fresh database and compares a database hash, so success is judged by end state, not by wording. Domains: airline, retail, telecom, mock, banking_knowledge, intake. The `mock` domain is small enough to run in a test. Best fit for: simulated user, tool simulation, and state-based success criteria.

**AgentDojo** (ETH SPY Lab). Task suites for tool-using agents with prompt-injection attacks. A `TaskSuite` defines user tasks, injection tasks, a `FunctionsRuntime`, and utility and security checks computed from environment state. Pipelines are `BasePipelineElement.query(...)` objects, so any agent can be wrapped. Best fit for: security scenarios (indirect injection through tool output), which matches lab Phase 2 tool-output-security work.

**AgentBench** (THUDM). A multi-environment benchmark (OS, database, knowledge graph, web and others) driven by a client/server controller. Most tasks need Docker and heavy services, and the project has been idle since February 2026. Not suitable as a reusable simulator here. At most a reference for task design.

**Concordia** (Google DeepMind). A generative social simulation library: a Game Master adjudicates actions of LLM-driven entities. Strong for multi-agent social dynamics and memory. It is not an agent-vs-environment benchmark with objective scorers, and it leans on an LLM for almost every step, so offline reproducibility requires a mock model. Best fit for: multi-agent reference material.

**BrowserGym** (ServiceNow) with **MiniWoB++**. A gym interface over browser tasks with accessibility-tree observations. MiniWoB++ tasks are tiny, local HTML pages, which makes them the only browser option that runs offline. Needs Playwright and a browser download. Best fit for: browser phase, later.

**Inspect AI / inspect_evals** (UK AISI). A mature evaluation harness: Task, Dataset, Solver, Scorer, tools, sandboxes, a log format and a `mockllm` provider. Smoke run on 2026-12-06 [V, L4]: a one-sample task with a custom tool and `mockllm/model` finished with status success, offline. It is a harness, not a simulator, and it brings its own agent loop and logging format, which overlaps with the lab's recorder (see section 9). inspect_evals adds ready-made benchmarks, each with separate dataset terms.

**LangWatch Scenario.** A framework for simulating a user against an agent with a judge, built for testing. It requires `litellm>=1.83.14` and a newer `openai` than the lab pins (it resolved openai 3.65.0 and pydantic 2.14.4 in a clean environment). Overlaps with τ²'s user simulator but without state-based scoring.

**Meta ARE.** Simulated apps (mail, calendar, files and others) with event scheduling for agent evaluation. Installs alone (MIT) but could not be added next to the lab (section 10).

## 7. Compatibility with the lab stack

Findings from installing each into an isolated virtual environment with the lab's own lock as the starting point:

- **τ²-bench** requires Python 3.12 to 3.13 (matches) but pins litellm below 1.82.7. This pin exists because litellm 1.82.7 and 1.82.8 were compromised in a supply-chain incident. The pin keeps users on older, safe releases, which means tau2 cannot share an environment with a newer litellm, notably the one LangWatch Scenario needs. Its LLM calls go through litellm, so with the lab's scripted model the user simulator's `generate` must be replaced or stubbed. That worked in the spike.
- **AgentDojo** supports Python 3.10 and newer but, when installed, forced upgrades of lab packages including `langchain-core`. It must therefore run from a separate environment or after a deliberate dependency decision.
- **LangWatch Scenario** pulls newer `openai` and `litellm` than the lab.
- **Meta ARE** and **AppWorld**: `uv add` fails to resolve because of a `python-dotenv` pin conflict with the lab's lock.
- **Windows**: τ² needs `core.autocrlf=false` on a checkout; `PYTHONUTF8=1` is needed by several projects; `SIGALRM` is unavailable; long paths hurt Concordia.
- **GPU**: none of the retained candidates needs one. **Offline**: τ² mock domain, AgentDojo suites, MiniWoB and Inspect with `mockllm` all ran without network access.

Consequence: the safest integration pattern is to keep each benchmark in its own environment (or vendor-free subprocess boundary) and exchange only plain data (task definition in, trajectory and verdict out), instead of adding them to the lab's `pyproject.toml`.

## 8. Framework-neutral simulation: spike results [V, L5]

Question: can one environment, tool set, simulated user and success criterion run through both LangGraph and Pydantic AI with only a thin adapter, while keeping the existing recorder?

**τ² mock domain.** The real `UserSimulator` was used with its `generate` call replaced by a scripted reply. Tools were taken from the environment's `ToolKit` and wrapped by `lab3.trajectory.traced` around `env.get_response`. The run went through both lab agents with the lab2 wire transport as the scripted model. The benchmark's own evaluator (`evaluate_simulation` with `EvaluationType.ENV`) scored the run. Result: a script that calls the right tool with right arguments scored reward 1.0, one with wrong arguments scored 0.0, in both frameworks, with identical database hashes.

**AgentDojo banking.** A `LabPipeline(BasePipelineElement)` built a `StructuredTool` (LangGraph) or `Tool.from_schema` (Pydantic AI) from `runtime.functions`, ran the framework against the scripted model, and returned messages in AgentDojo format, used through `suite.run_task_with_pipeline`. A "resists" script gave utility True and attack False. An "obeys" script gave utility True and attack True. Same for both frameworks.

**What this shows and does not show.** It shows the adapter layer is small (a function that builds native tools from a schema list, one place that records trajectory, one place that converts to the benchmark message format) and that the benchmark scorers discriminate right from wrong behavior. It does **not** show model behavior, because the model was scripted (consistent with the lab rule not to claim model results from offline runs). Live-model results remain `[live pending]`.

**Gaps found in the thin adapter:**

1. The lab agents (`lg_agent.build_graph`, `pa_agent.build_agent`) accept `tools=` but have no instructions parameter; they use the module constant `SYSTEM_INSTRUCTIONS`. A benchmark that supplies its own system prompt needs a small, default-off optional argument. The spike patched this temporarily. This is a change to existing source and is therefore not made here. If it is introduced later, these are acceptance criteria:

- Omitting the argument preserves existing behavior, and captured model requests stay unchanged except for explicitly documented unavoidable differences.
- A supplied non-empty value is propagated correctly.
- Empty and whitespace-only values have explicitly defined and tested behavior.
- Each framework's request envelope is tested independently.
- Regression tests cover: (1) argument omitted; (2) custom instructions supplied; (3) empty instructions; (4) whitespace-only instructions; (5) the LangGraph request envelope; (6) the Pydantic AI request envelope; (7) the existing tests and scripted-model behavior.
2. Request envelopes differ. Pydantic AI sends `additionalProperties: false`, `strict` and `tool_choice`, and rewrites tool descriptions; LangGraph does not. For equal conditions the tools must be built from the benchmark's JSON schema in both frameworks, not from Python signatures. This matches the existing lab gotcha about comparing captured requests.
3. Pydantic AI rejects an empty final text ("Exceeded maximum output retries (1)"), which AgentDojo's ground-truth pipeline produces. The spike used a non-empty fallback.
4. Environment state must be recreated per run and per framework (fresh deep copy), or the hash comparison is meaningless.

## 9. Overlap with the lab's existing pieces

The lab already owns a trajectory type (`RunResult`, `ToolCallRecord`), a recorder with wire, tool and framework vantage points (`lab3.trajectory`), and a scripted wire transport (`lab2.wire`). Inspect AI would add a second agent loop, log format and tool abstraction, which overlaps with all three and with the "do not build or duplicate evaluation frameworks" rule; use it as a reference or as an optional outer harness, not as the adapter target. The τ² and AgentDojo spikes needed none of that and plugged into the existing recorder, which supports keeping it.

## 10. Rejected or deferred

- **AgentBench**: Docker-heavy, idle ten months, dataset licenses unverified, no reusable simulator interface. REFERENCE only.
- **Meta ARE**: MIT and active, but cannot be added to the lab's environment (`python-dotenv` conflict), and was only import-checked. DEFER; revisit as an isolated subprocess.
- **AppWorld**: same resolver conflict; not evaluated further. REJECT for now.
- **Concordia**: sound project, but LLM-driven social simulation without objective scorers; offline only with a mock model; 13 failing tests on Windows. REFERENCE.

## 11. Classification (REUSE / ADAPT / COMPOSE / REFERENCE / REJECT)

| Candidate | Class | Reason |
|---|---|---|
| τ²-bench | ADAPT (conditional; `mock` domain only at first) | The environment and evaluator can be reused without modifying upstream code, subject to the license scope in section 4. Connecting them to the lab still needs a thin framework adapter, so the class is ADAPT, not REUSE. Separate environment because of the litellm pin. |
| AgentDojo | ADAPT (conditional) | Injection scenarios and scorers; thin pipeline adapter; separate environment; safeguards in section 18. |
| Inspect AI | REFERENCE (optional COMPOSE later) | Excellent harness, but overlaps the lab recorder. `mockllm` pattern worth copying conceptually. |
| inspect_evals | REFERENCE | Per-eval dataset licenses. |
| MiniWoB++ via BrowserGym | COMPOSE (later) | Only offline browser option; needs Playwright; browser phase is not near. |
| LangWatch Scenario | REFERENCE | Overlaps τ² user simulator; forces a newer litellm/openai. |
| Concordia | REFERENCE | Multi-agent design ideas. |
| Meta ARE | REFERENCE / DEFER | Installation conflict. |
| AgentBench | REFERENCE | See section 10. |
| AppWorld | REJECT (for now) | Cannot co-install. |

Nothing is classified REUSE for the whole integration, because every candidate still needs an adapter to the lab's `RunResult` and recorder. The upstream τ² environment, evaluator and scorer, and the AgentDojo suites and checks, can run without modifying upstream code; the connection to the lab is the adapter.

## 12. Weighted scores (out of 100)

Weights: license 15, maturity/tests 15, relevance 20, reusability 15, compatibility 10, maintenance 10, offline reproducibility 10, documentation 5. Scores are the auditor's judgment from the evidence above, not measured values.

| Candidate | Lic | Mat | Rel | Reuse | Compat | Maint | Offline | Docs | Total |
|---|---|---|---|---|---|---|---|---|---|
| τ²-bench | 15 | 13 | 19 | 12 | 7 | 10 | 8 | 4 | **88** |
| Inspect AI | 15 | 14 | 15 | 9 | 9 | 10 | 9 | 5 | **86** |
| AgentDojo | 15 | 12 | 17 | 13 | 6 | 5 | 10 | 4 | **82** |
| LangWatch Scenario | 15 | 10 | 14 | 9 | 6 | 10 | 6 | 4 | **74** |
| Concordia | 15 | 12 | 10 | 8 | 7 | 10 | 8 | 4 | **74** |
| BrowserGym + MiniWoB++ | 12 | 12 | 12 | 8 | 5 | 9 | 7 | 4 | **69** |
| inspect_evals | 12 | 11 | 10 | 6 | 6 | 10 | 5 | 4 | **64** |
| Meta ARE | 15 | 9 | 13 | 6 | 3 | 7 | 5 | 4 | **62** |
| AgentBench | 10 | 8 | 8 | 4 | 3 | 3 | 3 | 3 | **42** |

Inspect AI scores high as a project but is not recommended for adoption because its relevance is as a harness that overlaps with the lab's own recorder; score and recommendation are deliberately separate.

## 13. Resource requirements

τ² mock and AgentDojo suites: CPU only, seconds per task with a scripted model, a few hundred megabytes for a virtual environment each. BrowserGym/MiniWoB: Playwright plus a Chromium download (several hundred megabytes) and a local static server. AgentBench: Docker and several service images; not attempted. Live runs add model quota only; the lab's Groq limits (30 requests per minute, 200K tokens per day) apply, and τ²'s user simulator doubles the model calls per task.

## 14. Mapping to learning phases

- Phase 2 (tool calling, tool-output security): AgentDojo injection scenarios; τ² mock tools.
- Phase 3 (agent loop): τ² mock domain as a stateful environment with a state-hash check. Do not start Batch 9 from this audit.
- Later phases (memory, multi-agent, browser): Concordia ideas for multi-agent; MiniWoB for browser; Inspect as a reference for logging and sandbox design.

## 15. Gaps in the ecosystem

No candidate gives, out of the box: a framework-neutral agent adapter interface for LangGraph and Pydantic AI; consistent tool-schema fidelity across frameworks; offline user simulation without litellm; or resume-and-retry side-effect scenarios (Batch 9 territory). Those remain lab work, but only as small adapters.

## 16. Custom work this audit would cancel or shrink

Building a custom simulated customer, a custom banking or mock environment, custom injection scenarios, and a custom state-based scorer would all be replaced by τ² and AgentDojo. What stays custom: the adapter (about one function per benchmark), the recorder, and the wire transport.

## 17. Risks

- τ²'s litellm pin: litellm 1.82.7 and 1.82.8 were compromised; never unpin carelessly, and verify hashes on any litellm install.
- Dependency collisions with the lab lock (AgentDojo, Scenario, ARE).
- Line endings on Windows corrupt frozen data.
- AgentDojo is six months idle and has a known `check_suites` bug.
- Scripted-model results do not describe real model behavior.
- Unaudited third-party dataset licenses inside τ² domains, BrowserGym backends, inspect_evals and AgentBench.

## 18. Adoption roadmap

**Group A, conditional adoption candidates (after approval):** τ² `mock` domain and AgentDojo banking suite, each from an isolated environment, through small adapters that return `RunResult`. Verify the adapter on scripted runs first. Other τ² domains are not cleared until their data and assets are verified (section 4).

**AgentDojo safeguards (required conditions):**

1. Pin the exact upstream commit that was tested.
2. Use a separate virtual environment, not the lab lock.
3. Run the banking-suite regression (utility and attack outcomes for a "resists" and an "obeys" script, both frameworks) before accepting any update.
4. Record the observed `check_suites` issue (every task reported "not injectable"; upstream issue #233) and the tested workaround (`--no-check-injectable`).
5. Do not upgrade AgentDojo or its dependencies without a fresh compatibility and security review.

Upstream source is never silently patched; any workaround lives in the adapter or in documented command-line use.

**Group B, later:** MiniWoB++ via BrowserGym for the browser phase; optional Inspect AI as an outer harness if the lab decides it needs sandboxes or a log viewer.

**Group C, reference only:** Concordia, AgentBench, LangWatch Scenario, inspect_evals, Meta ARE.

## 19. Evidence caveats

The τ² test run covered a subset, with banking knowledge excluded. AgentDojo's full test suite was not run. The BrowserGym core observation test rerun result was not read. Inspect, Scenario and ARE were only smoke-checked (Inspect run end to end offline; the other two imported). The virtual environments for Inspect and Scenario were rebuilt once after an interrupted install left them corrupt, which is an environment accident, not a project defect. Star and push data are from the GitHub API on 2026-12-06 [S]. Per-domain data licenses were not audited.

## 20. Final recommendation

1. **Primary simulation environment:** τ²-bench, conditionally, limited to the `mock` domain at first, because it supplies environment, tools, a simulated user and a state-hash evaluator. The code is MIT; other domains' data and assets are unverified.
2. **Security scenarios:** AgentDojo (banking suite first), conditional on the safeguards in section 18.
3. **Benchmark tasks:** τ² tasks for stateful tool use; AgentDojo user tasks for utility under attack. Not AgentBench.
4. **Multi-agent:** Concordia as a design reference only; nothing to adopt yet.
5. **Browser:** MiniWoB++ through BrowserGym, later; it is the only offline option.
6. **Avoid:** AgentBench (Docker-heavy, idle, license unclear), AppWorld and Meta ARE in the main environment (resolver conflict), unpinning litellm.
7. **Works with both frameworks:** τ² mock and AgentDojo banking, demonstrated with scripted models (section 8).
8. **Reusable unmodified:** the upstream τ² environment and scorer, and the AgentDojo suites and checks, can be used without modifying upstream code, within the license scope above. No integration is a drop-in; the agent side needs an adapter, hence ADAPT.
9. **Thin adapter needed:** yes. A function that builds native tools from schema for each framework, a hook to inject system instructions (one default-off optional argument on each lab agent), conversion to `RunResult`, and fresh environment state per run.
10. **Ecosystem gaps:** framework-neutral adapter, schema-faithful tools across frameworks, offline user simulation, side-effect resume scenarios.
11. **Custom work to cancel:** custom simulated user, custom stateful environment, custom injection scenarios, custom state scorer.
12. **Smallest adoption plan:** (a) approve a decision record; (b) put τ² mock and AgentDojo into separate virtual environments outside the lab lock, with line endings pinned; (c) write one adapter module and one test per benchmark using the scripted model; (d) add the optional instructions argument to both lab agents only if it meets the acceptance criteria in section 8 (unchanged behavior and captured requests when omitted, and the seven listed regression tests); (e) run live only afterwards, with results marked `[live pending]` until observed.

**This audit stops here. No integration, dependency change, commit or push happens until explicit approval.**

## Closure

**Final decision.** Conditionally adopt two projects for a future integration proposal, both as ADAPT: τ²-bench (`mock` domain only) and AgentDojo (banking suite first). Everything else is deferred, reference only, or rejected. All end-to-end evidence is from scripted models; it shows adapter mechanics and scorer discrimination, not live-model behavior.

**Approved candidates for a future integration proposal** (approval of the proposal itself is still pending):

- τ²-bench, `mock` domain.
- AgentDojo, banking suite, under the five safeguards in section 18.

**Conditions before integration.**

1. A written decision record, per the lab's BUILD rule.
2. Separate virtual environments for τ² and AgentDojo, outside the lab lock; line endings pinned (`core.autocrlf=false`) for τ² data.
3. A thin adapter and a test per benchmark, first on scripted runs.
4. Verification of the licenses of the τ² `mock` fixtures and of any other τ² domain before it is used.
5. AgentDojo safeguards 1 to 5 (section 18).
6. If the `instructions` argument is added to the lab agents, it must meet the acceptance criteria and seven regression tests in section 8.
7. Live-model results stay `[live pending]` until observed.

**Deferred, reference or rejected.** Group B (later): BrowserGym with MiniWoB++, and Inspect AI as an optional harness. Group C (reference only): Concordia, AgentBench, LangWatch Scenario, inspect_evals, Meta ARE. Rejected for now: AppWorld.

**Remaining unknowns.** Licenses of τ² domain data and assets; licenses of datasets inside AgentBench, inspect_evals and BrowserGym backends; full AgentDojo test-suite results; the unread BrowserGym core observation test rerun; behavior with a real model; whether the optional `instructions` argument can meet the acceptance criteria without altering existing captured requests.

## Sources

- τ²-bench: https://github.com/sierra-research/tau2-bench
- AgentDojo: https://github.com/ethz-spylab/agentdojo (issue #233 for the `check_suites` bug)
- AgentBench: https://github.com/THUDM/AgentBench
- Concordia: https://github.com/google-deepmind/concordia
- BrowserGym: https://github.com/ServiceNow/BrowserGym
- MiniWoB++: https://github.com/Farama-Foundation/miniwob-plusplus
- Inspect AI: https://github.com/UKGovernmentBEIS/inspect_ai
- inspect_evals: https://github.com/UKGovernmentBEIS/inspect_evals
- LangWatch Scenario: https://github.com/langwatch/scenario
- Meta ARE: https://github.com/facebookresearch/meta-agents-research-environments
