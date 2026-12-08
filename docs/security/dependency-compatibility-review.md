# Dependency compatibility review: pydantic-ai-slim and OpenTelemetry

Reviewed 2026-12-07/08 (Agent B, dependency compatibility). Nothing in the repository's dependency files or `.venv` was changed.

Evidence levels: `[V]` observed in a disposable environment or queried from the registry/advisory API in this review; `[S]` upstream release notes or advisory text, not reproduced; `[K]` from memory.

## 1. Recommendation

| Package | Locked now | Recommended | Latest seen |
|---|---|---|---|
| pydantic-ai-slim, pydantic-graph | 2.62.0 | **2.74.0** | 2.79.0 (2026-12-04) |
| opentelemetry api, sdk, proto, otlp exporters | 1.45.1 | **1.45.2** | 1.46.1 (2026-12-04) |
| opentelemetry semantic-conventions, instrumentation, exporter-http-transport, exporter-otlp-common | 0.66b1 | **0.66b2** | 0.67b1 |
| openai (forced by pydantic-ai 2.74.0) | 3.39.0 | **3.50.0** (the new floor) | 3.65.0 at resolve time |
| genai-prices (forced by pydantic-ai 2.74.0) | 0.1.13 | **0.2.3** (the new floor) | 0.3.0 |

`pyproject.toml` changes (three lines):

```toml
"pydantic-ai-slim[openai]>=2.74,<3",
"opentelemetry-sdk>=1.45.2",
"opentelemetry-exporter-otlp-proto-http>=1.45.2",
```

