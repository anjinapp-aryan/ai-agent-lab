# Phase 6 Reuse Audit

Policy: REUSE, then ADAPT, then COMPOSE, then BUILD (`docs/reuse-policy.md`). Evidence: [V] verified this phase, [S] secondary, [K] memory. Details in the four analysis files in this directory.

| Capability | Decision | Source | Notes |
|---|---|---|---|
| Trace viewer, session/trace UI | REUSE | Arize Phoenix 22.2.0, Elastic License 2.0 | Optional, local, own environment via `uvx`. Not in `pyproject.toml` or `uv.lock`. [V] |
| LangGraph spans | REUSE | `openinference-instrumentation-langchain` 0.1.80 | Already a core dependency. [V] |
| Pydantic AI spans | REUSE | `openinference-instrumentation-pydantic-ai` 0.1.30 + `Agent.instrument_all()` | Already a core dependency. [V] |
| OTLP/HTTP transport | REUSE | `opentelemetry-exporter-otlp-proto-http` 1.45.2 | Same exporter reaches Phoenix. [V] |
| Phoenix client / otel / evals packages | REJECT | `arize-phoenix-client`, `-otel`, `-evals` | Not needed; `-otel`/`-client` carry an Apache-2.0 LICENSE but an ELv2 IP_NOTICE. REST read-back works with stdlib `urllib`. [V] |
| Span redaction | BUILD (small) | OTel SDK classes only | OpenInference `OPENINFERENCE_HIDE_*` is ignored by Pydantic AI and partial for LangChain; the SDK has no redaction processor. Record: `phases/phase-06/decision-record.md` DR-6.2. |
| Export policy and loopback validation | BUILD (small, in `tracing.py`) | stdlib `ipaddress`, `urllib.parse` | No library enforces "loopback only". |
| Run/session correlation | COMPOSE | OTel `SpanProcessor` + OpenInference `using_attributes` | One processor adds ids on both frameworks. Root span via the OTel API. |
| Tool-call id on LangGraph TOOL spans | ADAPT | LangChain callback + `LangChainInstrumentor().get_span` | Public OpenInference accessor. |
| Malformed tool-call diagnostics | ADAPT | LangGraph `AIMessage.invalid_tool_calls` | Field added to `RunResult`; no framework change. DR-6.3. |
| LangSmith | REJECT | LangChain's built-in tracing | Uploads prompts when any switch is true; forced off. |
| Langfuse Cloud | KEEP, gated | Phase 1 D2 | Now needs a second explicit switch. |
| Agent Beacon, AG-UI, Hindsight, Mem0, custom viewer | REJECT (out of scope) | Brief | Not started. |

## Phoenix facts [V unless marked]

- Licence: ELv2 for the server and `-evals`. Forbidden: offering it to third parties as a hosted service, circumventing licence keys, removing notices. Local single-user use is within the terms. Not legal advice.
- Advisories: OSV and `pip-audit` found none across the 146 resolved packages. CVE-2026-53998 (critical, fixed in 15.7.0) does not affect 22.2.0.
- Lock impact: adding it to the lab lock adds 96 packages and moves three pins. Hence the separate environment. `uv.lock` is unchanged by Phase 6.
- Compatibility: server needs OTel >= 1.45; lab pins 1.45.2. Python 3.12 is supported.
- Real ingestion: both lab agents landed all spans in a running Phoenix and were read back through `GET /v1/projects/{name}/spans` (`tests/phase_06/test_phoenix_optional.py`, run once this phase against Phoenix 22.2.0 on 127.0.0.1).

## Existing risks kept visible

- `anyio` 4.15.1, GHSA-g36m-r6gw-cj73 (Phase 4): still an open tracked exception, not claimed resolved. Not part of Phoenix's environment.
- No framework version was changed.
