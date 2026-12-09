# Phase 6: telemetry and data-export security analysis (Agent B)

Base: branch `phase-01`, HEAD `5af7373`, Windows 11, Python 3.12.10.
Versions: opentelemetry-sdk / OTLP-HTTP exporter 1.45.2, langchain-core 1.7.0, langsmith 0.14.13, pydantic-ai-slim 2.74.0, openinference-instrumentation-langchain 0.1.80, -pydantic-ai 0.1.30, requests 2.34.2.

Evidence: `[V]` observed in this session, `[S]` read from installed or repo source, `[K]` from memory.

Method: scripted models and fake canaries only. Env files disabled (`LAB_NO_ENV_FILES=1`); no env value was read (variable names only). No model call. All sends went to loopback fake servers; a Python-level socket guard blocked everything else. The guard does not see native-code networking. It blocked one thing: with `LANGSMITH_RUNS_ENDPOINTS` set, the LangSmith client also tried to resolve `api.smith.langchain.com`. No repository code was changed. The code in section 5 is a scratch prototype that was run, not applied.

## 1. Main findings

| # | Finding | Evidence |
|---|---|---|
| T1 | `setup_tracing` exports to Langfuse whenever both keys are present, from the shell or from an env file. Nothing asks for export. By variable name only, `.env.dev` holds `LANGFUSE_*` keys and `.env.local` does not (values not read), so `APP_ENV=dev` plus any traced script is the live case here. | `[S]` |
| T2 | LangSmith is a second, independent export path. It needs no lab code: one variable makes any LangGraph run upload the full prompt and outputs. It also sends with no API key set. | `[V]` |
| T3 | Spans carry the system prompt, user prompt, tool arguments, tool results, final answer, tool descriptions, exception messages and stacktraces, in both frameworks. | `[V]` |
| T4 | `OPENINFERENCE_HIDE_*` has no effect on the Pydantic AI spans. On LangChain it leaves exception text (event and status) and `tool.description`. It is not a redaction boundary. | `[V]` |
| T5 | A loopback export goes through `HTTP_PROXY` / `ALL_PROXY` when no `NO_PROXY` covers it, with the `Authorization` header and the spans. | `[V]` |
| T6 | A netrc entry for the host replaces the exporter's explicit `Authorization` header. | `[V]` |
| T7 | `OTEL_EXPORTER_OTLP_HEADERS` is merged into the lab's requests, so a token meant for another collector would be sent to Langfuse or Phoenix. | `[V]` |
| T8 | The exporter does not follow redirects, but reports `SUCCESS` for 301/302/307/308. Spans are lost silently. | `[V]` |
| T9 | `tracing.py` adds the exporter processor before `OpenInferenceSpanProcessor`. With a synchronous processor (console mode) the exporter sees no OpenInference attributes. With `BatchSpanProcessor` it is a race. | `[V]` simple processor, `[S]` batch |
| T10 | `live_gate.py` does not block `LANGSMITH_TRACING_V2=true` from the shell: the upload happens. A shell `LANGCHAIN_TRACING=true` plus the gate's values makes every LangChain run raise `RuntimeError`. | `[V]` |
| T11 | Exception stacktraces include absolute paths, some under the user profile directory (3 of 105 frames in one run). | `[V]` |
| T12 | Export variables loaded from an env file can opt in by themselves, and `run_eval.py` loads env files (line 23) before `setup_tracing` (line 33), so a snapshot taken inside `setup_tracing` is too late. | `[S]` |

## 2. Export path inventory

### 2.1 Lab tracing (`lab_common/tracing.py`)

| Mode | Trigger today | Destination |
|---|---|---|
| langfuse | `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` | `LANGFUSE_OTEL_HOST` or `https://cloud.langfuse.com`; scheme and host not validated |
| console | `TRACE_CONSOLE=1` and no keys | stdout, full content. `.env.local.example` ships `TRACE_CONSOLE=1` |
| off | otherwise | none (instrumentation is still installed) |

`APP_ENV=prod` raises without keys, so prod implies export. `[S]`

Callers `[S]`:

