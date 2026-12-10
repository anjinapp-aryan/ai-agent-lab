# Phase 6 observability: offline test plan (Agent D)

Date: 2026-12-09. Branch `phase-01`, HEAD `5af7373`. Windows 11, Python 3.12.10, pytest 9.1.1, pydantic-ai-slim 2.74.0, langgraph 1.2.18, opentelemetry-sdk / exporter-otlp-proto-http / proto 1.45.2, openinference-instrumentation-langchain 0.1.80, -pydantic-ai 0.1.30, protobuf 7.36.2.

Evidence: `[V]` observed in this session with scratch probes (scripted or mock-transport models, loopback sinks, no LLM call), `[S]` read from source, `[K]` from memory, **pending** = not observed.

This is a design. No test file was written and no repo code was changed. The observability layer did not exist when this was written, so section 3 states the contract the tests assume.

## 1. Baseline (before any Phase 6 code)

Offline suite at HEAD 05fbb18, clean tree: **717 passed, 17 skipped, 4 warnings in 622.40s** (`uv run pytest tests -q`). [V]

## 2. What the current code does (the facts the tests are built on)

### 2.1 Export and network

| # | Observation `[V]` | Consequence |
|---|---|---|
| E1 | `setup_tracing` exports as soon as both `LANGFUSE_*` keys exist. With fake keys and a loopback `LANGFUSE_OTEL_HOST`, one POST to `/api/public/otel/v1/traces` per run. | Keys alone are an opt-in today. The new layer must not inherit that. |
| E2 | In a temporary copy of `phase-01/` with a fake `.env.local`, running `trace_demo.py` directly exported (`exporter=langfuse`, 1 POST). With `LAB_NO_ENV_FILES=1`: `exporter=off`, 0 POSTs. | The surprise export of Phase 5 F4 is reproduced. |
| E3 | `LANGSMITH_TRACING`, `LANGCHAIN_TRACING_V2`, `LANGSMITH_TRACING_V2` and `LANGCHAIN_TRACING`, each `=true` with a fake key, made LangGraph try `api.smith.langchain.com` (blocked by the guard, run result unaffected). | A second export path that does not go through OpenTelemetry. |
| E4 | `LANGSMITH_TRACING=false` did **not** stop `LANGCHAIN_TRACING_V2=true`. | Setting one variable to false is not an off switch. |
| E5 | With the gate's environment (no key, `LANGSMITH_TRACING=false`, `LANGCHAIN_TRACING_V2=false`) plus an inherited `LANGSMITH_TRACING_V2=true`, 16 lookups of `api.smith.langchain.com` were still attempted. | Gap in `tests/live_gate.py` for a shell that has that variable. Whether a body would be accepted without a key was not tested. |
| E6 | With `HTTP_PROXY` set and no `NO_PROXY`, the export to a `127.0.0.1` URL went to the proxy; the target got nothing. With `NO_PROXY=127.0.0.1,localhost` it went direct. | Validating the URL as loopback is not enough. |
| E7 | A loopback collector answering 307 to `http://192.0.2.1:9` caused no non-loopback attempt. | Keep as a regression test. |
| E8 | `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_TRACES_EXPORTER=otlp` without keys: 0 requests. `OTEL_SDK_DISABLED=true` with keys: 0 requests (the function still returns `langfuse`). | |

### 2.2 Unavailable collector (extra time between the end of the run and process exit)

| Target | Exit delay `[V]`, one sample each |
|---|---|
| No export (baseline) | 0.30 s |
| Working loopback collector | 0.25-0.33 s |
| Refused, `127.0.0.1` | 9.5 s |
| Refused, `localhost` | 11.1 s |
| Accepts, never answers in time | 10.4 s |
| Always 503 (4 POSTs) | 6.9 s |
| Refused, `OTEL_EXPORTER_OTLP_TRACES_TIMEOUT=1` | 1.4 s |

