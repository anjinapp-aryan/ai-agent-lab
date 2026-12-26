# Phase 11.1 decision record

## DR-11.1-1 ADAPT: escape the Phase 10 fence, add a JSON form

- **Need:** stored text must not end its block or add control tokens.
- **Reused:** Python `json` and `xml.sax.saxutils.escape`, the message types of both frameworks. Provider guidance is cited in `docs/phase-11-1/MEMORY_FENCE_REMEDIATION.md`.
- **Added:** `\u` escapes for delimiter look-alikes and hidden characters. The standard functions do not cover those, and a model server read `<|im_end|>` in content as a control token.
- **Rejected:** a random delimiter per request, because it does not stop control tokens. Injection classifiers were not evaluated.

## DR-11.1-2 COMPOSE: provenance decides what an agent with action tools may see

Encoding did not lower the attack rate, so `for_actions` applies the trust rule that `consolidate` already used. Cost: facts that came from tools must be read again. Memory goes into the user message, since `recalled=` made the test model decline genuine requests.

## DR-11.1-3 BUILD: a thin action boundary and outcome resolver

- **Need:** agent identity, a check inside the tool body, one attempt per approval, and a status the model cannot write.
- **Searched:** both frameworks pause for approval but do not record, bind or expire one (Batch 8). Pydantic AI `requires_approval` and LangGraph `interrupt` have the same limit. Batch 8 has the store and gate, but no identity and no check in the body.
- **Built:** `boundary.py` and `outcomes.py`, on the unmodified Batch 8 store, gate and hooks. No new storage, registry or agent runtime.
- **Exit:** if a framework provides argument-bound, single-use approvals per agent, replace the boundary and keep the outcome check.

## DR-11.1-4 Batch 8 and Phase 7 left unchanged

The reviewer suggested adding an expiry check to `ApprovalStore.claim`. It was put in `ActionGate` instead, because the brief asks to preserve Batch 8 and its recorded recovery results depend on it. Phase 7 therefore keeps the old behaviour until it adopts `ActionGate`.