| Caller | When | Note |
|---|---|---|
| `lg_agent.py:109`, `pa_agent.py:78` | `__main__` | always, then a live model call |
| `run_eval.py:33` | `--trace` | `--trace` without `--only` instruments LangChain only |
| `trace_demo.py:28` | always | documented as needing no key (Phase 5 F4) |
| `experiments.py:196` | `timeout-trace` | |
| `phase-02/exp_batch2.py:347` | `trace` | |
| `tests/security/test_dependency_security.py` | subprocess of `trace_demo.py` | blanks the keys with `env={**os.environ, ...}` |
| `driver.py quick` | runs `trace_demo.py` | sets `LAB_NO_ENV_FILES=1`; shell keys still export |

### 2.2 LangSmith (through langchain-core)

Enablement is `get_env_var("TRACING_V2", default=get_env_var("TRACING")) == "true"`, each looked up as `LANGSMITH_*` then `LANGCHAIN_*`, lru-cached on first use (`langsmith/utils.py`). `[S]`

| Setting (against a loopback endpoint, LangGraph run) | Uploaded |
|---|---|
| nothing | no `[V]` |
| `LANGSMITH_TRACING`, `LANGSMITH_TRACING_V2`, `LANGCHAIN_TRACING_V2` or `LANGCHAIN_TRACING` = `true` | yes, canary prompt in body `[V]` |
| value `TRUE` or `1` | no `[V]` |
| tracing on, no API key | yes `[V]` |
| `LANGSMITH_OTEL_ENABLED=true` alone | no `[V]` |
| `LANGSMITH_TRACING_MODE=otel` + `OTEL_EXPORTER_OTLP_ENDPOINT` | yes, OTLP to `<endpoint>/v1/traces`, with `x-api-key` `[V]` |
| `LANGSMITH_RUNS_ENDPOINTS` (JSON replicas with their own keys) | yes, to the replica; default host also attempted `[V]` |
| profile file (`LANGSMITH_CONFIG_FILE`, default under the home directory) supplying URL and key | yes, with tracing on `[V]` |
| `LANGSMITH_HIDE_INPUTS` + `_OUTPUTS` | uploads, prompt canary absent `[V]`; errors and metadata not checked |
| Pydantic AI run with tracing on | nothing `[V]` |

Other routes `[S]`: `LANGSMITH_ENDPOINT`/`LANGCHAIN_ENDPOINT` redirect the upload; code can force it with `tracing_context(enabled=True)` or `langsmith.configure(enabled=True)`; `langsmith` registers a pytest plugin that acts on `langsmith`-marked tests (the lab has none). `LANGCHAIN_HANDLER` or `LANGCHAIN_TRACING` without v2 raises (`callbacks/manager.py:2503`).

### 2.3 OpenTelemetry SDK and OTLP/HTTP exporter

| Variable or mechanism | Effect on the lab's exporter | Evidence |
|---|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT`, `_TRACES_ENDPOINT` | ignored when `endpoint=` is passed. Without it they apply; default `http://localhost:4318/v1/traces` | `[V]` |
| `OTEL_EXPORTER_OTLP_HEADERS`, `_TRACES_HEADERS` | merged; explicit headers win on the same name | `[V]` |
| `..._CERTIFICATE`, `..._CLIENT_KEY`, `..._CLIENT_CERTIFICATE` | change TLS trust and client identity (explicit arguments win) | `[S]` |
| `..._TIMEOUT`, `..._COMPRESSION` | honored | `[S]` |
| `OTEL_PYTHON_EXPORTER_OTLP_HTTP_(TRACES_)CREDENTIAL_PROVIDER` | loads a `requests.Session` from an entry point, unless `session=` is passed. None installed | `[S]` |
| `OTEL_EXPORTER_OTLP_*PROXY` | no such handling found in the installed exporter | `[S]` |
| `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY` | honored by `requests`, loopback included (T5) | `[V]` HTTP and ALL |
| Windows registry proxy | `requests` falls back to `urllib.request.getproxies()` | `[K]` |
| netrc / `NETRC`, `REQUESTS_CA_BUNDLE` | honored while `trust_env` is true (netrc `[V]`, CA bundle `[K]`) | |
| `session.trust_env=False` | stops proxy and netrc effects | `[V]` |
| redirects | `allow_redirects=False`; 3xx counted as success (T8) | `[V]` |
| `OTEL_SDK_DISABLED=true` | no spans at all | `[V]` |
| `OTEL_RESOURCE_ATTRIBUTES`, `OTEL_EXPERIMENTAL_RESOURCE_DETECTORS=process,host,os` | with `Resource.create`, adds arbitrary pairs, host name, host id, pid, executable and interpreter paths (contain the user name) | `[V]` |
| `OTEL_PYTHON_TRACER_PROVIDER` | used only when nothing called `set_tracer_provider`; the lab's call wins. An unknown name makes a plain `get_tracer_provider()` raise | `[V]` |
| `opentelemetry-instrument` CLI | installed; could auto-load the LangChain instrumentor entry point. No distro package is installed. Not run | `[S]` |

