# Phase 11.2 architecture

Date: 2026-12-26. Goal: the user-facing AG-UI service of Phase 7 uses the Phase 11.1 protections, tells the client the truth about actions while it streams, and cannot refund an order twice.

## Baseline

| Item | Value |
|---|---|
| Branch, HEAD | `phase-01`, `66c746b` ("phase 11.1"); working tree clean |
| `806e31c` | Phase 11 code, data, results and nine documents, plus one line in `README.md` and `ROADMAP.md` |
| `45d27a1` | Phase 11 final report and regression log, nothing else |
| Commit identity | all three carry the configured git name. Metadata does not prove who wrote them |
| Tests before the change | Phase 7 and Phase 11.1: 394 passed |

Phase 7 before this phase: Batch 8 `Gate` in the framework hook only; the tool functions unprotected; model text streamed unchanged; no memory path; the duplicate key was per agent and call.

## The path of one action

```
client ── POST /agent ──> AguiService (identity from the transport, strict resume)
                              │  recall(owner) -> for_actions -> memory_json, in the user message
                              ▼
                    LangGraph / Pydantic AI runtime  <── read tools return data_json("tool_output")
                              │  proposed call: pause, approval record, interrupt
          person approves ──> │
                              ▼
        RunGate (ActionGate) claim ──> protect(tool) checks the claim again ──> OperationLedger (one effect per order)
                              │
        approval record + ledger ──> lab11_1.outcomes ──> lab7.truth ──> state `actions`, status lines, RunFinished.result
```

## What was reused, adapted, built

| Need | Decision |
|---|---|
| Authorization at the tool | **Reuse** `ActionGate`, `AgentIdentity`, `protect` (11.1) over the unmodified Batch 8 store and hooks |
| Status of an action | **Reuse** `outcomes.collect`, `resolve`, `final_response` (11.1) |
| Memory for an agent with actions | **Reuse** `for_actions`, `memory_json`, `data_json` (10 and 11.1) |
| Progress to the client | **Reuse** official AG-UI events: `STATE_SNAPSHOT`, `STATE_DELTA`, `TEXT_MESSAGE_*`, `RunFinished.result`. No new event type |
| Text of a stream | **Build** `lab7/truth.py`: a filter that puts the status in front of model text |
| One effect per business operation | **Adapt** the Batch 8 ledger with a unique index (`lab11_2/operations.py`) |

Rejected or deferred:

| Candidate | Why |
|---|---|
| `ag-ui-langgraph` (now 0.2.0) | Phase 7 rejected 0.1.0 because the client can supply the resume value. 0.2.0 was not re-audited; nothing here needs it |
| AG-UI `CUSTOM` and `ACTIVITY_*` events for action states | clients must know them; the state is already part of the client contract |
| Powertools for AWS Lambda idempotency (MIT-0, active) | needs DynamoDB or a cache as store. The ledger already is a transactional database, so a unique index is smaller and has no second store to disagree with |
| Upgrading `pydantic-ai` (2.84.0) or `langgraph` (1.3.6) | not needed; dependencies and lock file are unchanged |

Versions in use: `ag-ui-protocol` 1.0.0 (latest), `pydantic-ai-slim` 2.74.0, `langgraph` 1.2.18.

Decisions are recorded in [phases/phase-11-2/decision-record.md](../../phases/phase-11-2/decision-record.md).

## Work organization

The brief allowed up to four agents. One lead did the implementation, because the three workstreams change the same three files. One independent reviewer, who wrote none of the code, did both review rounds.
