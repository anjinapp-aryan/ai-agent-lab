# Phase 11.2 decision record

## DR-11.2-1 REUSE: Phase 7 runs on the Phase 11.1 gate

`RunGate` is `ActionGate` plus a progress callback; it decides nothing. The thread's execution id becomes `agent_id/quoted thread id`, because the client chooses thread ids and `/` and `:` separate the parts of the idempotency key. For ordinary ids the value is the same as before. The Batch 8 store, gate and hooks and the Phase 11.1 modules are unchanged.

A tool name that is not registered is now refused by the gate. LangGraph used to ask a person to approve it.

## DR-11.2-2 BUILD: status in front of streamed text (`lab7/truth.py`)

- **Need:** the model must not be able to tell a user that a refused, failed or unfinished action was done, and streaming should keep working.
- **Considered:** (a) hold all text until the run ends: safe, but ends streaming; (b) stream unchanged and mark events in metadata: existing clients would show the false sentence; (c) put the recorded status in front of the text and then stream.
- **Chosen:** (c) for agents without actions, (a) for the text of agents with actions. (c) was tried for all agents first; the review showed that a model can claim an action before it proposes it, so the true status is known only when the run ends. Calls, results and states stream live for all agents. If an action of the turn is not completed, the status replaces the text.
- **Exit:** if AG-UI gets a standard event for the state of a business action, move the states there and keep the text rule.

## DR-11.2-3 ADAPT: one effect per business operation

- **Need:** two agents with two valid approvals must not refund an order twice.
- **Chosen:** a unique index on `(kind, upper(order_id))` of the existing ledger table. It is atomic, survives crashes, and binds every writer, including the Batch 8 class.
- **Rejected:** a separate idempotency store (a second truth that can disagree with the ledger); a key that includes the amount (5.00 and 5.01 would both pass); a check in the gate (not atomic with the effect).
- **Policy:** one refund and one credit per order. Order ids outside `[A-Za-z0-9_-]` are refused, not normalized.

## DR-11.2-4 ADAPT: event allow-list

Only text and tool-call events of a runtime are forwarded. Pydantic AI also forwards events that a tool puts in its return metadata, which would let a tool write the client's state, and model reasoning, which is unlabelled model text.
