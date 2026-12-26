# Roadmap

| Phase | Goal | Status |
|---|---|---|
| 0 | Ecosystem + license audit, stack decision | Done (GO WITH LIMITATIONS) |
| 1 | Same agent in LangGraph and Pydantic AI, tracing, eval, closure experiments | GO WITH LIMITATIONS (Langfuse export blocked; see phases/phase-01/phase-1-decision.md) |
| 2 | Deep Tool Calling: audit + Batches 1-5 (experiments 1-15, tool selection included) (phases/phase-02) | Closed |
| 3 | Agent loop / ReAct execution: 3.0 reuse audit done (phases/phase-03); 3.1 Batches 1-9 done (Batch 10 not started) | 3.0 GO WITH LIMITATIONS |
| — | Memory (Mem0 vs Graphiti vs LangMem comparison); the Phase 3 brief names Phase 4 = State & Context, so later rows are to be re-sequenced at review | Planned |
| 4 | MCP client/server usage; A2A interop | Planned |
| 5 | Multi-agent, planning, reflection, routing | Planned |
| 6 | Reliability: durable execution (DBOS/Temporal), failure injection | Planned |
| 7 | Evaluation + observability at depth | Planned |
| 8 | Browser + coding agents (run existing ones) | Planned |

| � | AG-UI backend protocol layer + secure HITL (Major Phase 7, `docs/phase-07/`; not roadmap row 7): official AG-UI events for both frameworks, Batch 8 approval kept as the authority | PASS WITH LIMITATIONS (see docs/phase-07/PHASE_7_FINAL_REPORT.md) |

| — | Evaluation and measurement foundation (Major Phase 8, `docs/phase-08/`; not roadmap row 7): versioned dataset, deterministic scorers, repeated trials, Inspect AI host, regression compare | PASS WITH LIMITATIONS (see docs/phase-08/PHASE_8_FINAL_REPORT.md) |

| � | Durable execution (Major Phase 9, `docs/phase-09/`; roadmap row 6 reliability is only partly covered): DBOS versus the Batch 8 approval architecture, crash-recovery, idempotency and durable-state scenarios | PASS WITH LIMITATIONS (see docs/phase-09/PHASE_9_FINAL_REPORT.md) |

Note: `docs/security/PHASE_4_*` is a dependency-security phase (2026-12-08), not roadmap row 4. `docs/phase-05/` is a test-reliability phase, not roadmap row 5. `docs/phase-06/` is the observability / Phoenix / telemetry-security phase (not roadmap row 6; the roadmap's evaluation + observability row 7 is untouched by it beyond this local-viewer slice).

Every phase begins with a fresh reuse audit for its capability (re-run `gh api` health checks; versions drift fast).

| — | Memory and context engineering (Major Phase 10, `docs/phase-10/`; not a numbered roadmap row; the planned Memory row is covered only in part): native baselines, 52-scenario lab-memory dataset, isolation, deletion and poisoning tests, context-mode sweep, isolated Mem0 | PASS WITH LIMITATIONS (see docs/phase-10/PHASE_10_FINAL_REPORT.md) |
| — | Real embeddings, model-in-loop memory and purge assurance (Major Phase 11, `docs/phase-11/`; not a numbered roadmap row): real embedders against lexical baselines, extraction and context strategies with local models, Mem0 purge audit, memory security with a real model | PASS WITH LIMITATIONS (see docs/phase-11/PHASE_11_FINAL_REPORT.md) |
| — | Memory security remediation and trust boundaries (Phase 11.1, `docs/phase-11-1/`; not a numbered roadmap row): memory encoding and eligibility, action boundary per agent, truthful outcome reporting, independent red-team review | PASS WITH LIMITATIONS (see docs/phase-11-1/PHASE_11_1_FINAL_REPORT.md) |
| — | Phase 7 security integration, AG-UI streaming hardening and business idempotency (Phase 11.2, `docs/phase-11-2/`; not a numbered roadmap row): Phase 11.1 gate and truthful status in the AG-UI service, one effect per business operation, multi-agent readiness | PASS WITH LIMITATIONS (see docs/phase-11-2/PHASE_11_2_FINAL_REPORT.md) |