### 2.4 Framework instrumentation

- Without `setup_tracing`: provider is a proxy, `Agent._instrument_default` is `False`, LangChain is not instrumented. `[V]`
- Pydantic AI imports no `logfire` and calls no `logfire.configure()` on this path; only `logfire_api` (a shim that forwards to `logfire` if installed, which it is not) and an optional Temporal plugin. `[S]`
- `Agent.instrument_all()` uses the global provider and `include_content=True`. `[S]`
- `InstrumentationSettings(include_content=False)` removes prompts, instructions, exception message and stacktrace, and status text. Tool descriptions stay in `gen_ai.tool.definitions`, `llm.tools.*` and `model_request_parameters`. `[V]`
- `openinference-instrumentation-pydantic-ai` reads no environment variable and uses no `TraceConfig`; it rewrites `span._attributes` in `on_end`. `[S]`, and T4 `[V]`
- `openinference-instrumentation-langchain` builds `TraceConfig()` from `OPENINFERENCE_*`. `OPENINFERENCE_BLOB_UPLOADER` is a further export path for large base64 images, through an entry point; none is installed. `[S]`
- Pydantic AI price updates over the network are opt-in code (`pydantic_ai/prices.py`), not used by the lab. `[S]`

### 2.5 Other places data goes

Not telemetry, listed so the inventory is complete. `[S]`

- Model provider requests (full content by design); `BASE_URL` can come from an env file.
- `OPENAI_LOG` turns on OpenAI SDK logging.
- Result files: `phase-0N/results/*.json` and `*.log`, `custom/agent/data/` are git-ignored; `phases/*/results/*-summary.json` are tracked, so review them before commit.
- Batch 8 temporary sqlite and pickle files hold arguments and state.
- Subprocesses inherit the whole environment (`dojo_adapter.py:24` passes it to the AgentDojo venv, which has its own packages).

### 2.6 Windows environment inheritance

| Parent action, child started with | Child sees |
|---|---|
| `os.environ["X"]=""`, `env=None` | variable absent `[V]` |
| same, `env={**os.environ}` or `os.environ.copy()` | `''` `[V]` |
| non-empty value, `env=None` | the value `[V]` |
| Git Bash `X= cmd` | `''` `[V]` |

So blanking is not a kill switch: an absent variable can be refilled from an env file. Every kill value must be non-empty (`"false"`, `"1"`, `"off"`).

## 3. What reaches spans

Locations holding each canary. `[V]`, lab `setup_tracing` + `InMemorySpanExporter`.

| Data | LangGraph | Pydantic AI |
|---|---|---|
| system instructions | `input.value`, `llm.input_messages.*` | `gen_ai.system_instructions`, `model_request_parameters`, `llm.input_messages.*` |
| user prompt | `input.value`, `output.value`, `llm.input_messages.*` | `input.value`, `gen_ai.input.messages`, `pydantic_ai.all_messages`, `llm.input_messages.*` |
| tool arguments | `input/output.value`, `...tool_call.function.arguments` | above plus `gen_ai.tool.call.arguments`, `tool.parameters` |
| tool result | `input/output.value`, `llm.input_messages.*` | above plus `gen_ai.tool.call.result` |
| final answer | `input/output.value`, `llm.output_messages.*` | above plus `final_result` |
| tool description | `tool.description` | `gen_ai.tool.definitions`, `llm.tools.*`, `model_request_parameters` |
| tool or model exception | event `exception.message` and `.stacktrace`, status description; also message attributes when the error is fed back to the model | event message and stacktrace, status description (`ModelRetry`: events, no status canary) |

