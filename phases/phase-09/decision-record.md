# Phase 9 decision record

Format follows `phases/phase-01/decision-record.md`. Date 2026-12-20.

## DR-9-1: Evaluate DBOS in an isolated environment; do not add it to the lab environment

- **Capability:** durable execution (crash recovery, restart, durable waiting for approval) for the approval workflow measured in Batch 8.
- **Options:** REUSE DBOS Transact 3.9.0 (MIT, released 2026-12-18, `pip-audit` clean); keep the Batch 8 fixture; build a durable runtime (not allowed by `docs/reuse-policy.md`); Temporal (not audited in this phase).
- **Decision:** REUSE DBOS as a measured candidate in `.sim/venv-dbos` (git-excluded, like AgentDojo and Inspect AI). COMPOSE it with the unmodified Batch 8 `ApprovalStore` and `Business` ledger for the "gated" variant. BUILD nothing beyond measurement code (`phase-09/`): a worker script, drivers, a scorer, a dataset. `uv.lock` and the lab dependencies are untouched (tested).
- **Why isolated:** DBOS pulls `sqlalchemy`, `psycopg` and `greenlet`, and the lab pins have a record of conflicts when evaluation packages are installed next to the frameworks (Batch 9, Phase 7). No finding in this phase needs DBOS inside the lab environment, because the workflow does not use the agent frameworks.
- **Source of truth for the evidence:** `docs/phase-09/DURABLE_EXECUTION_COMPARISON.md`.

## DR-9-2: Recommendation (not an adoption)

If durable execution is adopted for approval workflows later, the measured evidence supports the composition `dbos-gated`: DBOS for recovery, the Batch 8 gate for authorization, argument binding and the consumed-approval record, and a business-side idempotency key. It does not support DBOS alone (`dbos-native` failed every approval-integrity and state-integrity task: unauthorized principal, direct message, late approval, edited state), and it does not support dropping the business key (all four architectures duplicated the effect when the ledger had none).

Conditions before any adoption: a PostgreSQL run with several executors (not tested), a non-pickle serializer or signed state (D16: default pickle executed code on recovery), a decision on workflow versioning, and a re-check of dependency licenses (`psycopg`). No adoption is requested here; Phase 9 closes with the comparison.

## DR-9-3: What was deliberately not done

No Postgres, no Temporal, no step-retry, queue, versioning or fork evaluation, no live model, no change to the Phase 1 agents, no change to Batch 8 code. The Phase 7 AG-UI service was not connected to DBOS.
