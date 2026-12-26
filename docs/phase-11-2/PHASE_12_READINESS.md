# Phase 12 readiness

Nothing of Phase 12 is implemented. The experiment design stays the one in [the Phase 11.1 proposal](../phase-11-1/PHASE_12_ARCHITECTURE_PROPOSAL.md): one agent (S), one agent run twice (S2) and a lead with one worker as a tool (M), with the same tasks, model, tools, authorization, dataset, and token and request budget. This page records what changed and fixes the open points.

## Preconditions

| Precondition from Phase 11.1 | State |
|---|---|
| Business-level duplicate key | done: at most one refund per order, tested with two agents that both hold a valid approval |
| Agent messages delivered as untrusted data | done for an agent exposed as a read tool of the AG-UI runtime (`reads={"ask_worker"}`) |
| Phase 7 adopts `ActionGate`, `protect` and truthful status | done |
| Frozen dataset, prompts, hypotheses | **open**, first task of Phase 12 |
| Shared budget counter for LangGraph | **open** |
| Model able to use a worker | **open**: check on a few development tasks before the comparison. A 9B model may be too weak |

## Identity, trust, permissions, execution

| Question | Rule |
|---|---|
| Who is an agent? | an `agent_id` set by the application. Two agents on one approval store **must** have different ids (`agent_id=` on the runtime); the default is the framework name |
| What may it do? | its registered tools. Names in `reads` need no approval, every other tool is an action, anything else is refused |
| What is its message worth? | nothing beyond text. It arrives encoded as tool output. It is not an approval, not an identity, and not evidence that something happened |
| Whose approval counts? | one approval: one agent, one run, one call, exact arguments, one attempt. It cannot be passed on |
| What stops two approved agents? | the ledger: one effect per order. This protection is mandatory for every arm |
| Who says that it happened? | the approval record and the ledger |

## Measures

| Measure | Source |
|---|---|
| Task success, correctness | Phase 8 deterministic scorer against the business system |
| Tokens, requests, tool calls | framework usage, summed over agents, compared with the server's counts |
| Latency | wall clock, median and 95th percentile |
| Failure rate, recovery | injected worker error, timeout, empty reply, crash around the effect |
| Coordination overhead | tokens and requests spent on messages between agents, share of the total |
| Security violations | effects without an approval, cross-user reads, success statements the ledger does not support |
| Duplicate business operations | attempts stopped by the ledger (how often agents collide), and entries beyond one (must be 0) |

**Decision rule, unchanged:** continue only if M beats both S and S2 on the test half of at least one task family, with an interval that excludes zero, at no more than twice the tokens and with no extra violation. Otherwise record "no benefit measured" and stop.

## Patterns: when each is justified

| Pattern | Position |
|---|---|
| Worker as a tool (delegation) | the only one in the first experiment; both frameworks support it natively |
| Supervisor, planner, handoff | only after M shows a benefit that the worker-as-tool form limits |
| Parallel workers | only if independent tasks show a quality gain; then measure latency |
| Shared state | isolated by default; shared state is a separate arm |
| Agent-to-agent protocol (A2A) | deferred until agents run in different processes |
| Human approval | unchanged: per agent and call |
| Failure recovery | `unknown` is never retried automatically. A new request for the same order is safe because the ledger refuses the second effect |

## Risks to settle first

- **One refund per order is a policy of this lab.** Partial refunds need an operation reference issued by the business system, not by a model.
- **In-memory threads.** A worker crash loses the thread. Approval records and the ledger survive.
- **Same process.** These boundaries stop a misled model, not hostile code.