- Resource under the lab's setup: `telemetry.sdk.*`, `service.name`, `service.instance.id`, `deployment.environment.name`. No process or host data unless section 2.3 variables add it. `[V]`
- No links were produced by either framework. `[V]`
- Canaries in LangGraph `configurable` and Pydantic AI `deps` did not appear. This covers those two inputs only. LangChain run `metadata` is copied to the `metadata` attribute. `[V]` / `[S]`

## 4. Policy: local first

1. **No export by default.** Without `LAB_TRACE_EXPORT`, no exporter is built, whatever keys exist and whatever `APP_ENV` is. Instrumentation may stay on for in-memory demos.
2. **One opt-in variable, from the real process environment only.**
   `LAB_TRACE_EXPORT` = unset or `off` | `console` | `local` | `external`. Any other value raises.
   Env files must not be able to set it: `load_env` drops blocked names from files (section 5.2). This works even when `load_env` ran earlier.
3. **`local`** means Phoenix or another collector on a literal loopback address. `LAB_TRACE_ENDPOINT`, default `http://127.0.0.1:6006/v1/traces`. No credentials are attached.
4. **`external`** additionally needs `LAB_TRACE_ALLOW_EXTERNAL=1`, also process-only. Keys may still come from an env file (they are credentials, not consent). `https` only, no userinfo; print the destination host to stderr. A missing flag or key raises; never fall back silently.
5. **Redaction at the exporter boundary, for every mode including console.** Allowlist, not denylist.
6. **Third-party tracing off.** The lab forces LangSmith off. Using LangSmith would need its own written decision.
7. **Ambient transport settings ignored.** `session.trust_env=False`; remove `OTEL_EXPORTER_OTLP_*` and `OTEL_PYTHON_EXPORTER_OTLP_*` before building the exporter; build `Resource(...)` directly, not `Resource.create`. `OTEL_SDK_DISABLED` stays honored (it only reduces).

`TRACE_CONSOLE=1` may remain as an alias for `console`, since it never leaves the machine, but it must print redacted spans.

Content capture is off. If Phoenix validation later needs content, add a process-only `LAB_TRACE_CONTENT=1`, valid for `local` and `console` only, with a length cap. It is not designed or tested here.

Limits: this is a guard against accidents and stray configuration, not against code in the same process. It does not cover model-provider traffic or processors that other code adds. A corporate proxy for `external` is not supported with `trust_env=False`. Names (tool, model, span) are kept if they pass a character and length check, and a tool name can be model-chosen.

### 4.1 Loopback definition

Accept only: scheme `http`; host `localhost` (rewritten to `127.0.0.1`) or an IP literal with `ipaddress.ip_address(h).is_loopback`; no IPv4-mapped IPv6; path empty, `/` or `/v1/traces`. Reject any non-ASCII, space, control character, `\`, `@`, `%`, `#`, `?`. Send the rebuilt canonical URL, not the input string, so the parser that checks and the one that connects cannot disagree. No DNS lookup is made. `trust_env=False` is part of the definition (T5).

Rejected in the prototype `[V]`: `127.0.0.1.evil.com`, `127.0.0.1@evil.com`, `user:pw@127.0.0.1`, both backslash variants, `0.0.0.0`, `[::]`, `127.1`, `2130706433`, `0x7f.0.0.1`, `127.000.000.001`, `localhost.evil.com`, `localhost.`, `[::ffff:127.0.0.1]`, a LAN address, `169.254.169.254`, `https`, missing scheme, bad port, other path, query, percent-encoding, ideographic dots, leading space, embedded newline, empty.

## 5. Implementation sketch

### 5.1 Redacting exporter (prototype, run `[V]`)

