# AI Agent Lab

Learn AI agents, agentic AI and multi-agent systems by running, inspecting, breaking and composing existing open-source projects.

Principle: **REUSE → ADAPT → COMPOSE → BUILD** (BUILD is last resort). See [docs/reuse-policy.md](docs/reuse-policy.md).

- Status: Phase 0 (audit) complete — verdict in [audits/phase-00/final-decision.md](audits/phase-00/final-decision.md)
- Plan: [ROADMAP.md](ROADMAP.md)
- Phases 1 and 2 closed; Phase 3 (agent loop): reuse audit done, Phase 3.1 Batches 1-9 done (Batch 9: AgentDojo banking, scripted only; tau2-bench blocked). Dependency security: [docs/security/PHASE_4_FINAL_REPORT.md](docs/security/PHASE_4_FINAL_REPORT.md), PASS WITH LIMITATIONS. Batch 8 (durable approval, restart and crash recovery) is in [phases/phase-03/batch8-results.md](phases/phase-03/batch8-results.md): both frameworks pause and resume across real process restarts, but approval binding, single consumption, expiry and idempotency are application code. Overview: [phases/phase-03/README.md](phases/phase-03/README.md)
- Observability (Major Phase 6, `docs/phase-06/`): tracing is off by default; optional local Phoenix viewer over the existing OpenInference/OTLP spans, loopback only, with redaction and explicit opt-in for any external export. Start with [docs/phase-06/PHASE_6_FINAL_REPORT.md](docs/phase-06/PHASE_6_FINAL_REPORT.md). Phoenix is not a lab dependency: `uv run python phase-06/phoenix_local.py`.
- AG-UI backend (Major Phase 7, `docs/phase-07/`): standard agent-to-client events for both frameworks (official `ag-ui-protocol` 1.0.0), with human approval still authorized on the server by the Batch 8 approval record and tool-boundary gate. Backend only, no frontend. Start with [docs/phase-07/PHASE_7_FINAL_REPORT.md](docs/phase-07/PHASE_7_FINAL_REPORT.md); try it offline: `uv run python phase-07/demo_agui.py`.
- Evaluation foundation (Major Phase 8, `docs/phase-08/`): versioned dataset, deterministic scorers with business-system ground truth, repeated trials with variance, token/latency/cost capture where the provider reports them, baseline-versus-candidate comparison, Inspect AI as an isolated host. Start with [docs/phase-08/PHASE_8_FINAL_REPORT.md](docs/phase-08/PHASE_8_FINAL_REPORT.md); try it offline: `uv run python phase-08/eval.py scripted`.