The run itself took 0.01-0.02 s in every case and returned the same result. Failures print "Failed to export spans batch ..." on stderr and exit code stays 0. So the layer needs its own short export timeout; the default is not "bounded" in any useful sense.

### 2.3 Spans per scenario

Default content capture, in-memory exporter. LG = LangGraph, PA = Pydantic AI.

| Scenario | LG | PA |
|---|---|---|
| One tool round | 9 spans, 1 trace. Root `LangGraph` CHAIN; `agent` AGENT, `tools` CHAIN under root; LLM under `agent`; TOOL `add` under `tools` | 4 spans. Root `invoke_agent agent`; two `chat ...` LLM and `execute_tool add` TOOL, all direct children |
| Tool raises (default handling) | TOOL ERROR with `exception` event; root OK; `RunResult.error` None | TOOL ERROR; root ERROR; `error` set; call is `requested` |
| Invalid argument types | TOOL ERROR (body did not run) | TOOL ERROR (body did not run) |
| Unknown tool name | **no TOOL span**, all OK | **no TOOL span**, all OK |
| Malformed JSON arguments (wire) | **no TOOL span**, all OK, `tool_calls` empty, `final_text` empty, no error. Raw text only in span content | TOOL ERROR, call `failed`, run recovers |
| Model raises | root, `agent`, LLM all ERROR (3 spans) | root and LLM ERROR (2 spans) |
| Step limit | 44 spans, root ERROR | 17 spans, root ERROR |
| HTTP 500, 500, 200 (`max_retries=2`) | 3 HTTP requests, **1 LLM span**, `llm_calls` 1, the 500 text is in no span | same |
| Two tools in one response | both TOOL under `tools` | both TOOL under root |
| Cancel while an async tool runs | **no TOOL span for the cancelled call**; `tools` and root ERROR | TOOL ERROR; **root OK** |

Consequences for assertions: a TOOL span does not prove the body ran; no TOOL span does not prove nothing was requested; root OK does not prove success; span counts are not HTTP attempt counts. Side effects are read from the business system, as before.

Timestamps: on this machine sorting by `start_time` listed children before parents (coarse Windows clock). Tests must use span ids and parent ids, never start-time order.

### 2.4 Correlation and isolation

- `[V]` LG has no `session.id` by default. `openinference.instrumentation.using_session` sets it on all 9 spans; the next run outside the block has none.
- `[V]` PA sets `session.id` itself, from a fresh `gen_ai.conversation.id` per run, and this **overrides `using_session`**. `Agent.run_sync(conversation_id="CONV-1")` gives `session.id=CONV-1`. `pa_agent.run` does not expose that argument, so the layer needs an optional argument (default off) or a span processor.
- `[V]` 8 threads, each run held at a barrier inside its tool: 8 traces of 9 (LG) / 4 (PA) spans, no orphan, no foreign question marker. On LG each trace kept its own session id; on PA each kept its own generated id.
- `[V]` After a run, and after a cancelled run, the current span is invalid and the next run is a new root.
- `[V]` A run inside a caller's span joins that trace (1 trace, run spans + 1). This is intended OTel behaviour; test it so it stays deliberate.

### 2.5 Content leakage

Canaries in the question, answer, tool arguments and exception messages appear in attributes, `exception.message`, `exception.stacktrace` and status description by default `[V]`. API key and a custom header of the wire client were not in spans `[V]`.

| Masking tried `[V]` | Question / args / answer | Exception text |
|---|---|---|
| LG, `OPENINFERENCE_HIDE_INPUTS/OUTPUTS/INPUT_MESSAGES/OUTPUT_MESSAGES=true` | hidden | **still exported** |
| PA, same variables | **question still exported** (`input.value`, `pydantic_ai.all_messages`, ...) | not checked under these |
| PA, `InstrumentationSettings(include_content=False)` | hidden | hidden |

So there is no single switch for both frameworks. Whatever the layer uses must be tested on the raw wire bytes for both.

