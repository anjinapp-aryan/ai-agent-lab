# AI Agent Lab

Learn AI agents, agentic AI and multi-agent systems by running, inspecting, breaking and composing existing open-source projects.

Principle: **REUSE → ADAPT → COMPOSE → BUILD** (BUILD is last resort). See [docs/reuse-policy.md](docs/reuse-policy.md).

- Status: Phase 0 (audit) complete — verdict in [audits/phase-00/final-decision.md](audits/phase-00/final-decision.md)
- Plan: [ROADMAP.md](ROADMAP.md)
- Phases 1 and 2 closed; Phase 3 (agent loop): reuse audit done, Phase 3.1 Batches 1-9 done (Batch 9: AgentDojo banking, scripted only; tau2-bench blocked). Dependency security: [docs/security/PHASE_4_FINAL_REPORT.md](docs/security/PHASE_4_FINAL_REPORT.md), PASS WITH LIMITATIONS. Batch 8 (durable approval, restart and crash recovery) is in [phases/phase-03/batch8-results.md](phases/phase-03/batch8-results.md): both frameworks pause and resume across real process restarts, but approval binding, single consumption, expiry and idempotency are application code. Overview: [phases/phase-03/README.md](phases/phase-03/README.md)
