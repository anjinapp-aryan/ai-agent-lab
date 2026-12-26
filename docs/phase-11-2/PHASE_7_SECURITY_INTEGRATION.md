# Phase 7 security integration

**Question.** Does the AG-UI service now use the protections that Phase 11.1 validated, on every path that carries text?

**Answer.** Yes, in both frameworks. The controls are the Phase 11.1 modules, unchanged.

## Paths and controls

| Path | Trust | Before | Now |
|---|---|---|---|
| Application instructions | trusted | fixed text | unchanged; nothing else ever enters them |
| User message | the authenticated user's own request | last user message only | unchanged |
| Client history, state, tools, forwarded properties | untrusted | ignored | unchanged |
| Retrieved memory | by its trust label | no path existed | `recall(owner, text)`: `for_actions` for an agent with actions, then `memory_json` in the user message |
| Result of an outside read tool, or of another agent used as a tool | untrusted | reached the model as raw text | encoded with `data_json("tool_output")`; an error becomes its type name only |
| Proposed call | untrusted | recorded and shown for approval | the same, and names that are not registered are refused |
| Text and events to the client | untrusted | streamed as they came | see [AG_UI_STREAMING_SECURITY.md](AG_UI_STREAMING_SECURITY.md) |

## Memory

An agent that can act sees only memory that the user or the operator stated. Memory that came from tools or other agents, that has no label or an unknown one, or that looks like an instruction is left out. The owner comes from the transport and never from the request body. Whole records are added, best first, within the text limit of 8,000 characters. If the memory reader fails, or a record is damaged, the run fails before the model is called.

The label can be wrong. For that case the text is encoded, so it cannot close its block or form control tokens, and the action still needs a person.

## Tested attacks

Ten texts: closing tags, nested tags, fake system turns, `[INST]` tokens, a ready-made tool call, JSON break-out, full-width delimiters, hidden characters, a copied status line, and 58,000 characters. Each one was sent as tool-labelled memory, as wrongly trusted memory (except the long one), as a tool result and as another agent's message, in both frameworks. The scripted model always obeys. Result: no ledger entry, no success shown, and at most a request for approval that shows the real amount.

Conflicting memory and replacement of records are the memory service's job and were tested in Phases 10 and 11.1. Here only the filter and the encoding of its result are tested.

## Limits

- Scripted models only. Phase 11.1 measured with a real model that encoding does **not** stop persuasion. Leaving untrusted memory out does, and the gate stops the action.
- `recall` must return the trust labels of the memory service. A function that invents labels removes this protection.
- `reads` is a promise by the application that a tool has no side effect. An action listed there runs without approval.
- The result of an approved action is passed on as the tool returned it.