## 3. Assumed contract (to confirm with the implementer)

The tests bind to the layer in one place only (`obs_child.py`: `enable(framework, endpoint, ...)`, `shutdown()`), so the API can be anything.

1. Off unless explicitly opted in. Credentials, env files and `OTEL_*` variables are not an opt-in.
2. Only loopback endpoints are accepted; anything else is refused before an exporter exists.
3. Proxy variables do not affect the export (E6).
4. Opting in does not enable, and disabled mode does not permit, LangSmith export (E3-E5).
5. Content capture is off by default.
6. Telemetry never changes `RunResult`, the requests sent to the model, or the exit code.
7. Export failure costs at most a few seconds at shutdown (proposed: 1 s export timeout, test bound 5 s over baseline).
8. A caller can give a session id that works the same on both frameworks.
9. With the layer unused, the Phase 1 agents are unchanged.

Decisions needed before the tests can be exact:

| Decision | Recommendation |
|---|---|
| How is opt-in expressed? An env var is inherited by every child (`b8_worker`, `trace_demo`, the AgentDojo bridge). | Explicit argument or CLI flag; if an env var, test and document the inheritance. |
| Opted in but a dependency or the collector is missing: raise or continue? | Missing package: clear error at `enable`. Unreachable collector: continue, one warning. |
| Is `localhost` accepted, or only literal `127.0.0.1` / `::1`? | Literals plus the exact name `localhost`. |
| Does the layer replace `setup_tracing`? | Keep `setup_tracing` behaviour for existing tests; the new "off by default" tests target the new entry point. If E2 is to be fixed in `trace_demo.py`, test 6.3 covers it. |

## 4. Layout and pytest interaction

```
tests/phase_06/
  obs_collector.py        fake OTLP/HTTP collector
  obs_child.py            child entry point; the only code that binds to the layer
  obs_run.py              parent helpers: clean env, run child, read JSON result and guard log
  netguard/sitecustomize.py
  test_obs_spans.py
  test_obs_isolation.py
  test_obs_export.py
  test_obs_security.py
  test_obs_phoenix.py
```

Verified in a throwaway tree that mimics the repo (no `__init__.py`, rootdir/prepend import mode, `pythonpath = tests`) `[V]`:

- **No `tests/phase_06/conftest.py`.** It takes the module name `conftest`; `tests/security` then imported the Phase 6 one and failed, both in a full run and with only `phase_06` + `security`. (`phase_06` sorts before `security`.) Same rule as for `tests/conftest.py`.
- Two test files with the same basename in different folders: collection error. Hence the `test_obs_` prefix.
- A sibling helper (`import obs_collector`) resolves because pytest inserts the test file's folder in `sys.path`, in a full run and for a single file. Helper names are therefore global: keep the `obs_` prefix. No duplicate of these names exists in `tests`, `phase-0*` or `custom`.
- `--import-mode=importlib` fails already for this layout; do not rely on it.
- `pyproject.toml` needs no change. `netguard/` is reached only through the child's `PYTHONPATH` and holds no tests.
- Scripted models: `from lab2 import scripted` (it loads the Phase 1 conftest under another name), not `import conftest`. In a `-c` child, put `phase-02/common` and `phase-01/common` on the path.
- Fixtures shared between files live in `obs_run.py` and are imported by name.
- If `phase-06/` code is added, its directory goes in `pythonpath`; module names there must not collide either (`tracing` is already `lab_common.tracing`).

## 5. Test infrastructure

### 5.1 Process isolation: subprocess

`set_tracer_provider` can be set once per process, `LangChainInstrumentor` and `Agent.instrument_all()` are process-global, and `test_dependency_security.py` already uses a child for this reason `[S]`. A fixture that "uninstruments" would still leave the provider in place.

Rule: **the pytest process never enables telemetry.** Anything that does runs in a child. Pure functions (URL validation, redaction, env filtering) are tested in-process.

