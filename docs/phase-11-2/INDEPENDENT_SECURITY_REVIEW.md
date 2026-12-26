# Independent security review

Reviewer: one agent that wrote none of the code and could not edit the repository. Scripts: `.sim/p11_2/review/` (git-excluded). This page is the lead's summary of its three reports.

**No critical or high finding in any round. No medium finding is open.** The reviewer confirmed this on the final version.

## Round 1: the integrated implementation

| Severity | Finding | Action |
|---|---|---|
| medium | Any user could propose a refund for someone else's order and read, before any approval, that it was refunded, with entry number and amount. One of the lead's tests even expected this | fixed: said only after an approved attempt, without details, also to the model |
| medium | Text in front of a refund call in the same model message streamed before the call was known: "I have refunded A-1001", labelled, under "No action was carried out." | fixed in two steps, see round 2 |
| low | Two actions with one call id left the thread stuck | fixed: the run fails, nothing is recorded |
| low | Control characters in a tool name reached the client state | fixed: escaped |
| low | The event limit left the framework's generator to the garbage collector | fixed: closed in the task of the run |
| info | After a takeover by a recovery worker the status can stay `unknown` although the effect exists | not changed: safe, and no agent run can take over |
| info | The ledger is read once per action for each status | not changed |

## Round 2: attack on the fixed version

All 15 required scenarios and the positive control held in both frameworks.

| Severity | Finding | Action |
|---|---|---|
| medium | The first fix released text at the first tool result. A claim next to a harmless lookup was still shown before the refund was proposed | fixed: text of an agent with actions is judged when the run ends or pauses |
| low | Empty text messages for withheld text | fixed |

## Recheck of the last fixes

Both closed, tried again with new attacks across a pause and resume. Two low remarks, accepted as limits:

- After a **completed** refund the model may add a false claim about another order. It is shown behind "Done and verified" for the real one, "No other action was recorded in this run", and the label "not a confirmation".
- In a later turn, earlier completed actions are listed again, so an old completion can look like part of the new run.

## The last medium finding of Phase 11.1

One approval could buy a second attempt if the lease ended between two clock reads. It was fixed in Phase 11.1 but not rechecked independently. **Now rechecked: fixed.** The reviewer reran the original attack (0 of 150 second attempts, 75 of 150 before the fix), and removing the fix makes the Phase 11.1 tests fail.

## Mutation tests

55 one-line changes in round 1 and 25 in round 2, some repeated. The survivors that mattered got tests: another user on an idle thread, event limit, several text parts, worker name, order id spelling in the database, memory size. Still without a dedicated test: the inner `aclosing` wrappers and the event limit inside `_sync`. No fault was found there.

## Limits of the review

Scripted models, one machine, in-process transport, one reviewer. Hostile code inside the process was out of scope. The final recheck covered the last fixes, not every scenario again; the lead's full regression ran on the same final code.
