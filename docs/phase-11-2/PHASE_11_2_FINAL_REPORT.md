# Phase 11.2 final report

Date: 2026-12-26. Phase 7 security integration, AG-UI streaming hardening, multi-agent readiness.

## Verdict

**PASS WITH LIMITATIONS.**

The AG-UI service now uses the Phase 11.1 controls, tells the client only what the records confirm, and cannot refund an order twice. All acceptance criteria are met. It is not a plain PASS because the evidence comes from scripted models on one machine, the text of an agent with actions no longer streams word by word, and labelled false statements about things that were never attempted can still be shown.

## Results

| Risk | Before | Now |
|---|---|---|
| Two agents with valid approvals refund one order | two refunds | one; the second is told that nothing was done again |
| Model says "refund processed" for a refused, failed or unfinished refund | shown to the user | withheld; the recorded status is shown |
| A failed attempt is repeated after its approval expired | possible in Phase 7 | refused |
| A tool function called without the gate | ran | refused in its body |
| Hostile text from tools or agents reaches the model | raw | encoded; tool memory is left out for agents with actions |
| State after an error or cancel | stayed "running" | final state, always |

Independent review: no critical or high finding in two rounds; three medium findings, all fixed and rechecked. The open item of Phase 11.1 was rechecked and is fixed.

Regression: 1,596 passed, 0 failed, 25 skipped.

## Acceptance

| Criterion | Met | Evidence |
|---|---|---|
| Phase 7 uses the Phase 11.1 controls | yes | [integration](PHASE_7_SECURITY_INTEGRATION.md) |
| Memory, tool and agent messages cannot bypass authorization | yes | [adversarial results](ADVERSARIAL_TEST_RESULTS.md) |
| Authorization at the tool | yes | [authorization](TOOL_BOUNDARY_AUTHORIZATION.md) |
| False success prevented | yes, for every attempted action | [streaming](AG_UI_STREAMING_SECURITY.md) |
| Streaming compatible, changes documented and tested | yes; no real frontend exists to test | [streaming](AG_UI_STREAMING_SECURITY.md) |
| Duplicate operations, concurrency, retry, crash | yes | [idempotency](BUSINESS_IDEMPOTENCY.md) |
| Batch 8, Phase 11.1, Phase 7 regression; full regression | yes | [regression](REGRESSION_RESULTS.md) |
| Independent review | yes | [review](INDEPENDENT_SECURITY_REVIEW.md) |

## Changed files

| File | Change |
|---|---|
| `phase-07/common/lab7/truth.py` (new) | states, status text, text filter |
| `phase-07/common/lab7/service.py` | ledger, memory, final state on every path |
| `phase-07/common/lab7/runtimes.py` | `ActionGate`, `protect`, tool split, encoded reads |
| `phase-07/common/lab7/events.py`, `__init__.py` | `result` on finished runs; path of Phase 11.1 |
| `phase-11-2/common/lab11_2/` (new) | ledger with one effect per operation, its tools |
| `phase-11-2/regression.py`, `results/` (new) | runner and record |
| `tests/phase_11_2/` (new) | 221 tests |
| `tests/phase_07/p7_support.py` | one argument: the ledger |
| `docs/phase-11-2/`, `phases/phase-11-2/` (new) | ten documents, decision record |
| `CLAUDE.md`, `ROADMAP.md` | one entry each |

Unchanged: Batch 8, the Phase 10 and 11.1 modules, all earlier reports and results, `pyproject.toml`, `uv.lock`. Nothing was committed.

## Known limits

- Scripted models. No live model, network socket or browser was used in this phase.
- The text of an agent with actions arrives at the end of each run.
- One refund per order; partial refunds need an operation reference from the business system.
- New code must use `make_operation_tools`. The older phases, the Phase 7 demo and its tests keep the unguarded ledger.
- Two agents on one approval store need different `agent_id` values.
- Threads are in memory; any approver may approve any thread; not a sandbox; one host, sqlite.
- The Mem0 purge failure of Phase 11.1 was not reproduced and is still unexplained.

## Phase 12

**Ready to start on request**, with the experiment in [PHASE_12_READINESS.md](PHASE_12_READINESS.md). The security preconditions are met. The dataset, prompts and hypotheses still have to be frozen, and the model checked, before the first comparison. Phase 12 was not started.