To keep cost down, one module-scoped fixture per framework starts one child that runs the whole scenario matrix, clears the in-memory exporter between scenarios and writes JSON (ids, parent ids, names, kind, status, event names, attributes, `RunResult`). Many small tests assert on that JSON. A scenario that fails inside the child is recorded as its own error, so one failure does not mask the others.

Child start with imports and instrumentation costs 2.1-2.6 s `[V]`.

### 5.2 Child environment

Start from `os.environ` and **remove** every `OTEL_*`, `LANGFUSE_*`, `LANGSMITH_*`, `LANGCHAIN_*`, `OPENINFERENCE_*`, `PHOENIX_*`, provider variables and `*_PROXY`; then set `LAB_NO_ENV_FILES=1`, `PYDANTIC_AI_NO_BANNER=1`, `PYTHONIOENCODING=utf-8`, the guard variables and the fakes the test wants. Remove, do not blank: on Windows an empty value set from Python is not inherited by a child started with `env=None` (Phase 5 F6). Pass `env=` and `timeout=` always.

### 5.3 Fake collector

`ThreadingHTTPServer` on `127.0.0.1:0` in the parent; `opentelemetry-proto` is installed (a dependency of the HTTP exporter) and `ExportTraceServiceRequest.FromString` decoded the lab's spans `[V]`. Record path, headers (compare case-insensitively), and the raw body after gzip/deflate. Offer: `status`, `delay`, redirect target, and `do_CONNECT`/absolute-URI handling so the same class serves as a fake proxy. Handler threads daemon, `shutdown()` and `server_close()` on exit. A dead endpoint is a bound-then-closed port. Bind to `127.0.0.1` only, never `0.0.0.0`.

### 5.4 Network guard

`netguard/sitecustomize.py` on the child's `PYTHONPATH` (the venv has none of its own `[V]`), active when `LAB_NET_LOG` is set:

- `sys.addaudithook` on `socket.connect`, `socket.getaddrinfo`, `socket.sendto`: non-loopback host is logged and raises.
- **Windows asyncio needs a second hook.** The Proactor loop's connect raised no audit event: the first version let `open_connection` try `192.0.2.1`. Also wrap `asyncio.windows_events.IocpProactor.connect`. With that, sync connect, `connect_ex`, DNS, Proactor and Selector were all blocked `[V]`.
- Writes a `.armed` marker per PID.
- Proposed addition (**pending**): audit `open` and fail on any `.env*` file under the real repo root, which proves no env file was read without reading one.
- Optional import blocker: a `meta_path` finder that raises `ModuleNotFoundError` for prefixes in `LAB_BLOCK_IMPORTS` (**pending**).

Rules: assert on the **log**, not on exceptions (exporters swallow them); every guard test first asserts the `.armed` marker; one positive-control test makes a sync and an async attempt to `192.0.2.1` and expects both in the log. Grandchildren inherit the guard through the environment.

Limits: no native-code networking, no Proactor UDP, nothing started with `-I`, `-E`, `-S` or from another venv (AgentDojo). State this in the report instead of "no egress".

## 6. Test cases

`both` = parametrized over LangGraph and Pydantic AI. Expected values come from section 2 unless marked pending.

### 6.1 `test_obs_spans.py` (matrix child per framework)