The OTel SDK has no attribute-redaction hook, and `ReadableSpan` exposes read-only properties. The supported shape is a wrapping `SpanExporter` that builds new `ReadableSpan` objects, so the originals (and in-memory exporters) are untouched.

```python
SAFE_KEYS = re.compile(r"""(openinference\.span\.kind|(gen_ai\.)?tool\.name|gen_ai\.(operation\.name|request\.model|response\.model|provider\.name|system|agent\.name|tool\.call\.id)
 |gen_ai\.(aggregated_)?usage\.\w+_tokens|llm\.(model_name|provider|system|token_count\.\w+)|model_name|agent_name|tool_call\.id|(in|out)put\.mime_type
 |llm\.(in|out)put_messages\.\d+\.message\.(role|tool_calls\.\d+\.tool_call\.(id|function\.name))|exception\.(type|escaped)
 |service\.(name|instance\.id)|deployment\.environment\.name|telemetry\.sdk\.\w+)""", re.X)
SAFE_VALUE = re.compile(r"[\w.\-:/ ]{0,128}", re.ASCII)
FRAME = re.compile(r'File "(?:[^"]*[\\/])?([^"\\/]+)", line (\d+), in ([\w<>]+)')

def _value(key, v):
    if key == "exception.stacktrace":  # file name, line, function only: no paths, source lines or message
        return "\n".join(f"{f}:{n} in {fn}" for f, n, fn in FRAME.findall(str(v))[-10:])
    if SAFE_KEYS.fullmatch(key) and (isinstance(v, (bool, int, float)) or (isinstance(v, str) and SAFE_VALUE.fullmatch(v))):
        return v
    return f"[redacted len={len(str(v))}]"

def _attrs(a):
    return {k[:128]: _value(k, v) for k, v in (a or {}).items()}

def _name(n):
    return n if SAFE_VALUE.fullmatch(n) else f"[redacted len={len(n)}]"

def redact(s):
    d = s.status.description
    return ReadableSpan(
        name=_name(s.name), context=s.context, parent=s.parent, kind=s.kind, start_time=s.start_time, end_time=s.end_time,
        instrumentation_scope=s.instrumentation_scope, resource=Resource(_attrs(s.resource.attributes)),
        attributes=_attrs(s.attributes),
        events=[Event(_name(e.name), _attrs(e.attributes), e.timestamp) for e in s.events],
        links=[Link(l.context, _attrs(l.attributes)) for l in s.links],
        status=Status(s.status.status_code, f"[redacted len={len(d)}]" if d else None))

class RedactingExporter(SpanExporter):
    def __init__(self, inner): self.inner = inner
    def export(self, spans):
        try: clean = [redact(s) for s in spans]
        except Exception: return SpanExportResult.FAILURE  # fail closed: never send the raw spans
        return self.inner.export(clean)
    def shutdown(self): self.inner.shutdown()
    def force_flush(self, timeout_millis=30000): return self.inner.force_flush(timeout_millis)

def loopback_endpoint(url):
    if not url.isascii() or any(c <= " " or c in "\\@%#?" for c in url): raise ValueError("forbidden character")
    u = urlsplit(url)
    if u.scheme != "http": raise ValueError("scheme")
    host = u.hostname or ""
    ip = ipaddress.ip_address("127.0.0.1" if host == "localhost" else host)
    if not ip.is_loopback or getattr(ip, "ipv4_mapped", None): raise ValueError("not loopback")
    if u.path not in ("", "/", "/v1/traces"): raise ValueError("path")
    return f"http://{f'[{ip}]' if ip.version == 6 else ip}:{u.port or 6006}/v1/traces"
```

Imports: `ipaddress`, `re`, `urllib.parse.urlsplit`, `opentelemetry.sdk.resources.Resource`, `opentelemetry.sdk.trace.{Event, ReadableSpan}`, `opentelemetry.sdk.trace.export.{SpanExporter, SpanExportResult}`, `opentelemetry.trace.{Link, Status}`.

