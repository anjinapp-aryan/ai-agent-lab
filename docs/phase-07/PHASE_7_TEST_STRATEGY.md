# Phase 7 — Test strategy

Principles: offline and deterministic (scripted models, real sqlite stores in a temp dir, in-process ASGI); the **business ledger is the independent evidence** of side effects; the same logical scenario runs on both frameworks via a `fw` fixture; no live inference, no `--run-live`.

| Layer | File | What it proves |
|---|---|---|
| Approval boundary | `test_approval_attacks.py` | the 24 mandatory attacks × 2 frameworks, plus binding/record/state tampering, non-boolean decisions, partial entries, service principal |
| Protocol | `test_protocol_streaming.py` | every event round-trips through the official `Event` union and `EventEncoder`; lifecycle ordering; contiguous `seq`; state snapshot+delta = server state; tool-call evidence = `RunResult` |
| Streaming | same | empty reply, multi/parallel/mixed tool calls, tool failure, model failure, iteration limit, disconnect, reconnect, reconnect race, partial stream, cancellation, concurrent threads |
| Privacy | same | no system prompt, no `RAW`/`CUSTOM`, no checkpoint/key/worker strings, secret scrubbing, redacted policy, oversized/malformed input, cross-session visibility |
| Upstream reproduction | `test_upstream_reproduction.py` | the `editedArgs` weakness on the real upstream adapter, and its refusal behind the gate |
| Transport | `test_http_transport.py` | SSE framing, status codes, approval flow over HTTP, 401/400/413/404, authenticator exactness |
| Observability | `test_trace_correlation.py` (+ `child_agui.py`) | subprocess with real tracing into the loopback collector: ids on every span, one root per run, tool-call-id correlation, approval span events without arguments, tracing off by default |
| Regression | existing suites | Phases 1-6, Batch 5/8/9, Phase 4/5/6 tests unchanged and run in the full offline suite twice |

Assertion discipline: tests assert `types == ["RUN_STARTED","RUN_ERROR"]` for rejections and `ledger == []` (not just "an error appeared"), and every rejection test follows with `still_usable` so a rejection that silently consumed or revoked the approval fails.

Out of scope and stated: real model behavior, multi-process servers, browsers/frontends, load.