| Test | Assertion |
|---|---|
| span creation (both) | one trace; exactly one root; AGENT, 2 LLM, 1 TOOL kinds present; every span ended with `end >= start` |
| parent/child (both) | every non-root parent id is in the set; TOOL's parent is `tools` (LG) / root (PA); LLM under `agent` (LG) / root (PA). Assert the relations, not the total count |
| tool and result | TOOL span has tool name, arguments, result when content is opted in; none of the three values when not |
| LLM/tool linkage | the tool-call id in the LLM output equals the one on the tool side (LG tool span id attribute: pending) |
| failed tool (both) | TOOL ERROR with an `exception` event; LG root OK with `error` None; PA root ERROR with `error` set |
| invalid arguments | TOOL ERROR and a body counter stays 0 |
| unknown tool | no TOOL span; the request is visible in `RunResult.tool_calls` as `failed` |
| malformed JSON args (wire) | LG: no TOOL span, no ERROR anywhere (documents the known gap); PA: TOOL ERROR |
| model failure | LLM and root ERROR; no TOOL span |
| multiple requests | 3 tool rounds give 4 LLM and 3 TOOL spans in one trace |
| framework retries | PA validation retry and LG `retry_policy` on a tool node: one span per attempt (PA validation: 2 LLM spans `[V]`; `retry_policy`: pending) |
| HTTP retries (wire) | 3 requests, 1 LLM span, `llm_calls` 1 |
| parallel tools | two sync tools meet at a `threading.Barrier(2, timeout=10)` (proves overlap without a clock); two TOOL spans, same parent, neither parent of the other |
| partial evidence: limit | root ERROR; completed TOOL spans kept; their number equals the tool-side counter |
| partial evidence: parallel failure | one tool raises while a sibling is held by an event; assert only what events fix. A missing sibling span is not evidence it did not run |
| partial evidence: hard kill | child `os._exit` inside a tool after a flush: earlier ended spans at the collector, the in-flight span absent. Without the flush, record what arrives (pending) |
| cancellation | LG (`async_model=True`, `ainvoke`): root ERROR, no TOOL span. PA (`Agent.run`): TOOL ERROR, root OK. These pin observed behaviour; an instrumentation upgrade should fail them |

### 6.2 `test_obs_isolation.py` (child)

| Test | Assertion |
|---|---|
| session correlation (both) | caller's session id on every span of the run; a following run without one does not carry it. PA fails at HEAD without a layer change (2.4) |
| independent runs | two runs: different trace ids, no shared span ids, no canary of run A in run B |
| concurrent threads | 8 runs held at a barrier: 8 complete trees, one session each, no foreign marker |
| concurrent asyncio | the same with `asyncio.gather` on one loop (pending) |
| no context leakage | current span invalid after success, failure and cancel; next run is a root; session and baggage empty |
| ambient parent | run inside a caller span shares its trace |
| enable twice / other framework | second `enable` neither duplicates spans nor silently drops them (pending; the SDK refuses a second global provider `[K]`) |

### 6.3 `test_obs_security.py`

All with guard armed and, where an export could happen, a loopback collector as the bait destination. "No export" means: 0 collector requests **and** empty guard log.

| Test | Assertion |
|---|---|
| guard positive control | sync and Proactor attempts logged |
| default is off (both) | fake `LANGFUSE_*` with a loopback host: no export. Same with `OTEL_EXPORTER_OTLP_*` and `PHOENIX_COLLECTOR_ENDPOINT` set |
| LangSmith, parametrized over the four tracing variables | fake key + variable true: no attempt in the log. **Fails today** for the current agents (E3-E5), so it is a requirement on the layer, and `live_gate` needs the two missing variables |
| env-file surprise | copy `phase-01/` and `tests/phase_01/conftest.py` to `tmp_path`, write a **fake** `.env.local` there pointing at the collector, run the entry script directly without `LAB_NO_ENV_FILES`: 0 requests. Today 1 (E2). Never write in the real repo root and never open real env files |
| subprocess inheritance | an opted-in child starts a grandchild with `env=None` and one with `env={**os.environ}`; neither exports unless the contract says so |
| loopback validation (in-process) | accept `http://127.0.0.1:6006`, `http://[::1]:6006`, `http://localhost:6006`. Reject: public and LAN hosts, `0.0.0.0`, `127.0.0.1.example.com`, `localhost.example.com`, `http://127.0.0.1@example.com`, any userinfo, `[::ffff:8.8.8.8]`, `127.1`, `2130706433`, non-http scheme, no scheme, empty, embedded whitespace or newline. No DNS lookup during validation |
| validation is enforced | `enable("https://cloud.example.invalid")` raises and the guard log is empty |
| proxy bypass | `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` = fake proxy: proxy gets 0, collector gets the spans. Today fails (E6) |
| redirect | collector answers 307 to `192.0.2.1`: nothing logged |
| `OTEL_*` override | `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` pointing elsewhere does not move or add a destination |
| canaries, default (both) | unique canaries in question, system-visible context, tool argument (string and number), tool result, tool exception, model exception, final answer, API key, custom header, `LANGFUSE_SECRET_KEY`, an unrelated env var, and a file path with a user name. Search the **raw decompressed bytes** of every request, which covers names, attributes, events, status and resource. Header values too |
| canaries, positive control | with content capture opted in, the question canary is present. Without this the previous test can pass on an empty export |
| resource attributes | no host user, command line or env values in the resource (`OTEL_RESOURCE_ATTRIBUTES` merging `[K]`, pending) |
| disabled = identical (both) | run the same wire script with telemetry off, on, and on with a dead endpoint: equal `RunResult` (call ids normalised) and equal request bodies from `lab2.wire` |
| disabled = inert | after a default run: global provider still the proxy provider, no instrumentor active, no exporter module imported |