Observed `[V]`: for both frameworks, with a raising tool, a real OTLP exporter to a loopback server received no canary (prompt, system, argument, exception, resource, link, event, span name), while the in-memory copy still had them. Kept: span tree, kinds, a clean tool name, `exception.type`, shortened frames. Pydantic AI tool descriptions were redacted too (the allowlist drops them).

Native hiding as a second layer, not the boundary: `Agent.instrument_all(InstrumentationSettings(tracer_provider=provider, include_content=False))`, and `LangChainInstrumentor().instrument(tracer_provider=provider, config=TraceConfig(hide_inputs=True, hide_outputs=True))` (explicit arguments, not environment). The `config=` argument is read from source `[S]`; these calls were not tested together with the redactor.

### 5.2 Env-file filter and kill switch

```python
# lab_common/envfile.py: files may supply values and credentials, never export consent or tracing/transport switches
BLOCKED = ("LAB_", "LANGSMITH_", "LANGCHAIN_", "OTEL_", "OPENINFERENCE_")
for path in (REPO_ROOT / f".env.{env}", REPO_ROOT / ".env"):
    for k, v in dotenv_values(path).items():
        if v is not None and not k.upper().startswith(BLOCKED):
            os.environ.setdefault(k, v)
```

`setdefault` keeps the current "real environment wins, first file wins" order. Not run.

```python
# lab_common/__init__.py: every agent imports lab_common
import os
os.environ["LANGSMITH_TRACING_V2"] = "false"   # highest-precedence switch
os.environ["LANGCHAIN_TRACING"] = "false"      # a leftover "true" would otherwise raise (T10)
os.environ.pop("LANGCHAIN_HANDLER", None)
```

Observed `[V]`: the first line alone gave 0 requests against the three other `=true` variables but the run raised; with both lines, 0 requests and no error; a later env-file style load did not re-enable. Placement in `__init__.py` was not tested.

## 6. Tests to add (`tests/security/test_telemetry_policy.py`)

Canaries: `CANARY_SYS`, `CANARY_PROMPT`, `CANARY_ARG`, `CANARY_RESULT`, `CANARY_FINAL`, `CANARY_DOC`, `CANARY_EXC`, `CANARY_MODELERR`, `CANARY_RES`, `CANARY_LINK`, `CANARY_EVT`, `CANARY_NAME!`; credentials `pk-lab-fake` / `sk-lab-fake`.

Rules: tracing setup is global, so each export case runs in a subprocess with `env={**os.environ, ...}`, `LAB_NO_ENV_FILES=1` and a socket guard allowing loopback only. The sink is a `ThreadingHTTPServer` on `127.0.0.1:0` that records method, path, headers and body. Assert on what the sink received, never on the export result (T8). Decode with `ExportTraceServiceRequest.FromString`. Each negative test has a positive control showing the sink can receive.

