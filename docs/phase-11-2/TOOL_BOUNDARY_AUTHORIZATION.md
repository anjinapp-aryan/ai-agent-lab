# Tool-boundary authorization in the AG-UI service

**Question.** Can anything a client, a model, a memory or another agent sends make an action run without its own valid approval?

**Answer.** No case was found, in either framework.

## The chain

1. The runtime splits its tools once: calculator tools and the names in `reads` are reads, every other registered tool is an action.
2. A proposed action pauses the run. The service stores an approval record with the exact arguments the tool would receive.
3. An authorized person decides. The identity comes from the transport; the payload is exactly `{approved, reason?}`.
4. `ActionGate` claims the approval for this agent, thread, call, tool and argument digest, once.
5. `protect` checks inside the tool body that this worker holds that claim.
6. The ledger accepts one effect per order.

## Results

| Test | Result |
|---|---|
| Direct call of the registered tool, also with a forged call context | refused in the body |
| Call proposed by the model, no approval | paused; nothing runs |
| Resume, replayed resume, replayed start request | one effect |
| Changed arguments (24 Phase 7 attacks) | rejected; the approval stays usable |
| Approval expired or revoked after the decision, before execution | refused at the tool |
| Second attempt after a failed one, after lease and expiry | refused |
| Tool name that is not registered | refused without asking a person |
| Two agents, same thread id, call id and arguments | separate approvals; one cannot use the other's |
| Two processes with the same agent and thread | the second is not taken for the holder of the claim |
| Thread ids such as `a/b`, `a:b`, `a%2Fb` | separate execution ids |
| Two actions with one call id in a message | the run fails, nothing is recorded |
| Two approved refunds at the same moment | one effect ([BUSINESS_IDEMPOTENCY.md](BUSINESS_IDEMPOTENCY.md)) |
| Genuine approved refund | executes once and is confirmed |

## Changes in behaviour

- Phase 7 now has the rule "one approval, one attempt". Before, a failed attempt could be claimed again after its lease ended, even with an expired approval.
- An action needs a plain function (`protect` refuses coroutines).

## Limits

- Any approver may approve any thread, including one's own request (Phase 7).
- With several approvals in one resume, decisions are stored one after the other. If a later one cannot be applied, the earlier one stays recorded as approved; nothing runs until a complete resume arrives.
- Threads are in memory. After a restart an old approval cannot be resumed.
- Not a sandbox: hostile code in the process is out of scope.
