# Phase 6: what the existing instrumentation actually emits (Agent C)

Scope: characterisation and design recommendation only. No code in the repo was changed.

## 1. Method and evidence levels

- `[V]` observed in this run. `[S]` secondary (code or docs read, or repo docs). `[K]` from memory or inference. "Pending" means not observed.
- HEAD `5af7373`. `langgraph` 1.2.18, `langchain-core` 1.7.0, `pydantic-ai-slim` 2.74.0, `openinference-instrumentation` 0.1.72, `-langchain` 0.1.80, `-pydantic-ai` 0.1.30, `openinference-semantic-conventions` 0.1.42, `opentelemetry-sdk` 1.45.2.
- Setup: the real `lab_common.tracing.setup_tracing` with `LAB_NO_ENV_FILES=1`, LangSmith off and no Langfuse keys (mode `off`), plus an `InMemorySpanExporter`. One process per framework. Windows 11.
- Models were scripted. Provider attribute and SDK retry checks used the real OpenAI-compatible clients on `httpx.MockTransport`. No LLM or network calls, so nothing here is a claim about model behaviour.
- Scratch scripts were temporary and are not part of the repo. No regression test pins these results.

## 2. Span shape

| | LangGraph (LangChain instrumentor) | Pydantic AI (`instrument_all` + OI processor) |
|---|---|---|
| Root | `LangGraph` [CHAIN] | `invoke_agent <name>` [AGENT] |
| Per step | `agent` [AGENT], `tools` [CHAIN], `tools_condition` [CHAIN] | none |
| Model request | `<ModelClass>` [LLM] under `agent` | `chat <model>` [LLM] under root |
| Tool | `<tool>` [TOOL] under `tools` | `execute_tool <tool>` [TOOL] under root |
| Two tool rounds, three model requests | 14 spans | 6 spans |
| Parallel calls | one TOOL span per call, siblings | same |
| `tool_call.id` on TOOL span | **absent** | present (`tool_call.id`, `gen_ai.tool.call.id`) |
| `session.id` with nothing supplied | absent | present: a generated `gen_ai.conversation.id` |

All `[V]`. In LangGraph the `AGENT` kind marks the node called `agent`, once per step. Counting AGENT spans does not count runs.

**Tool correlation in LangGraph.** `[V]` LLM spans carry `llm.output_messages.N.message.tool_calls.M.tool_call.id`. A successful TOOL span has the id only inside the `output.value` JSON. A failed TOOL span has no id anywhere in its attributes. Two identical parallel calls cannot be told apart if they fail.

## 3. Failure and lifecycle matrix

"Root" is the framework's top span. All rows `[V]`.

| Case | LangGraph spans | Pydantic AI spans | `RunResult` today |
|---|---|---|---|
| Tool raises, handled | TOOL `ERROR` + exception event; `tools`, root `OK` | `ModelRetry`: TOOL `ERROR` (`ToolRetryError`), `pydantic_ai.tool.retry.cause=model_retry`, `.attempt`, `.max_retries`; root `OK` | `failed` |
| Tool raises, unhandled | TOOL, `tools`, root `ERROR` (`handle_tool_errors=False`) | TOOL, root `ERROR` (default behaviour) | `error` set; call `requested` |
| Retries exhausted | n/a | last TOOL `ERROR` (`UnexpectedModelBehavior`), root `ERROR` | `failed`, then `requested` |
| Invalid argument types | TOOL span exists, `ERROR` (`ValidationError`); body not run | TOOL `ERROR`, `pydantic_ai.tool.failure_stage=validation`, `retry.cause=validation_error` | `failed` |
| Unknown tool name | **no TOOL span**; every span `OK` | **no TOOL span**; every span `OK` | `failed` |
| Model raises | LLM, `agent`, root `ERROR` | LLM, root `ERROR` | `error` set |
| Count limit | only root `ERROR` (`GraphRecursionError`) | root `ERROR` (`UsageLimitExceeded`); `tool_calls_limit` rejection leaves no TOOL span | `error` set |
| Provider SDK retries (2 x HTTP 500, then 200) | one LLM span, `OK` | one LLM span, `OK` | success |