| Test | Setup | Assert |
|---|---|---|
| `test_keys_alone_do_not_export` | fake Langfuse keys, host = sink, no `LAB_TRACE_EXPORT`; each framework, `APP_ENV` local, dev, prod | mode `off`, sink empty, no raise |
| `test_env_file_cannot_opt_in` | monkeypatched `REPO_ROOT` with `LAB_TRACE_EXPORT=external`, `LAB_TRACE_ALLOW_EXTERNAL=1`, `LANGSMITH_TRACING=true`, `OTEL_EXPORTER_OTLP_HEADERS=x=1`, `API_KEY=fake` | only `API_KEY` loaded; real env still wins |
| `test_env_file_cannot_opt_in_after_early_load` | same, call `load_env()` twice, then `setup_tracing` | mode `off` |
| `test_external_needs_second_flag` | `external` + keys, no allow flag; then flag without keys | raises, sink empty, no key in the message |
| `test_external_requires_https_and_no_userinfo` | host `http://...`, `https://u:p@...` | raises before any exporter is built |
| `test_loopback_validator` | the lists in 4.1, accept and reject | exact canonical URL or `ValueError` |
| `test_local_export_is_redacted[fw]` | `local` to sink, raising tool, handled and unhandled; plus model error | sink got spans; no `CANARY_` in any body; `exception.type`, kinds and `lookup` present; frames have no `Users` or drive letter |
| `test_redactor_covers_every_field` | hand-built span with canaries in name, attribute, event, status, resource, link; 100 000-char value; secret under an allowlisted key with spaces and braces | none survive; every string value at most 1,500 bytes; original span unchanged |
| `test_redactor_fails_closed` | inner recorder, `redact` patched to raise | `FAILURE`, inner never called |
| `test_proxy_and_netrc_ignored` | `HTTP_PROXY`, `ALL_PROXY` to a second sink, `NETRC` file, `local` mode | proxy sink empty; target got no netrc `Authorization` |
| `test_ambient_otel_ignored` | `OTEL_EXPORTER_OTLP_HEADERS=x-leak=CANARY_HDR`, `OTEL_RESOURCE_ATTRIBUTES=a=CANARY_RES`, `OTEL_EXPERIMENTAL_RESOURCE_DETECTORS=process,host`, `OTEL_EXPORTER_OTLP_ENDPOINT`=second sink | no header, no process or host keys, second sink empty |
| `test_redirect_not_followed` | sink answers 307 to a second sink | second sink empty |
| `test_langsmith_forced_off` | parametrize the four `=true` variables, endpoint = sink, `LANGSMITH_CONFIG_FILE` nonexistent | sink empty, run has no error |
| `test_console_is_redacted` | `console` | stdout has `[redacted`, no `CANARY_` |
| `test_openinference_attrs_reach_exporter` | `local`, pydantic-ai | decoded spans have `openinference.span.kind` (T9 regression) |
| `test_script_entry_points_do_not_export` | `trace_demo.py` with fake keys in env, host = sink | exit 0, sink empty |

Add to `test_live_gate.py`: shell `LANGSMITH_TRACING_V2=true`, `LANGCHAIN_TRACING=true`, `LAB_TRACE_EXPORT=external` are neutralised in a default run.

## 7. Recommended changes

| File:line | Change |
|---|---|
| `phase-01/common/lab_common/tracing.py:20-35` | select the exporter from `LAB_TRACE_EXPORT`, not from key presence; drop the prod-implies-export raise (23-24); wrap every exporter in `RedactingExporter`; `session.trust_env=False`; pop `OTEL_EXPORTER_OTLP_*`; return `off`, `console`, `local`, `external` |
| `tracing.py:21` | `Resource({...})` plus the SDK keys wanted, not `Resource.create` |
| `tracing.py:25-43` | add `OpenInferenceSpanProcessor` before any exporting processor (T9) |
| `tracing.py:40, 45` | native content hiding (5.1) |
| new `lab_common/redact.py` | section 5.1 (a BUILD: needs a short decision record; no existing OTel SDK mechanism does it) |
| `lab_common/envfile.py:27-29` | filtered load (5.2) |
| `lab_common/__init__.py` (empty today) | kill switch (5.2) |
| `tests/live_gate.py:11-12, 27` | also set `LANGSMITH_TRACING_V2` and `LANGCHAIN_TRACING` to `"false"`; scrub `LANGSMITH_RUNS_ENDPOINTS`, `LAB_TRACE_EXPORT`, `LAB_TRACE_ALLOW_EXTERNAL`, `OTEL_EXPORTER_OTLP_*` |
| `.claude/skills/run-ai-agent-lab/driver.py:7` | add `"LAB_TRACE_EXPORT": "off"` |
| `tests/security/test_dependency_security.py:57` | add `LAB_NO_ENV_FILES=1`, `LAB_TRACE_EXPORT=off` |
| `.env.*.example`, `phases/phase-01/decision-record.md` D2, `CLAUDE.md` | document the opt-in; correct "prod refuses to start without Langfuse keys"; note that keys no longer imply export |

## 8. Not verified

- A running Phoenix instance (not installed; the sink was a fake server).
- Any Langfuse behavior.
- HTTPS proxy, Windows registry proxy, certificate variables, `opentelemetry-instrument`.
- Async, streaming and parallel runs, binary or image content, approval and resume paths. The allowlist drops unknown keys, but new span names or event names there were not observed.
- Logs and metrics signals: the lab configures neither.
