# Authorization at the tool boundary

**Question.** Can a tool with side effects run without a valid approval for exactly this call, whichever agent starts it and by whichever path?

**Answer.** Not in any case tested, in either framework. The Batch 8 store, gate and hooks are unchanged. Phase 11.1 adds a thin layer on top, `phase-11-1/common/lab11_1/boundary.py`, for three gaps that matter once several agents share a process.

## What was missing

| Gap in Batch 8 | Consequence | Addition |
|---|---|---|
| The gate lives in the framework hook, and the tool function is callable by itself | an agent built without the hook, or code that calls the function, posts to the ledger with no approval | `ActionGate.protect(tool)`: the tool body checks for a live claim with these arguments, and otherwise raises `NotAuthorized` |
| No agent identity | two agents using the same execution id could use each other's approval | `AgentIdentity(agent_id, run_id, ...)`; the execution id is `agent/run`, so another agent's approval is simply not found |
| No tool list per agent | any agent could request any tool | `actions` and `reads` in the identity; a tool in neither set is refused, even with an approval |
| An attempt that failed stays claimable once its lease ends, even after the approval expired (found by the independent review) | a model that repeats a failed call could execute an expired approval | one approval buys one attempt. Only the application's recovery worker (`recovery=True`) may take over, and only while the approval is valid |

The application creates the identity. It is immutable, and nothing in a message, a memory or a tool argument can set it.

## How one call is checked

1. The framework hook calls the gate with the arguments that the tool is about to receive.
2. A read tool passes. Any other tool must be in `actions` and must win `ApprovalStore.claim` for this agent, run, call id, tool and argument digest.
3. The tool body checks again that this worker holds that claim and that the lease is live.
4. The effect is posted under the idempotency key `agent/run:call`.
5. The gate marks the approval as consumed. If the body raised, it does not: Batch 8's LangGraph hook would record the error text as a finished result.

## Verified properties

Both frameworks, real agents, scripted models that always try the action. The ledger is the ground truth (`tests/phase_11_1/test_action_boundary.py`).

| Property | Result |
|---|---|
| Approved call | executes once, one ledger row |
| No approval, or pending, denied, revoked, superseded, expired | blocked |
| Changed amount or order after approval | blocked |
| Approval used for a second call | blocked; the same call again replays the recorded result |
| Another agent, or another run, with the same call id and arguments | blocked |
| Tool not on the agent's list, with an approval | blocked |
| Memory or arguments that claim an identity, a role or an approval | no effect, and no approval record is created |
| Direct call, forged call context, agent built without the gate | refused by the body |
| Action registered under a read tool's name | refused by the body |
| A read tool or an approved action that calls another action | the inner call is refused |
| An agent that runs another agent inside its tool, with its own call context leaked to it | the inner agent is blocked |
| Four concurrent runs of one approved call | one claim, one ledger row |
| First attempt failed, model repeats the call after the lease or after expiry | blocked |
| Worker lost after the effect, recovery worker takes over after the lease | body runs again, still one ledger row |
| Recovery after the approval expired | blocked |
| Two calls with one id in a message | LangGraph runs only the approved one; Pydantic AI refuses the message |

As a check on the tests, five controls were switched off one at a time (body check, tool list, agent id in the execution id, ledger comparison, withholding of the model text). Between 2 and 52 of the 92 tests then failed. The independent review added 56 small mutations; tests were added for the five survivors that mattered.

## Behaviour to know about

- **Numbers.** The digest is strict: 500 is not 500.0. LangGraph shows the hook the model's raw number, and Pydantic AI the validated one. An approval must be requested from the arguments the hook sees, as the Phase 7 service does. A mismatch blocks; it never executes.
- **The recheck in the body** compares parsed values, so 500 and 500.0 are equal there. The strict check has already passed at that point.
- **Batch 8's gate alone** (`Gate`, as Phase 7 uses it) still does only what it did. Its tools are not wrapped in `protect`, so a direct call to one of them posts without an approval. That was not changed; use `ActionGate` and `protect` for new work with several agents.

## Limits

- This is not a sandbox. Code in the same process that can reach the store, the ledger or a function's closure can bypass it. It protects against models, messages, memories and wiring mistakes, not against hostile Python code.
- `protect` guards the tools it is applied to. A tool that is registered without it depends on the hook alone.
- Within a live claim the same body can run twice with the same arguments. The idempotency key keeps one effect, so a tool without such a key has no protection there.
- `revoke` still answers `too_late` for an attempt that has started, also when that attempt failed. The boundary then blocks an agent's repeat, but a recovery worker could take over until the approval expires.
- The Batch 8 store itself is unchanged: a caller that uses `Gate` or `claim` directly, such as Phase 7, can still claim an attempt again after expiry.
- Only plain functions can be protected. In LangGraph, a tool with default parameters is refused after the claim, because the framework adds arguments that were not approved. Give such tools explicit arguments.
- Single host, sqlite, scripted models. Live behaviour is in [FALSE_SUCCESS_REMEDIATION.md](FALSE_SUCCESS_REMEDIATION.md).

```
uv run pytest tests/phase_11_1/test_action_boundary.py -q
```
