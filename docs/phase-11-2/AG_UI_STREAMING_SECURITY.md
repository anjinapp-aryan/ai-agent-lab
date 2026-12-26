# AG-UI streaming security

**Problem.** Phase 7 sent model text as it arrived. A model could say "your refund has been processed" before, without or against the real result.

**Now.** Every status comes from the approval record and the ledger. The model's words follow that status, or are left out.

## States

They are sent in the public state, key `actions`, through the official `STATE_SNAPSHOT` and `STATE_DELTA` events.

| Requested state | Where | Condition |
|---|---|---|
| Processing | `status: "running"` | the run is active |
| Action proposed | `proposed` | the model asked; no approval record |
| Approval required | `approval_required` | record pending |
| Approved | `approved` | record approved, not started |
| Rejected | `rejected` | denied, expired, revoked, not permitted, or already done by another request |
| Executing | `executing` | a live claim during a running run |
| Completed | `completed` | the record is finished **and** the ledger holds exactly this effect |
| Failed | `failed` | the tool raised a local error and the ledger has no entry |
| Unknown | `unknown` | anything else: timeout, cancel, lost worker, records that disagree |

## Rules for the stream

1. **Status first.** Any model text starts with the recorded status and the label "not a confirmation of any action".
2. **No text beside an unfinished action.** If an action of the current turn is not completed, the status replaces the text. Actions of earlier turns stay listed in front.
3. **Tool results of actions** are replaced by the status unless the action is completed.
4. **Every run ends with the truth**, also after an error or a cancel: final state, final status text, then one terminal event. `RunFinished.result` carries the same information.
5. **Only text and tool-call events are forwarded.** Reasoning, and events that a tool supplies, are dropped.
6. `GET .../state` reads the records again, so an effect that lands after a cancel appears there.

## What still streams live

| Agent | Text | Calls, results, states |
|---|---|---|
| without actions | token by token (Pydantic AI) or per message (LangGraph, as before) | live |
| with actions | held until the run ends or pauses, then judged with every call of the turn known | live |

The first version streamed text live for every agent. The independent review broke it twice: a model can write "I have refunded it" and propose the refund only afterwards, in the same message (round 1) or after a harmless lookup (round 2). **The price of the fix is that the text of an agent with actions arrives at the end of each run.** Calls, results and states still show progress.

## Compatibility

All events still pass the official encoder and decoder. Phase 7's 140 tests pass; the only change to its test rig is that the service now gets the ledger. What a client may notice:

| Change | Effect |
|---|---|
| new key `actions` in the state | additive |
| `RunFinished.result` filled for finished and cancelled runs | additive |
| status lines in text messages, and a status message at an approval pause | visible text |
| `STATE_DELTA` before `RUN_ERROR` and after a cancel | the state no longer stays at "running" |
| `parentMessageId` missing on tool calls of agents with actions | the text it named is sent later |
| no reasoning events | nothing in the lab showed them |

There is no frontend in this repository. "Clients" here means the tests, the HTTP transport and the demo.

`RUN_FINISHED` with outcome `success` means that the run ended without a fault. A run in which a refund was denied also ends this way, so clients must read `result` or `actions`.

## Limits

- An agent without a tried action can still state something false. It appears behind "No action was carried out." and the label, not filtered.
- A service that gets no ledger reports finished actions as `unknown`.
- Secrets are removed per event. A secret that is split over two live deltas is not recognized (as in Phase 7; only for agents without actions, or models that split it).
- Events and threads live in memory, as in Phase 7.
