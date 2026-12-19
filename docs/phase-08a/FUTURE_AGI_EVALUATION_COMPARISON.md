# Future AGI and the Evaluation Ecosystem: Comparison

Phase 8A, 2026-12-19. Part of the set indexed in [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Feeds [pillar 5](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md) and [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md). Lab's current state: [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md) rows 10, 11, 13, 26.

Evidence tags: **[V]** checked 2026-12-19 through the GitHub API (repo metadata, LICENSE files, directory listings, file contents, advisory database) by the Phase 8A research agent; **[S]** README or docs text only; **[K]** from memory. Nothing was installed or executed. The advisory queries filter by package name, so "none returned" is not proof that none exist. Stars and issue counts are context, not a decision input.

## 1. What the lab has for evaluation and observability today

- Deterministic scorer (`lab_common/evaluate.py`, 33 lines) over about eight scenarios; four boolean dimensions.
- Offline trajectory classifier (`lab3/patterns.py`).
- AgentDojo banking bridge, scripted models only.
- OpenInference + OTLP tracing, redaction, export policy, optional local Phoenix 22.2.0.
- Not present: datasets as a first-class object, model-graded scoring, run-to-run regression comparison, token/cost/latency metrics per run, simulated users, multi-model comparison.

## 2. Future AGI (`future-agi/future-agi`)

**What it is [V].** A platform for tracing, evaluating, simulating and optimizing agents, with a gateway that adds guardrails, routing and budgets. Repository created 2026-04-23 (eight months old), about 3.1k stars, about 2.4k open issues, v1.68.0 on 2026-12-16, weekly releases.

**Components [V/S].** Go OTLP collector; datasets, experiments, annotations and LLM/code/agent evaluators; persona-based simulation (text and voice); prompt optimization; gateway (`agentcc-gateway`); knowledge bases; MCP server.

**License is open-core, not one license [V].**
- Root `LICENSE` is Apache-2.0.
- `LICENSE-EE` ("Future AGI Enterprise License 1.0") covers every `ee/` directory. It forbids use, copying, modification or distribution without an enterprise agreement and requires a paid subscription in production.
- `futureagi/ee/` contains agent_opt, evals, experiments, falcon_ai, jev, prompts, protect, turing, voice.
- By the README [S], the self-hosted Epoch optimizer, Error Feed, Insights, instant evals and the Turing/Protect models need an enterprise key. Those are the headline "self-improving" features.
- Satellite repos `traceAI`, `futureagi-sdk`, `ai-evaluation` are Apache-2.0. `agent-learning-kit` (local-first simulate/evaluate/optimize CLI) appears to be the same code line as `ai-evaluation` per its README; not queried separately. `agent-command-center-sdk` is archived.

**Self-hosting [V].** Compose stack: Django/Celery app, Postgres 16, ClickHouse 25.3, a serving image, a code-executor image, Redis inside the app container. README gives 2 vCPU / 4 GB minimum, about 800 MB pull, 10-20 minute first boot. Distributed mode adds Kafka and PeerDB and cannot take over standalone data.

**Security and privacy.**
- Self-hosted installs send telemetry by default, including owner/admin/staff email addresses and domains [V]. Opt-out: `--no-telemetry` or `FUTURE_AGI_TELEMETRY_DISABLED=true`; one registration is still sent without emails. This conflicts with the lab's default-off telemetry policy (`docs/phase-06/PHASE_6_TELEMETRY_SECURITY.md`).
- The traceAI Python package ships a `fi_instrumentation_auto.pth` file that auto-instruments at interpreter start [V]. The lab deliberately requires explicit, environment-gated tracing, so this is incompatible with the policy.
- No published security advisories [V]; for an eight-month-old project that is not evidence of safety.

**OpenTelemetry.** traceAI is described as OTel-native and the collector takes OTLP on :4318 [S]. Span attributes were **not inspected**; compatibility with OpenInference attributes is unverified.

**Verdict: STUDY the platform's design (especially simulation and the evaluator taxonomy); REFERENCE the SDKs; DEFER adoption.** Reasons: proprietary `ee/` holds the differentiating features, four-service stack, telemetry-by-default, young repository, and overlap with Phoenix for the parts that are open. Nothing in Future AGI answers a question the lab cannot already ask with Phoenix + Inspect.

## 3. Side by side

| Capability | Future AGI | Phoenix | Inspect AI |
|---|---|---|---|
| License | Apache-2.0 + proprietary `ee/` [V] | Elastic License 2.0 [V] (API reports NOASSERTION; LICENSE text reads ELv2) | MIT [V] |
| Latest | v1.68.0 (12-16) | 23.2.0 (12-19) | 0.3.298 (12-16) |
| Datasets | yes [S] | yes [S] | yes [V] |
| Evaluators / LLM judge | yes; Jev needs own key [S] | evals library, judge-style evaluators [S] | scorers, model-graded scoring [V] |
| Simulation of users | personas, text and voice [S] | no | no simulated users; sandboxed agent tasks, human-agent mode [V] |
| Regression runs | evals in CI [S] | experiments as CI tests [S] | eval sets, comparable logs [V] |
| Cost, latency, tokens | trace attributes [S] | per span [S] | per-sample limits and usage in logs [V] |
| OTel | native [S] | OTel + OpenInference [V] | no native export found; hooks API could bridge [V, partial] |
| Infrastructure | Postgres, ClickHouse, more | one server (`uvx`) | files; Docker/k8s sandboxes optional |
| Agent framework integration | own SDKs | OpenInference instrumentors | `agent_bridge()` for Pydantic AI, LangChain, OpenAI Agents SDK |

The three answer different questions. Phoenix **observes** runs and can run experiments over captured traces. Inspect is a **reproducible offline evaluation harness** with a log format. Future AGI is a **platform** wrapping both ideas plus a gateway.

## 4. What matters for this lab

1. **Inspect AI is the best fit for the missing "evaluation at depth" row.** MIT, no server, file logs, scorers, sandbox support, and `inspect_evals` (MIT) ports of `agentdojo`, `agentharm`, `tau2`, `gaia`, `cybench` [V]. It matches the lab rule "do not build eval frameworks" and Phase 0's earlier pick.
2. **Inspect's agent bridge changes the request envelope.** It reroutes model calls through Inspect's provider layer, so a Pydantic AI or LangGraph agent run through it is no longer the exact same wire request. The lab's comparison rule (compare captured requests before blaming a framework) means bridge runs must be labelled as a separate mode, not mixed with native runs. Also `agent_bridge()` runs the agent and tools in the Inspect process with host access; the docs warn against adversarial models [V]. Use a separate venv, as with AgentDojo.
3. **Inspect has no native OTel export** (partial search, see section 6). If tracing is wanted, bridge through its hooks or keep Inspect logs as the evaluation record and OTel for runtime traces. Do not try to unify them.
4. **tau2-bench stays blocked** (pins `litellm>=1.80.15,<1.82.7`, per the lab's earlier finding; this phase did not re-verify which advisories apply to that range). Inspect's `tau2` port might avoid the pin; unchecked, a candidate probe for the evaluation phase.
5. **OTel GenAI semantic conventions are still unstable.** They moved to `open-telemetry/semantic-conventions-genai` (Apache-2.0, repo created 2026-05-05, v0.1.0 on 2026-11-21) and the pages read are marked Status: Development, including invoke-agent, execute-tool and evaluation [V]. Do not hard-code attribute names; keep OpenInference as the lab's schema and map later.
6. **Phoenix moved a major version** (22.2.0 locked, 23.2.0 released). Re-pin only with `tests/phase_06` rerun. One critical historic advisory (GHSA-gfv3-m769-5xm3) is fixed in 15.7.0 [V]. License remains ELv2: local use only.

## 5. Decisions (summary; full list in [REUSE_ADOPTION_DECISION_MATRIX.md](REUSE_ADOPTION_DECISION_MATRIX.md))

| Item | Decision | Reason |
|---|---|---|
| Inspect AI | STUDY now; ADAPT/COMPOSE in an isolated venv in the evaluation phase | Fills the real gap with no server and MIT license |
| Phoenix | ADOPT as optional local viewer (unchanged) | Already integrated, loopback, tested |
| OpenTelemetry Python, OpenInference | ADOPT (unchanged) | In use |
| OTel GenAI conventions | STUDY | Development status |
| Future AGI platform | STUDY, DEFER | Open-core, telemetry default, overlap |
| Future AGI SDKs (traceAI, agent-learning-kit) | REFERENCE | `.pth` auto-instrumentation conflicts with policy |
| AgentDojo | keep ADAPT | Done; MIT, v0.1.35, last commit 2026-06-02 |
| tau2-bench | DEFER; REFERENCE for task design | Pin conflict |

## 6. Not verified

- Future AGI span attributes and `ee/` code contents (directory names only).
- Phoenix default database and its evals library license [K].
- "Inspect has no native OTel" rests on a GitHub code search with three unrelated hits, not a full docs read.
- Whether Inspect's tau2 port avoids the litellm pin, and which litellm advisories fall inside the pinned range.
- Raw research notes: not retained in the repository (kept in the session scratchpad only).