### 6.4 `test_obs_export.py`

| Test | Assertion |
|---|---|
| ingestion by the fake collector (both) | POST to the expected path; decoded span names and parent ids match the in-memory tree |
| collector refused, hung, 503 | result identical, exit code 0, run duration under 2 s over baseline, **exit delay under 5 s over baseline** (parent `time.perf_counter` from a "run done" line to process exit). Today fails (2.2) |
| no secret in failure output | stderr of the failed export holds no key or canary |
| optional deps absent, disabled | with `openinference` and the OTLP exporter blocked, a default run works and imports neither |
| optional deps absent, enabled | behaviour per decision in section 3. Do not block all of `opentelemetry`: pydantic-ai needs its API package `[S]` |
| existing contract | keep `test_instrumentation_still_produces_openinference_spans` unchanged and passing |

### 6.5 `test_obs_phoenix.py` (optional)

- Skip unless `LAB_PHOENIX_URL` is set. No default, no autodetect, never start Phoenix. A non-loopback value **fails**, it does not skip. The name is not scrubbed by `live_gate`.
- Send one run per framework to `<url>/v1/traces` with a unique marker, then read it back through Phoenix's REST API on the same URL and compare span count and parent links. The exact route and project attribute are `[K]` and must be confirmed against the installed version before writing the assertion.
- Phoenix is not installed in the lab venv `[V]` and is ELv2 (audit). Do not add it to the lab dependencies for this. Phase 6 ingestion into a real Phoenix is **pending**; the earlier L5 result is in `docs/research/`, not re-verified here.

## 7. Cost and flakiness

- Estimate (not measured): 2 matrix children, 2 isolation children, about 20 security/export children at 2-5 s each, so roughly 60-90 s on top of the current suite. Parametrizing security tests over both frameworks only where behaviour differs keeps it there.
- Only wall-clock assertion: the exit-delay bound. Keep a wide margin and compare with a baseline child measured in the same test.
- Use barriers and events with timeouts, never sleeps, for ordering.
- Run serially; no `pytest-xdist`.
- `BatchSpanProcessor` is asynchronous: call `force_flush` / `shutdown` before reading, and use `SimpleSpanProcessor` for the in-memory exporter.

## 8. Limits of this plan

- Probes were single runs on one machine, with scripted or mock-transport models. They say nothing about live model behaviour.
- Delays in 2.2 are one sample each and were measured while the baseline suite was running.
- Not probed: streaming, async concurrent runs, PA `ModelRetry`, LG `retry_policy` spans, hard kill, import blocking, `.env` open auditing, a real Phoenix, metrics or logs signals.
- The AgentDojo bridge and Batch 8 workers run outside this guard's coverage unless started with the same environment.
