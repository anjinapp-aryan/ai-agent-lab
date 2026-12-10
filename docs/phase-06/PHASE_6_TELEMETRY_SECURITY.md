# Phase 6 Telemetry Security

Evidence from `phase6-telemetry-security-analysis.md` (probes) and `tests/phase_06/` (regression). Scripted models only.

## Findings fixed

| Finding | Before | Now |
|---|---|---|
| Keys imply export | any `setup_tracing` caller exported prompts and tool data to Langfuse when both keys were set (`.env.dev` holds those names) | export needs `LAB_TRACE_EXPORT=external` **and** `LAB_TRACE_ALLOW_EXTERNAL=1` **and** https host; default `off` |
| Phase 5: `trace_demo.py` could load `.env.local` and export | yes | demo forces `LAB_NO_ENV_FILES=1`, `LAB_TRACE_EXPORT=off` (test with keys and opt-ins present: nothing exported) |
| Env files set policy | yes | `LAB_TRACE_*`, `LANGSMITH_*`, `LANGCHAIN_*`, `OTEL_*`, `OPENINFERENCE_*`, `PHOENIX_*` ignored when read from files |
| LangSmith uploads | any of 4 switches true | all four forced to `false` in `load_env`; `live_gate` also sets them |
| Proxy captures loopback export | yes | local exporter uses `trust_env=False` |
| `OTEL_EXPORTER_OTLP_HEADERS` leaks | yes | `OTEL_EXPORTER_OTLP_*` removed before exporter creation |
| Redirect reported as success | yes | redirects not followed; test: target receives 0 requests |
| Secrets, long content, stack traces in spans | exported raw | `RedactingExporter` on every mode |
| Pydantic AI ignores `OPENINFERENCE_HIDE_*` | yes | `LAB_TRACE_CAPTURE_CONTENT=0` drops input/output/message attributes at the exporter, both frameworks |
| Exit delay when collector down | several seconds | 1 s export timeout; test bound baseline + 8 s |
| Resource attributes | host, process info merged | `Resource({...})` only |

## Policy

- Default: nothing exported, no env-file influence, no network.
- `local`: only `http://<literal loopback IP>[:port]`. Rejected: `localhost`, `0.0.0.0`, private IPs, https, userinfo, paths, queries, IPv4-mapped IPv6, lookalike host names. The URL is rebuilt, not passed through.
- `external`: opt-in twice, https only. API keys never imply permission.
- Redaction (allowlist-free, pattern based): bearer/basic tokens, `sk-`/`pk-`/`gsk-`/`ghp_`-style keys, AWS key ids, JWTs, `key=value` secrets, values of any process environment variable whose name contains KEY, SECRET, TOKEN, PASSWORD, CREDENTIAL or AUTH, Windows and Unix user paths. Strings are cut at `LAB_TRACE_MAX_CHARS` (default 2000). `exception.stacktrace` is dropped, the message is kept. Failure to clean a span drops that span.
- Kept for diagnostics: span names and kinds, status, timing, tool names, ids, error messages (redacted), token counts, counts of calls by state.

## Windows environment behaviour [V]

An empty-string variable does not reliably override a value a child would otherwise load, and the tests therefore never rely on `""`. The kill switch is the non-empty value `LAB_TRACE_EXPORT=off` (also set by `driver.py`, `live_gate`, `trace_demo.py`). Child-process tests run real subprocesses with `LAB_NO_ENV_FILES=1`.

## Phoenix

Run with host `127.0.0.1`, `PHOENIX_TELEMETRY_ENABLED=false`, `PHOENIX_ALLOW_EXTERNAL_RESOURCES=false` (see `phoenix_local.py`). Phase 6 observed no outbound HTTP traffic from the server or UI [V]. DNS and raw sockets were not captured. Residual: a forged `Host` header is still accepted even with `PHOENIX_CSRF_TRUSTED_ORIGINS`, so a DNS-rebinding page could read loopback Phoenix. Do not browse untrusted sites while it runs. Authentication is off on loopback; Phoenix's gRPC port cannot be disabled (bound to loopback).

## Limits

- Redaction is pattern based. A secret in an unusual format that is not in the environment can pass. Content capture can be switched off completely.
- Console mode prints to stdout; anything captured by a terminal log is the user's responsibility.
- Not tested: hard kill mid-export, streaming responses, async cancel with export in flight.
- External export to Langfuse was never run in Phase 6 (no live calls, no external telemetry): the external path is tested only for its refusals.