Exception status descriptions and events in LangGraph spans contain the full traceback, including local file paths. `[V]`

### 3.1 Timeout and cancellation

| Case | LangGraph | Pydantic AI |
|---|---|---|
| Run/step timeout, sync tool | `step_timeout=0.2`, tool sleeps 0.8 s: `run()` returned after 0.82 s; TOOL and `tools` `OK`, root `ERROR` | `run_timeout`: returned after 0.22 s; TOOL `ERROR` (`CancelledError`), **root `OK`**; the thread ran on |
| Run timeout, async tool | `asyncio.wait_for`: `tools`, root `ERROR`; **TOOL span never exported** | `run_timeout`: TOOL `ERROR`, **root `OK`** |
| Task cancel, sync tool | `tools`, root `ERROR` at once; TOOL span arrives later with `OK` | TOOL `ERROR`, **root `OK`** |
| Task cancel, async tool | **TOOL span never exported** (also after `gc.collect()`) | TOOL `ERROR`, **root `OK`** |
| Task cancel during model call | `async_model=True`: **LLM span never exported**; `agent`, root `ERROR` | **LLM and root both `OK`** |
| Sync stream closed early | root `ERROR` (`GeneratorExit`) | pending |

All `[V]`. Consequences:

- **Pydantic AI root status is not a run outcome.** A timed-out or cancelled run shows `OK` with no exception event on the root.
- **LangGraph can lose spans.** A missing TOOL or LLM span is not proof that nothing ran.
- A TOOL span status describes the span, not the side effect. After a timeout the thread can still finish and commit. A span opened by the tool body after the run returned was exported later (Pydantic AI, same trace).
- Not observed: model-call timeout with a real socket, sync-model cancel in LangGraph, spans lost on process exit. `[K]` unended spans are never exported, so an `os._exit` crash (as in `b8_worker.py`) leaves no span for the work in flight.

### 3.2 Pause and resume

| Case | Observed `[V]` |
|---|---|
| LangGraph `interrupt_before` | pause: no TOOL span, all `OK`; resume: **new trace** |
| LangGraph `interrupt()` in tool | `tools` and TOOL `OK` with a `GraphInterrupt` exception event; resume is a new trace and a second TOOL span |
| Pydantic AI `requires_approval` | pause: no TOOL span; root `output.value` holds the `DeferredToolRequests`; resume: new trace |
| Pydantic AI `ApprovalRequired` / `CallDeferred` raised in body | TOOL `OK`, `pydantic_ai.tool.deferral.name` |

Resume correlation: LangGraph `thread_id` becomes `session.id` on every instrumented span. Pydantic AI keeps `conversation_id` across a JSON round trip of the history (`run_id` changes). Cross-process resume was not run here (pending). `b8_worker.py` uses `thread_id=execution_id`, so its LangGraph path should correlate without changes `[K]`.

## 4. Malformed tool calls

| | LangGraph `invalid_tool_calls` | Pydantic AI malformed `ToolCallPart.args` |
|---|---|---|
| Tool executed | no | no |
| TOOL span | **none** | `execute_tool` `ERROR`, `failure_stage=validation` |
| LLM span | no structured `tool_call` attributes; present only inside `output.value` JSON; status `OK` | structured attributes with the raw string as arguments |
| `RunResult` | **no record at all** | record `failed`, `args={'INVALID_JSON': raw}` |
| Run outcome, only invalid calls | **ends with `error=None`, `final_text=''`, `llm_calls=1`** | error is fed back and the model is asked again |

All `[V]`, for truncated JSON in both, plus non-object JSON and non-JSON text in Pydantic AI. The LangGraph case was reproduced both with a hand-built `AIMessage` and with the real `ChatOpenAI` parser on a mock wire response (one HTTP request, then the run ended).

- With a valid and an invalid call in one message, LangGraph ran the valid one and the invalid one left no record. `[V]`
- `ToolCallPart.args_as_dict()` does not raise by default; it returns `{'INVALID_JSON': raw}`. With `raise_if_invalid=True` it raised `ValueError` (bad JSON) or `AssertionError` (non-object). `[V]`

The LangGraph silent empty success is the most important gap found.

