# Phase 6 Test Report

All runs offline: scripted models, a fake OTLP collector on 127.0.0.1, no `--run-live`, no live model call, no external telemetry. Windows 11, Python 3.12, `uv`.

## Full suite [V]

| Run | Command | Result |
|---|---|---|
| Baseline, HEAD `05fbb18`, before any Phase 6 code | `uv run pytest tests -q` | 717 passed, 17 skipped, 4 warnings, 622.40 s |
| After Phase 6, run 1 | same | **778 passed, 20 skipped**, 4 warnings, 730.57 s |
| After Phase 6, run 2 | same | **778 passed, 20 skipped**, 4 warnings, 702.42 s |

The difference is exactly `tests/phase_06` (64 tests: 61 run, 3 optional Phoenix tests skip without `LAB_PHOENIX_URL`). No earlier test was removed, skipped or changed in meaning. One existing test (`tests/security/test_dependency_security.py::test_instrumentation_still_produces_openinference_spans`) now also sets `LAB_NO_ENV_FILES=1` and `LAB_TRACE_EXPORT=off` in its child, and still asserts the same span tree. The 4 warnings are the pre-existing `create_react_agent` deprecations in `custom/`.

## Real Phoenix ingestion [V, run once]

`tests/phase_06/test_phoenix_optional.py` against Phoenix 22.2.0 started by `phase-06/phoenix_local.py` on 127.0.0.1:16007: **3 passed**. Each framework's run landed in its own project, read back via `GET /v1/projects/{name}/spans`, with one root `lab.agent_run`, every parent present, one trace id. Phoenix was stopped afterwards and the port was free. Not part of the default suite.

## Phase 6 tests

`tests/phase_06/test_telemetry_policy.py` (41): default off with keys present; invalid mode; 4 accepted and 14 rejected collector addresses; env files cannot set `LAB_TRACE_*`/`OTEL_*`/`LANGSMITH_*`/`PHOENIX_*` while ordinary settings still load; LangSmith forced off; redaction (bearer, `sk-`, env-secret values, `key=value`, user paths, AWS ids, JWT, truncation); stack trace drop and content-off drop; exporter fails closed; per framework in subprocesses: keys without opt-in send nothing, external needs the second switch and https, non-loopback local refused before export, local export ignores proxy variables and `OTEL_EXPORTER_OTLP_*` and leaks no canary (raw decompressed bytes and headers searched), resource has no host or command line, content capture positive control then capture off, redirect not followed; `live_gate` scrubs new switches; `trace_demo.py` exports nothing even with keys and both opt-in switches set and env files allowed.

`tests/phase_06/test_observability.py` (20): every span carries `session.id`, `lab.run_id`, `lab.framework`, `lab.experiment_id`, one connected tree; TOOL spans have a tool-call id; three concurrent threaded runs keep their ids apart; collector refused / 503 / hung leaves answer, tool records, error and exit code unchanged and exit within baseline + 8 s; failed tool keeps the partial trajectory and an ERROR tool span; LangGraph invalid tool call recorded, never executed, not converted, run `error` unchanged; root span marks it without raw arguments; Pydantic AI malformed JSON never runs the tool (`failed`); `traced_run` re-raises `KeyboardInterrupt` and returns the same `RunResult` object; a default run installs no tracer provider and imports no exporter.

## Fixed during the phase

- A redaction pattern without a label group raised inside `re.sub`, which (failing closed) would have dropped the whole span. Found in self-review, fixed, covered by `test_patterns_without_a_label_group_are_redacted_not_crashing`.
- LangGraph `tool_call.id`: setting it at `on_tool_start` found no span because OpenInference's tracer is registered after config callbacks; now attached at tool end.
- Pydantic AI overwrote `session.id` with its own conversation id at span end; the correlation processor now runs after the OpenInference processor and writes the lab id last.

## Not tested

Hard kill mid-export; streaming; async cancellation with export in flight; external Langfuse export (only its refusals); live model behaviour of any kind; Phoenix UI pages for traces and sessions (only REST read-back); egress beyond HTTP (DNS, raw sockets).
