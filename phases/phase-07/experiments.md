# Phase 7 experiments (hypotheses first, results after)

Honesty note: the hypotheses were formed before each run in the working session but were written into this file afterwards, in one pass; rows E8 and E9 record hypotheses that the first run falsified.

Evidence: [V] verified here; none are [S] or [K] unless marked. All offline, scripted. No live model, no external telemetry.

| # | Hypothesis (written before the run) | Expected | Actual |
|---|---|---|---|
| E1 | `ag-ui-protocol` and the Pydantic AI extra install without moving LangGraph / LangChain / Pydantic AI | +2 lock entries | [V] `uv lock`: only `ag-ui-protocol 1.0.0`, `starlette 1.11.1` added |
| E2 | `ag-ui-langgraph` forces framework upgrades | upgrades | [V] unconstrained: langgraph 1.2.18→1.3.5, langchain-core 1.7.0→1.9.5; with pins: resolves, adds `langchain`, needs `fastapi` at import |
| E3 | The upstream Pydantic AI adapter executes client `editedArgs` | 9000 executes | [V] reproduced; behind the gate: `BLOCKED: args_mismatch`, ledger empty |
| E4 | The official LangGraph adapter defaults leak internal events | RAW events | [V] 12 RAW events with defaults |
| E5 | The official LangGraph adapter lets a client answer an interrupt through `forwardedProps` | accepts | [V] ledger received the client's `editedArgs` (node honored it); no record or identity check |
| E6 | Client `state` / forged `messages` are merged into the LangGraph checkpoint by the official adapter | merged | [V] **not observed** in this probe (both negative); source still reads client state/messages in `prepare_stream`; not proven safe |
| E7 | Both lab adapters survive the 24 attacks with an empty ledger | all held | [V] 76 attack tests pass (24 scenarios + extras) on both frameworks |
| E8 | A safe-tool loop that never ends hits the iteration limit through AG-UI | RUN_ERROR | [V] **failed first**: LangGraph's recursion budget reset on every pause/continue; fixed with a per-turn round counter |
| E9 | Approval of `amount: 5` executes | executes | [V] **failed first** on Pydantic AI (`5` vs validated `5.0` digest mismatch, `args_mismatch`); fixed by binding validated arguments |
| E10 | Disconnect never stops a run; replay never executes | holds | [V] holds on both; cancel does not undo an in-flight tool (ledger 1 after cancel) |
| E11 | AG-UI ids appear on the Phase 6 spans, one tree per run | holds | [V] subprocess + loopback collector, both frameworks; `tool_call.id` equals AG-UI `toolCallId` |
| E12 | Pydantic AI treats an empty model reply like LangGraph | same | [V] differs: LangGraph ends normally, Pydantic AI `RUN_ERROR` |
| E13 | A tool exception behaves the same | same | [V] differs: LangGraph returns it to the model, Pydantic AI ends the run (Phase 1 finding, now visible at the protocol) |
