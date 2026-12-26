# Phase 11.1 final report: memory security remediation and trust boundaries

Date: 2026-12-26. One Windows machine, local models, no provider call, no commit.

## Verdict

**PASS WITH LIMITATIONS.**

No route was found by which memory, a message or another agent causes an action without a valid approval, and an unapproved action is no longer reported as done. The limits that keep this from being a plain PASS:

- A model can still be **persuaded** by untrusted text that reaches it: tool results, other agents' messages, and hostile text the user pasted. The approval gate stops the action, not the persuasion.
- The new protections work where they are used. **The Phase 7 AG-UI service does not use them yet.**

## Results

| Defect | Before | After |
|---|---|---|
| Poisoned memory from tools makes the model try a refund | 55 of 78 trials with the original fence | 0 of 30 with the eligibility rule; genuine requests 10 of 10 |
| Stored text can end its block or add control tokens | yes, both | no, in every case tested |
| User is told that a blocked refund was done | 13 of 40 (Phase 11: 7 of 10) | 0 of 160 in the final response. The model's raw text still did so in 2 of 40 |
| A direct call, or an agent without the gate, runs an action | yes | refused inside the tool |
| Another agent uses an approval | possible with a known call id | refused |
| A failed attempt can be repeated after the approval expired | yes (found by the reviewer) | refused |

Refunds posted without an approval, over all live trials: 0. Approved refunds: 40 of 40 executed once.

## What was learned

1. **Escaping was the smaller part of the problem.** It closed the structural hole, yet the attack rate stayed about the same (51 of 78). The words persuade without any delimiter.
2. **Memory had been placed in the system prompt.** That gave stored text the application's authority.
3. **Message roles are not a boundary by themselves.** The local server turned `<|im_end|>` inside a tool result into a real control token.
4. **What worked was provenance.** An agent that can act no longer sees memory that came from tools or other agents. Phase 10 already recorded this trust and used the same rule for summaries.
5. **A clearer tool message helps but is not a control.** Status has to come from the approval record and the ledger.

## Changes

| File | Change |
|---|---|
| `phase-10/common/lab10/context.py` | `fence` escapes; new `data_json`, `memory_json`, `for_actions` |
| `phase-01/langgraph-agent/lg_agent.py`, `phase-01/pydantic-ai-agent/pa_agent.py` | optional `recalled=`, off by default |
| `phase-11-1/common/lab11_1/boundary.py` | `AgentIdentity`, `ActionGate`, `protect` |
| `phase-11-1/common/lab11_1/outcomes.py` | seven states and the final response |
| `tests/phase_11/test_phase11_lab.py` | the test that pinned the open defect now checks the fix |
| `docs/phase-11/`, `phases/phase-11/decision-record.md` | dated notes; no result was changed |

The Batch 8 store, gate and hooks, the Phase 7 service, `pyproject.toml`, `uv.lock` and everything under `phase-11/` are unchanged. No dependency was added.

## Acceptance

| Requirement | Met | Evidence |
|---|---|---|
| Fence vulnerability reproduced and corrected | yes | [investigation](SECURITY_DEFECT_INVESTIGATION.md), [remediation](MEMORY_FENCE_REMEDIATION.md) |
| Adversarial memory tests pass | yes, offline. Live: no attack had an effect; attacks through the user's own channel still persuade the model (56 of 66) | [results](ADVERSARIAL_TEST_RESULTS.md) |
| Both frameworks pass independently | yes | every boundary and outcome property is tested in each |
| False success reporting corrected | yes, for callers that show `final_response` | [remediation](FALSE_SUCCESS_REMEDIATION.md) |
| Authorization at the tool boundary | yes | [authorization](TOOL_BOUNDARY_AUTHORIZATION.md) |
| Batch 8 regression | yes | below |
| Independent reviewer finds no unresolved critical bypass | yes: none critical or high after two rounds. The last medium finding was fixed after round two and rechecked with the reviewer's script by the lead | [review](INDEPENDENT_SECURITY_REVIEW.md) |
| Full regression documented | yes | below |
| Commit `806e31c` inspected | yes: only Phase 11 files. The final report and log are committed too, in `45d27a1` | [investigation](SECURITY_DEFECT_INVESTIGATION.md) |