## 5. Model, provider and token attributes

| | LangGraph | Pydantic AI |
|---|---|---|
| Tokens | `llm.token_count.prompt/completion/total` | same |
| Cache and reasoning detail | `llm.token_count.prompt_details.cache_read`, `completion_details.reasoning` | only `gen_ai.usage.*` (not mapped to `llm.*`) |
| `llm.model_name` | the **served** model | the **requested** model; served is in `gen_ai.response.model` |
| `llm.provider` / `llm.system` | client class (`openai`) even for a Groq-style base URL; `llm.system` absent for the scripted model | same `openai`; the real host is in `server.address` |
| Finish reason | `llm.finish_reason` | `llm.finish_reason` |
| Run totals | none observed | `gen_ai.aggregated_usage.*` on root |
| Cost | none observed | none observed |

All `[V]`, with synthetic usage values. `llm.provider` is not the vendor. Do not use it to tell Groq from OpenAI.

**Unavailable natively:** provider HTTP retry count or per-attempt spans; cost; LangGraph run-level token total; proof that a tool body started or that its effect happened; approval identity or decision. Report these as unavailable.

## 6. Context, threads and concurrency

- LangGraph, 20 runs on 8 threads and 20 asyncio runs, each with its own root span and session: 20 traces each, equal size, no session or argument leakage. Pydantic AI, same shape with `conversation_id`: same result. `[V]`
- A plain `ThreadPoolExecutor.submit` made by the caller loses both the root span and `using_session` (observed with LangGraph). `[V]`
- **LangGraph does not make its spans current in OpenTelemetry.** Inside a tool body `trace.get_current_span()` is empty. A span created there starts a new trace without a root span, and becomes a child of the lab root (not of the TOOL span) with one. `openinference.instrumentation.langchain.get_current_span()` does return the TOOL span inside the body, and the `tools` span inside `wrap_tool_call`. `[V]`
- **Pydantic AI does**: sync tools run on an AnyIO worker thread with `execute_tool` current, and custom spans nest under it. `[V]`
- OTel baggage reached the tool threads of both. It does not become a span attribute by itself. `[V]`

## 7. Session and run correlation

| Mechanism | LangGraph | Pydantic AI |
|---|---|---|
| `using_session` | all instrumentor spans | **ignored** |
| `using_attributes` (session, user, metadata, tags) | all instrumentor spans; metadata merged with LangGraph's | **ignored** |
| `using_metadata` | all instrumentor spans | **ignored** |
| Native | `configurable.thread_id` -> `session.id`, **beats** `using_session`; works without a checkpointer | `run(conversation_id=)` -> `session.id` on all spans; `run(metadata=)` -> `metadata` on root only |
| Custom spans (own tracer) | get none of these | get none of these |

All `[V]`.

Candidate fill for Pydantic AI, tried `[V]`: a few-line `SpanProcessor.on_start` that calls the public `openinference.instrumentation.get_attributes_from_context()`. `user.id` and `metadata` then appeared on every Pydantic AI span. `session.id` did **not** survive: the OI processor overwrites it with the conversation id at span end. So `session.id` for Pydantic AI needs `conversation_id=`. Tags and the interaction with native `metadata=` are pending.

## 8. Duplicate setup and processor order

- `setup_tracing` twice: no duplicate spans in either framework (warnings "Overriding of current TracerProvider is not allowed", and for LangChain "already instrumented"). `Agent.instrument_all()` three times: no duplicates. `instrument_all(False)`: no spans. `[V]`
- **Processor order defect.** `setup_tracing` adds the exporter before `OpenInferenceSpanProcessor` for Pydantic AI. Reproduced with the same order: a `SimpleSpanProcessor` added first exported spans with **no** `openinference.span.kind`, `tool_call.id` or `session.id`; added after, it had them. So console mode exports untransformed spans. A `BatchSpanProcessor` added first had the attributes only because it exported later; for Langfuse mode that is a timing dependency `[K]`. `trace_demo.py` and in-memory exporters hide this because they keep object references.
- Fix to consider: register the OI processor before any exporter.

## 9. Recommended design (reuse and adapt, no new tracer)

