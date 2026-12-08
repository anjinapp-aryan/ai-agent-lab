# Phase 4 dependency compatibility

Date: 2026-12-08. Evidence: `[V]` observed in this phase, `[S]` upstream text. Candidate analysis is in [dependency-compatibility-review.md](dependency-compatibility-review.md); this report records what was applied.

## 1. Changes

`pyproject.toml`:

- `pydantic-ai-slim[openai]` floor `>=2.62` to `>=2.74`
- `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-http` floors `>=1.45` to `>=1.45.2`
- new `[tool.uv] constraint-dependencies`: `pydantic>=2.14.2`, `httpx2>=2.18.0`, `websockets>=17.4`

`uv.lock`, 18 packages changed, none added or removed (73 resolved) `[V]`:

| Package | From | To | Why this version |
|---|---|---|---|
| pydantic-ai-slim, pydantic-graph | 2.62.0 | 2.74.0 | smallest release outside every advisory range |
| openai | 3.39.0 | 3.50.0 | floor required by pydantic-ai 2.74.0 |
| genai-prices | 0.1.13 | 0.2.3 | floor required by pydantic-ai 2.74.0 |
| opentelemetry api, sdk, proto, otlp-proto-common, otlp-proto-http | 1.45.1 | 1.45.2 | advisory fix; family moved together |
| opentelemetry semantic-conventions, instrumentation, exporter-http-transport, exporter-otlp-common | 0.66b1 | 0.66b2 | companion beta releases |
| pydantic | 2.14.1 | 2.14.2 | advisory fix |
| pydantic-core | 2.50.1 | 2.50.2 | required by pydantic 2.14.2 |
| httpx2, httpcore2 | 2.16.0 | 2.18.0 | advisory fix |
| websockets | 17.3 | 17.4 | advisory fix |

Unchanged: langgraph 1.2.18, langchain-core 1.7.0, langchain-openai 1.7.3, httpx 0.28.1, anyio 4.15.1, both OpenInference instrumentors.

Latest releases (for example pydantic-ai 2.79.0, OpenTelemetry 1.46.1) were not taken: they add change without fixing further advisories.

## 2. How the lock was produced

```
uv lock --upgrade-package <name>==<version> ...   # one flag per package in the table
uv lock --check
uv sync --frozen
```

No manual lockfile edit. A bare `uv lock` after raising the floors would move to the latest releases.

## 3. Compatibility findings

| Area | Finding |
|---|---|
| Request payloads | Both agents' request bodies (tool call, invalid arguments, final answer), and Pydantic AI requests for three model names, are byte-identical before and after, using the real clients on a mock transport `[V]` |
| LangGraph | Version unchanged, but its OpenAI client moved to 3.50.0. Tests pass apart from the pre-existing failures `[V]` |
| Pydantic AI exceptions | **Changed**: an empty response with `finish_reason="length"` now raises `OutputTokenLimitExceeded`, a subclass of `UnexpectedModelBehavior` `[V]`. `except UnexpectedModelBehavior` still catches it; code comparing the class name does not |
| Pydantic AI resume | **Changed**: resuming a pause without results, when the same step also ran another tool, now returns `DeferredToolRequests` again instead of ending with text `[V]` agent probe. This is stricter. The lab's `resume()` always passes results |
| Pydantic AI sync siblings after a failure | **Changed in frequency**: with `run_sync`, a sibling tool of a failing call sometimes never takes effect, 5.1% of runs before and 18.1% after (950 runs each) `[V]`; see the [regression report](PHASE_4_REGRESSION_REPORT.md) section 6 |
| Persisted approval state | Pauses written by the old versions resume on the new ones, both frameworks `[V]` |
| Spans | Six scripted scenarios: same span names, parents, status, scopes, events and attribute keys. The only value change after masking ids and times is that Pydantic AI tool definitions in `model_request_parameters` gain `"durable": null` `[V]` |
| OpenInference | Current instrumentor versions work with OpenTelemetry 1.45.2 `[V]` |
| AgentDojo bridge | `.sim/venv-dojo` not touched; Batch 9 results unchanged `[V]` |
| MCP | No MCP SDK in the lock and no MCP code in the lab `[V]` |
| New opt-in framework features | Pydantic AI now ships loop detection and tool budgets, off by default `[S]`. Statements such as "neither framework detects repeated calls" mean "not by default" from this version |

## 4. Not verified

- **No live model call was made.** The `openai` client bump is verified offline only.
- Phoenix was not installed or run. No compatibility claim is made beyond the unchanged OTLP and OpenInference attributes.
- Langfuse Cloud export was not exercised (no credentials).
- Findings in `phases/phase-02` and `phases/phase-03` were observed on pydantic-ai 2.62.0; those documents were not rewritten.
- Rolling back the upgrade reintroduces the advisories, including the history-reload issue.
