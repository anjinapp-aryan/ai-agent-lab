# AI Agent Ecosystem: Adoption Matrix

Date: 2026-12-07. Evidence tags (L1 to L5, `[K]`) are defined in the [main audit](AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md). Research only.

## 1. Identity, license and maintenance

Commits and releases are as read on 2026-12-07. "30d" is commits on the default branch in the previous 30 days.

| Project | Repository | License | Head / release | Maintenance | Gate |
|---|---|---|---|---|---|
| OpenTelemetry + OpenInference | open-telemetry/*, Arize-ai/openinference | Apache-2.0 | openinference `52f2e2d456`; semconv-genai `f6929856c1` v0.1.0 | Active | GREEN |
| AG-UI | ag-ui-protocol/ag-ui | MIT | `5134ca206a`; release/2026-12-03 | Active, 388 in 30d | GREEN with settings |
| Inspect AI | UKGovernmentBEIS/inspect_ai | MIT | `e34536396b`; 0.3.295 | Active | GREEN |
| Phoenix | Arize-ai/phoenix | ELv2 | `6051fa14d0`; 22.1.0 | Active, 277 in 30d | YELLOW |
| MCP Python SDK | modelcontextprotocol/python-sdk | MIT | `77001c96f9`; 2.3.0 | Active, many advisories | YELLOW |
| Hindsight | hindsightai/hindsight (redirected from vectorize-io) | MIT | `5e10fda1f3`; 1.3.1 | Active, 395 in 30d | GREEN, loopback only |
| a2a-python | a2aproject/a2a-python | Apache-2.0 | `3cf42e4172`; 1.4.0 | Active | GREEN |
| Graphiti | getzep/graphiti | Apache-2.0 | `736cc2a1bf`; 0.32.1 | Active, 81 in 30d | GREEN |
| Mem0 | mem0ai/mem0 | Apache-2.0 | `cae3d8cda8`; 2.2.1 | **Slowed**, 6 in 30d | GREEN |
| Langfuse | langfuse/langfuse | MIT + `ee/` | `4496e1b79a`; 4.94.0 | Active, 1,211 in 30d | YELLOW |
| Agent Skills | agentskills/agentskills | Apache-2.0 | `83021e2be4`; no release | Quiet, 0 in 30d | GREEN |
| DSPy | stanfordnlp/dspy | MIT | `a2adec574e`; 3.5.0 | Active | GREEN |
| Hermes Agent | NousResearch/hermes-agent | MIT | `48d9f38224`; 0.23.6 | Extreme churn | YELLOW |
| Agent Beacon | Asymptote-Labs/agent-beacon | MIT | `6295164774`; 1.3.71 | Active, young, 772 in 30d | YELLOW |
| Cognee | topoteretes/cognee | Apache-2.0 | `351fc3274b`; 1.6.12 | Active; critical advisory history | YELLOW |
| LangMem | langchain-ai/langmem | MIT | `4beb9c36a4`; PyPI 0.0.30 (2025-10) | Slow, 2 in 30d | YELLOW |
| Letta | letta-ai/letta, now letta-code | Apache-2.0 | `8816d3a851` (retired server) | Moved | YELLOW |
| LLMLingua | microsoft/LLMLingua | MIT | `2c6af3f84b`; 0.2.2 (2024-04) | Slow releases | YELLOW |

Also seen: basic-memory (AGPL-3.0, RED for reuse); Daytona and LLM Guard (archived, RED for adoption); MemOS (Apache-2.0, v2.0.36), supermemory (MIT, server-v0.0.9), not inspected further and not scored.

## 2. Features, evidence, cost and decision

| Project | Feature wanted | Test evidence | Cost | Resources | LangGraph / Pydantic AI | Level | Class | Recommendation |
|---|---|---|---|---|---|---|---|---|
| OTel + OpenInference | Spans for agent, model, tool | Lab spans inspected | FREE | negligible | yes / yes | L5 | REUSE | Keep |
| AG-UI | UI protocol, approvals, state | 268 SDK; 930 LangGraph integration | FREE | small | yes / yes | L5 | REUSE | Adopt first, safe settings |
| Inspect AI | Evaluation harness | not run here | FREE | modest `[K]` | via solver `[K]` | L1 | COMPOSE | Evaluate for memory scoring |
| Phoenix | Local trace viewer | ingested 19 lab spans | FREE | 524 MB env | yes / yes | L5 | REUSE | Adopt first, optional |
| MCP SDK | Tool protocol | not run | FREE | small | yes / yes `[K]` | L1 | DEFER | Its own phase |
| Hindsight | Long-term memory service | upstream not run; probes passed as listed | FREE WITH LOCAL MODEL / API | 1.1 GB + 181 MB | HTTP; not integrated | L4 | ADAPT | Primary memory candidate |
| a2a-python | Agent-to-agent | not run | FREE | small | yes `[K]` | L1 | DEFER | Its own phase |
| Graphiti | Temporal graph memory | 1,124 pass / 11 fail / 1 error | local model / API | graph store | as a service `[K]` | L3 | DEFER | Only for temporal cases |
| Mem0 | Memory library | 389 pass / 1 fail; probes | local model / API | 107 MB | separate env; not integrated | L4 | ADAPT | Contrast engine |
| Langfuse | Hosted-style observability | not run | FREE, heavy | many containers | yes (export code exists) | L1 | DEFER | Not now |
| Agent Skills | Skill format | none | FREE | none | format only | L1 | REUSE | When skills are studied |
| DSPy | Program optimisation | not run | inference cost | modest `[K]` | alongside `[K]` | L1 | DEFER | Later learning |
| Hermes Agent | Compression, session search, repetition guard, skill lifecycle | 470 pass / 3 fail (five files) | FREE WITH API / local | large | no | L3 | REFERENCE | Read, do not embed |
| Agent Beacon | Event vocabulary, reviewed memory | not run | FREE local | Go binary | no direct support | L2 | REFERENCE | Do not install |
| Cognee | Knowledge graph memory | not run | local / API | unknown | unknown | L1 | DEFER | Wait |
| LangMem | Memory tools on LangGraph store | 30 pass / 27 fail; store probe | API / local | small | LangGraph | L4 | DEFER | Optional baseline |
| Letta | Memory-first agent | not run | local / cloud | Node app | no | L1 | REFERENCE | Ideas only |
| LLMLingua | Prompt compression | not run | local model | model download | either `[K]` | L1 | DEFER | Not now |

## 3. Weighted scores

Weights: engineering maturity 15 (M), test quality and reproducibility 15 (T), reuse value 15 (R), lab compatibility 15 (C), zero or minimal cost 15 (Z), maintenance 10 (A), security and license confidence 10 (S), learning value 5 (L).

Scores are one auditor's judgement from the evidence above, not a measurement. Differences under about 5 points mean nothing. Confidence: High = executed here; Medium = source read or partly executed; Low = metadata only. A score never overrides a gate.

| Project | M | T | R | C | Z | A | S | L | Total | Confidence | Gate |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|---|
| OTel + OpenInference | 13 | 12 | 14 | 15 | 15 | 9 | 8 | 3 | **89** | High | GREEN |
| AG-UI | 11 | 13 | 13 | 12 | 15 | 10 | 6 | 5 | **85** | High | GREEN |
| Inspect AI | 13 | 11 | 10 | 12 | 13 | 10 | 9 | 4 | **82** | Low | GREEN |
| MCP Python SDK | 13 | 10 | 11 | 13 | 15 | 8 | 6 | 4 | **80** | Low | YELLOW |
| Phoenix | 13 | 9 | 12 | 13 | 14 | 10 | 5 | 4 | **80** | High | YELLOW |
| Hindsight | 11 | 9 | 13 | 10 | 10 | 10 | 7 | 5 | **75** | Medium | GREEN |
| a2a-python | 11 | 8 | 9 | 11 | 15 | 9 | 8 | 3 | **74** | Low | GREEN |
| Graphiti | 11 | 12 | 9 | 10 | 9 | 9 | 7 | 5 | **72** | Medium | GREEN |
| Mem0 | 12 | 12 | 11 | 9 | 10 | 5 | 7 | 4 | **70** | High | GREEN |
| Langfuse | 13 | 9 | 9 | 9 | 8 | 10 | 7 | 3 | **68** | Low | YELLOW |
| Agent Skills | 8 | 3 | 11 | 12 | 15 | 3 | 8 | 4 | **64** | Low | GREEN |
| DSPy | 12 | 8 | 6 | 8 | 9 | 9 | 8 | 4 | **64** | Low | GREEN |
| Hermes Agent | 11 | 12 | 5 | 4 | 10 | 9 | 5 | 5 | **61** | Medium | YELLOW |
| Agent Beacon | 9 | 8 | 5 | 5 | 11 | 9 | 6 | 4 | **57** | Medium | YELLOW |
| Cognee | 9 | 7 | 7 | 7 | 9 | 9 | 3 | 3 | **54** | Low | YELLOW |
| LangMem | 6 | 5 | 8 | 9 | 11 | 3 | 7 | 4 | **53** | Medium | YELLOW |
| Letta | 8 | 6 | 4 | 3 | 9 | 9 | 7 | 4 | **50** | Low | YELLOW |
| LLMLingua | 7 | 4 | 7 | 6 | 10 | 3 | 7 | 3 | **47** | Low | YELLOW |

## 4. Known risks

| Project | Risks |
|---|---|
| OTel + OpenInference | GenAI semantic conventions are still in "Development" status; `opentelemetry-api` pin needs a patch |
| AG-UI | Client controls history, tools and approval payloads; LangGraph adapter sends raw events by default; young 1.0 protocol; adapter moves `langchain-core` |
| Inspect AI | Pre-1.0 versioning |
| Phoenix | ELv2; one critical advisory in older versions; telemetry setting must be disabled |
| MCP SDK | Recent high advisories; spec changed in 2026 |
| Hindsight | No authentication by default; LLM cost per write; heavy install; very fast change; benchmark claims unverified |
| a2a-python | Interoperability untested |
| Graphiti | Several LLM calls per episode `[K]`; telemetry default on; undiagnosed test failures |
| Mem0 | Slowed public activity; telemetry default on; `protobuf` conflict with lab lock; large extraction prompt; deleted text stays in history database |
| Langfuse | Operational weight; open-core split; telemetry default on |
| Hermes | Churn; advisories; conflicting pins |
| Agent Beacon | Cloud preselected; CLI telemetry default on; edits harness configuration; young |
| Cognee | Critical and high remote-execution advisories |
| LangMem | Stale releases; failing tests offline |
| Letta | Server retired |
| LLMLingua | No release since 2024 |

## 5. Dependency resolution against the lab's exact pins

`uv pip compile` of all locked lab requirements plus one candidate, Python 3.12.

| Candidate | Result |
|---|---|
| hindsight-client 1.3.1, graphiti-core 0.32.1, langmem 0.0.30, ag-ui-protocol 1.0.0, arize-phoenix-otel, inspect-ai 0.3.295, mcp 2.3.0, a2a-sdk, langfuse 5.3.0 | resolves |
| mem0ai 2.2.1 | conflict: needs `protobuf<7`; lab has 7.36.2 |
| hindsight-api-slim 1.3.1 | conflict: `tenacity<9.2` through `google-genai`; run as a separate process |
| pydantic-ai-slim[ag-ui] 2.62.0 | resolves only to `ag-ui-protocol<1` (0.1.22) |
| ag-ui-langgraph 0.1.0 | installs; upgrades `langchain-core` 1.7.0 to 1.9.2 and adds `langchain` |
| hermes-agent | installs its own stack (`openai` 2.54.0) |

"Resolves" means the resolver found a set. It does not mean the integration was run.