### 9.1 Lab root span

Put it in `lab_common`, as an opt-in wrapper around `run`, not inside the agents:

```
traced_run(framework, run_fn, question, *, session_id=None, run_id=None, **run_kwargs) -> RunResult
```

- Default off: nothing calls it unless asked; `run()` stays as it is.
- Span `lab.agent_run`, kind `CHAIN` (not `AGENT`, to avoid double counting).
- Return the `RunResult` unchanged. Set status `ERROR` when `result.error` is set. `run()` swallows `Exception`, so the span's automatic exception handling never sees it.
- Catch `BaseException`, set `ERROR`, re-raise. Observed: `start_as_current_span` leaves the span `UNSET` on `KeyboardInterrupt`, and left it `UNSET` around a cancelled run. `[V]`
- Take the outcome from `RunResult`, never from the Pydantic AI root span status.
- One run then equals one trace in both, including custom spans from tool bodies. A resume is another trace; join on `session.id`.
- Prototype of the error path was observed for LangGraph; the full wrapper (timeouts, Pydantic AI) is not built.

### 9.2 Attributes

OpenInference names (`openinference.semconv.trace`): `openinference.span.kind`, `session.id`, `user.id`, `metadata` (JSON string), `tag.tags`, `tool.name`, `tool_call.id`, `llm.*`. Lab-only names under `lab.`: `lab.run_id`, `lab.framework`, `lab.outcome`, `lab.invalid_tool_calls`.

Correlation wiring:

- LangGraph: `session.id` through the existing `configurable={"thread_id": ...}` (note it also selects the checkpoint thread); `lab.run_id` through `using_metadata`.
- Pydantic AI: needs default-off `conversation_id=None, metadata=None` pass-through arguments on `pa_agent.run`; optionally the context processor from section 7 for per-span metadata.
- Set the same values on the lab root explicitly; context managers do not annotate it.

### 9.3 LangGraph `tool_call.id`

A callback handler (`run_inline=True`) that stores `tool_call_id` in `on_tool_start`, then in `on_tool_end` / `on_tool_error` calls the public `LangChainInstrumentor().get_span(run_id)` and sets `tool_call.id`. Observed to tag all three of success, body error and validation error, in `invoke` and `ainvoke`. `get_span` returned `None` inside `on_tool_start`. `[V]` Needs a default-off `callbacks=None` argument on `lg_agent.run`. No end or error callback means no tag: cancelled spans stay missing. It depends on callback ordering, so pin it with a test.

### 9.4 Tool call states and the malformed-call diagnostic

| State | LangGraph source | Pydantic AI source |
|---|---|---|
| `requested` | `AIMessage.tool_calls` | `ToolCallPart` |
| `invalid` (never reached the body) | `invalid_tool_calls`; unknown name | `failure_stage=validation`; unknown name |
| `started` | **unavailable natively** (a TOOL span also exists for validation failures) | not exposed as a state; the `tool_execute` hook runs after validation `[S]` |
| `completed` | `ToolMessage` not error | `ToolReturnPart.outcome == "success"` |
| `failed` | `ToolMessage` error | other outcome |

Keep a deferred or interrupted call as `requested`, with the pause noted separately.

For LangGraph malformed calls: record one event per call on the lab root, `lab.tool_call.invalid` with `tool.name`, `tool_call.id`, `lab.stage=parse`, and argument length. Do not record raw arguments by default. `on_llm_end` in the same callback handler sees `message.invalid_tool_calls` `[V]`; emitting the event is not built.

Separately, `_fill` should be considered for a fix: add `invalid_tool_calls` as records. `ToolCallRecord.status` has no `invalid` value today, so that is a schema change affecting both agents and the scorer, and needs its own decision. A span-only diagnostic leaves the silent empty success visible in traces but not in `RunResult`.

### 9.5 Content

`[V]` By default spans carry system instructions, user text, tool arguments, results and tracebacks (`input.value`, `output.value`, `llm.*_messages`, `gen_ai.*`, `pydantic_ai.all_messages`). Content masking was not tested here (pending), and it must be checked per framework: the context mechanisms already differ between the two instrumentors.