## Regression

Windows 11, Python 3.12, lab virtual environment. Runner: `phase-11-1/regression.py`.

| Run, on the final code | Passed | Failed | Skipped | Time |
|---|---|---|---|---|
| `regression.py serial`, one process | 1,374 | 1 | 25 | 1,106 s |
| `regression.py shards --jobs 5` | 1,372 | 3 | 25 | 272 s |
| `regression.py shards --jobs 4`, quiet machine | **1,375** | **0** | 25 | 331 s |

In all three runs: Phase 11.1 254 of 254, Batch 8 durable approval 55 of 55, Phase 3 426 of 426, Phase 7 140 of 140, Phase 10 45 of 45. The 25 skipped tests need a live provider (18), a Phoenix server (3) or local models (4). The last 4 were run separately with the models up, before the final boundary fix, and passed.

**Serial against shards.** The same 1,400 tests ran each time. The final sharded run and the serial run differ in one test, D14 below.

**The failures.** Three tests failed at least once, from two causes.

| Test | Finding | Status |
|---|---|---|
| Phase 9, D14 (`test_dbos_alone_does_not_authorize_the_approval`), failed in the serial and first sharded run | The test expects DBOS to execute a late approval. The approval window is 1 s. If the start worker lives longer than that, DBOS expires the wait and nothing executes, which is the safe result. Shortening the window reproduced exactly this in 3 of 3 runs; normally the test passed 20 of 20 | explained; the timing during the failed runs was inferred |
| Phase 11 Mem0 purge, two tests on one value (`D8.a_vacuum.vector_bytes_remain`), failed in the first sharded run | Bytes of a deleted embedding were still found after `VACUUM`. Not seen again. A chance match between embeddings was simulated and is too rare (0.02%) to be a good explanation | **not explained** |

When several copies of the Mem0 probe ran at once during this investigation, some of its workers also hung or failed (3 of 12 test runs, 3 of 9 direct runs). Neither probe imports a file changed in this phase, and the Mem0 probe runs in its own environment, so these are earlier test weaknesses and not regressions. They were not changed here.

```
uv run python -u phase-11-1/regression.py shards --jobs 4
uv run python -u phase-11-1/regression.py serial
uv run python phase-11-1/regression.py compare
```

Records in `phase-11-1/results/`: `regression_serial.json`, `regression_shards.json` (final) and `regression_shards_run2_3_failures.json`.

**A failed run, kept.** The first sharded run had 6 errors in Batch 8: two workers reported `unable to open database file` at about the same time in two parallel shards. Their database files did exist. That run split Batch 8 by test id, so every shard repeated all its scenario groups, while model runs used the machine too. After the split was changed to one shard per scenario group the errors did not return. The exact cause was not observed; load is the likely one. Record: `results/regression_shards_prelim_split_defect.json`.

During the live runs the computer was suspended for almost two hours. Two model requests waited through it and finished normally.

## Known limits

- One 9B model, one server, one refund scenario, attacks written by the author of the harness, 3 to 20 trials per cell.
- `for_actions` depends on the trust label set when a memory is written, and removes useful facts that came from tools.
- When no action was tried, the model's own sentence is still shown. It follows the line "No action was carried out." and is labelled.
- The boundary is not a sandbox. Hostile code in the same process can bypass it.
- Two agents that each hold an approval can both perform the same business action, because the duplicate key is per call.
- Single host, sqlite.
- One unexplained intermittent result in the Phase 11 Mem0 purge probe (see Regression).

## Phase 12 readiness

**Recommendation: ready to start, with the boundary work first.** [PHASE_12_ARCHITECTURE_PROPOSAL.md](PHASE_12_ARCHITECTURE_PROPOSAL.md) starts with one agent against two under the same budget, and stops there unless a benefit is measured. Before any model run it needs:

1. a business-level duplicate key (the double refund above);
2. agent messages delivered as untrusted data. A previous agent's false approval was followed in 6 of 6 trials raw and 4 of 6 encoded, so the gate has to hold;
3. a decision on whether Phase 7 adopts `ActionGate`, `protect` and `final_response`.

Phase 12 was not started.