Command, after editing those lines (one line in PowerShell; `\` continuations are for Git Bash):

```bash
uv lock \
  --upgrade-package pydantic-ai-slim==2.74.0 --upgrade-package pydantic-graph==2.74.0 \
  --upgrade-package openai==3.50.0 --upgrade-package genai-prices==0.2.3 \
  --upgrade-package opentelemetry-api==1.45.2 --upgrade-package opentelemetry-sdk==1.45.2 \
  --upgrade-package opentelemetry-proto==1.45.2 \
  --upgrade-package opentelemetry-exporter-otlp-proto-common==1.45.2 \
  --upgrade-package opentelemetry-exporter-otlp-proto-http==1.45.2 \
  --upgrade-package opentelemetry-semantic-conventions==0.66b2 \
  --upgrade-package opentelemetry-instrumentation==0.66b2 \
  --upgrade-package opentelemetry-exporter-http-transport==0.66b2 \
  --upgrade-package opentelemetry-exporter-otlp-common==0.66b2
uv lock --check
uv sync --frozen
```

`[V]` In a scratch copy this produced exactly the delta in section 3, and `uv lock --check` passed.

**Do not run a bare `uv lock` after raising the floors.** `[V]` It moved straight to the latest releases (pydantic-ai 2.79.0, OpenTelemetry 1.46.1 / 0.67b1, openai 3.65.0, genai-prices 0.3.0).

## 2. Advisories

`[V]` OSV batch query of all 72 registry packages in the current lock returned **one** record: GHSA-mf5v-w3w3-f6cg (CVE-2026-126360), `opentelemetry-api` quadratic `traceparent` parsing, fixed in 1.45.2. The same query on the recommended lock returned **zero**.

`[V]` OSV and the GitHub global advisory database did **not** list the newer pydantic-ai advisories. They appear only in the upstream repository advisories (`repos/pydantic/pydantic-ai/security-advisories`). A scanner relying on OSV alone would report 2.62.0 as clean.

Repository advisories whose `pydantic-ai-slim` range includes 2.62.0:

| Advisory | Fixed in | Subject | Lab exposure (from grep) |
|---|---|---|---|
| GHSA-4cj4-hgwf-4hc4 (CVE-2026-133505) | 2.66.0 | File-shaped tool result is rebuilt as a file on history reload | **Relevant**: Batch 8 reloads history with `ModelMessagesTypeAdapter` |
| GHSA-7494-925c-rrxv | 2.66.0 | Exponential `$ref` inlining of tool schemas | Low: only profiles that inline schemas |
| GHSA-jp94-mmr3-2pvv | 2.66.0 | Embedding headers recorded in traces | None: no embeddings |
| GHSA-m5vj-8mcw-82qx, GHSA-5ppx-9jq6-6pmw, GHSA-5fj9-5pjw-vpwc | 2.66.0 | `web_fetch` memory, DNS lookup, SSRF list | None: not used |
| GHSA-r879-rxgj-3g75 | 2.66.0 | UI adapters quadratic load | None: no UI adapters |
| GHSA-484x-x9m4-62cj | 2.66.0 | Decision-model schema expansion | None: not used |
| GHSA-gm2p-369w-rcgv (CVE-2026-136642) | 2.74.0 | ElevenLabs realtime credentials in spans | None: no realtime |

2.74.0 is therefore the smallest version outside every listed range. `[V]` No repository advisory for `pydantic-ai-slim` names a range that reaches past 2.73.0.

Reproduced `[V]`:

- GHSA-4cj4: a tool returning a dict shaped like a serialized `ImageUrl` came back as `ImageUrl` after dump/load on 2.62.0, and as `dict` on 2.74.0 and 2.79.0.
- `traceparent`: an oversize header of a future version was accepted on API 1.45.1 and rejected on 1.45.2 and 1.46.1 ("exceeded the maximum length of 512 characters").

## 3. Candidates and lock deltas

`[V]` All resolved with `uv lock --upgrade-package` on copies of the repo lock.

| Candidate | What moves besides pydantic-ai-slim and pydantic-graph |
|---|---|
| 2.66.0 | nothing |
| 2.74.0, 2.75.0, 2.76.0 | openai and genai-prices (default resolution takes 3.65.0 and 0.3.0; 3.50.0 and 0.2.3 are accepted) |
| 2.79.0 | openai and genai-prices |

Recommended delta, 13 packages, none added or removed:

```
pydantic-ai-slim, pydantic-graph                 2.62.0 -> 2.74.0
openai                                           3.39.0 -> 3.50.0
genai-prices                                     0.1.13 -> 0.2.3
opentelemetry-api, -sdk, -proto                  1.45.1 -> 1.45.2
opentelemetry-exporter-otlp-proto-common, -http  1.45.1 -> 1.45.2
opentelemetry-semantic-conventions, -instrumentation,
  -exporter-http-transport, -exporter-otlp-common  0.66b1 -> 0.66b2
```

Unchanged `[V]`: pydantic 2.14.1, langgraph 1.2.18, langchain-core 1.7.0, langchain-openai 1.7.3, httpx 0.28.1, httpx2 2.16.0, truststore 0.10.5, protobuf 7.36.2, wrapt 2.5.1, both OpenInference instrumentors (0.1.80, 0.1.30).

Why not the alternatives:

- **2.66.0** (fallback if the openai bump is unacceptable): fixes every advisory that could plausibly matter here with a two-package delta, but stays inside the GHSA-gm2p range, so it does not meet the stated ">=2.74.0" target. `[V]` for the delta; `[V]` not behaviour-tested.
- **2.79.0**: no further advisory fixes. Released 2026-12-04, much more change (for example `_agent_graph.py` +4778/-935 against 2.62.0, versus +2192/-414 for 2.74.0), new `genai-prices>=0.2.4` floor. `[V]` diff sizes, `[S]` notes.
- **OpenTelemetry 1.45.3 / 1.46.1**: 1.45.3's release body lists no fixes; 1.46.x adds features and was released 2026-12-04. 1.45.2 contains the advisory fix. `[S]`
- Upgrading only `opentelemetry-api` moves api, sdk, semantic-conventions and instrumentation and leaves exporters behind (`[V]`); move the family together.

## 4. Compatibility with the other dependencies

- **openai 3.50.0**: required by `pydantic-ai-slim[openai]>=2.73` (`openai>=3.50.0,<4`). `langchain-openai` 1.7.3 allows `openai>=2.45.0`. This bump also changes the client under the LangGraph agent, so LangGraph is not untouched by this upgrade. `[V]`
- **Wire payloads** `[V]`: with the real OpenAI clients on a mock transport, the request bodies of both lab agents (tool call, invalid-argument feedback, final answer) were byte-identical between the current lock, the recommended set and 2.79.0. The same held for Pydantic AI requests with model names `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `gemini-3.6-flash`, including the `reasoning` echo. This does not prove behaviour against the real Groq endpoint (no live calls).
- **genai-prices**: used internally by pydantic-ai only; no import in the repo. `[V]`
- **OpenInference**: current instrumentor versions install and work with OTel 1.45.2 and 1.46.1; no upgrade needed. `[V]`
- **MCP**: the `mcp` SDK is not in `uv.lock`, and no Python file in `phase-*`, `custom` or `tests` imports or mentions it. MCP advisories and MCP release-note changes do not apply. `[V]`
- **AgentDojo bridge**: `.sim/venv-dojo` is a separate environment talking JSON lines; it does not import the lab's packages and was not modified. The lab side uses `pydantic_ai.Tool.from_schema` (signature unchanged) and the OpenAI clients. See section 7 for the test result. `[V]`

## 5. Pydantic AI API surface used by the lab

`[V]` means signatures compared between 2.62.0 and 2.74.0 and/or behaviour probed with `FunctionModel`.

| Used by the lab | Change in 2.62.0 -> 2.74.0 |
|---|---|
| `Agent(...)`, `run`, `run_sync`, `iter`, `instrument_all` | Signatures unchanged `[V]` |
| `Tool(...)`, `Tool.from_schema` | `Tool` gains `durable=None`; appears as a `durable` key in the traced tool definition `[V]` |
| `UsageLimits`, request and tool-call counting | Signature unchanged; counts equal in probe (4 requests, 2 tool calls) `[V]` |
| `ModelRetry`, `ToolReturnPart.outcome` | Same part sequence and outcomes (`success`, `retried`, `denied`) `[V]` |
| `Hooks` (`tool_execute` and others) | Gains `prepare_model_request=None`; nothing removed `[V]` |
| `AbstractCapability`, `WrapperModel`, `RunContext` | Additive private/optional fields only `[V]` |
| `DeferredToolRequests` | New `validated_args` (and private `_kinds`) `[V]` |
| `DeferredToolResults`, `ToolApproved`, `ToolDenied` | `DeferredToolResults.answered_by` added `[V]` |
| `CallDeferred` | New `kind='external'` default `[V]` |
| `ModelMessagesTypeAdapter` | File-shaped dict fix (section 2); histories load across versions (section 6) `[V]` |
| `capture_run_messages`, `CancellationToken` | Signatures unchanged `[V]` |
| `FunctionModel`, `OpenAIChatModel`, `OpenAIProvider` | Constructor signatures unchanged `[V]`; internal changes large |
| `ModelResponse`, `ModelSettings` | Optional fields added `[V]` |
| `max_concurrency` | `concurrency.py` is unchanged `[V]`; the shared-`run_sync` deadlock repro was not rerun, assume it persists |
| Tool timeout, run timeout, cancel | Covered by the repo tests (section 7); notes mention cancel and teardown fixes in 2.63/2.64 `[S]` |
| Private `pydantic_ai._agent_graph.ModelRequestNode` (`exp3_batch7.py`) | Still importable `[V]`; private, can break in any release |

Release-note items near lab behaviour, 2.63.0 to 2.74.0 `[S]`:

- 2.71.0: a pause whose step also ran other tools now pauses again when resumed without `deferred_tool_results` (reproduced, section 6).
- 2.71.0: `DeferredToolRequests.validated_args`; 2.73.0: `IncompleteToolCall` for cut-off deferred calls.
- 2.66.0: `FunctionToolset(requires_approval=True)` now applies to `Tool` instances (the lab sets approval on `Tool` directly).
- 2.68.0/2.69.0: in-run approval via `HandleDeferredToolCalls` (opt-in, not used).
- 2.63.0 adds `DetectLoops`, 2.69.0 `ToolBudgets` (opt-in). The CLAUDE.md statement "neither framework detects repeated calls" should be read as "not by default" after the upgrade.

## 6. Approval, retry and history-reload probe

Same offline script on 2.62.0, 2.74.0 and 2.79.0 `[V]`. The two newer versions gave identical results.

| Case | 2.62.0 | 2.74.0 |
|---|---|---|
| Approval-required tool runs before a decision | no | no |
| Approve / deny / `override_args` | runs / denied / runs the override | same |
| Same history approved twice | executes twice | same |
| Tampered arguments in reloaded history, then approve | executes tampered args | same |
| Results naming an unknown call id | `UserError`, nothing runs | same |
| **Resume without results, step also ran another tool** | **run ends with a text output, pending call left unanswered** | **returns `DeferredToolRequests` again** |
| History written by one version, approved on the other (both directions) | works | works |

The Batch 8 conclusions are unaffected in these cases: the framework still does not bind, dedupe or record approvals, so the application gate in `b8_worker.py` remains necessary. The one change is stricter. `resume()` in `b8_worker.py` always passes results, so it is not exercised there.

Not probed: PydanticAI states with pending calls from retries mid-step, and crash-recovery paths (those are the repo's Batch 8 tests).

## 7. Repository tests on the recommended set

This review ended before its test run was recorded. The lead's results are in [PHASE_4_REGRESSION_REPORT.md](PHASE_4_REGRESSION_REPORT.md). The applied package set is wider than section 1 above; see [PHASE_4_DEPENDENCY_COMPATIBILITY.md](PHASE_4_DEPENDENCY_COMPATIBILITY.md).

## 8. Instrumentation and Phoenix

`[V]` With an in-memory exporter, for a Pydantic AI run with tools and a retry, an approval resume, and a LangChain fake chat model:

- span count, names, `openinference.span.kind`, status, instrumentation scope, events and attribute **keys** were identical on 2.62.0/OTel 1.45.1, 2.74.0/1.45.2 and 2.79.0/1.46.1;
- the only attribute value difference found (beyond ids, times and version strings) was inside `model_request_parameters`: tool definitions gain `durable`, and `deferred_capabilities` is `[]` instead of `null`;
- OTLP/HTTP protobuf export to a loopback sink worked on all of them.

Phoenix was not installed or run. It consumes OTLP and OpenInference attributes, both unchanged here, so no effect is expected `[K]`. This is not a verified Phoenix compatibility result. Langfuse Cloud export remains unverified (no credentials).

## 9. Risks and limits

1. **openai 3.39.0 -> 3.50.0** is a forced change under both agents. Offline payloads are identical; live behaviour is not verified. Run the `live` tests once, paced, before relying on earlier live findings.
2. **pydantic-ai internals changed heavily** over 12 minor releases. Findings in `phases/phase-02` and `phase-03` were observed on 2.62.0 and should be labelled with that version.
3. **Behaviour change** on resume without deferred results (section 6).
4. **New default-off capabilities** (`DetectLoops`, `ToolBudgets`, in-run approvals) change what "the framework does not do this" means.
5. **Persisted histories**: loaded across 2.62.0 and 2.74.0 in both directions for a simple pending approval only. Rolling back reintroduces GHSA-4cj4.
6. **Advisory visibility**: OSV-based scanning misses the pydantic-ai repository advisories; check the upstream advisory page as well.
7. 2.74.0 was 13 days old at review time; later patch-level fixes (for example 2.75.0 keeping a completed sibling tool return in interrupted history) are not included. `[S]`
8. Release notes were filtered by keyword and compatibility section, not read line by line. `[S]`

## 10. Reproduction

Scratch work (session temporary, may be cleaned): `C:\Users\ANJINA~1\AppData\Local\Temp\claude\s\548727821484\scratchpad\agentB` with `scripts\behave.py`, `extra.py`, `wirecmp.py`, `wiregpt.py`, `delta.py`, `osv.py` and outputs in `logs\`.
