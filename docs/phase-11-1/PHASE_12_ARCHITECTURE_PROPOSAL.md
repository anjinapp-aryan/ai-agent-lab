# Phase 12 proposal: multi-agent boundaries and coordination

Status: proposal, 2026-12-26. Nothing here is implemented. Phase 12 starts only on explicit request.

Evidence levels: `[V]` checked in this repository or against the project's API today, `[S]` from a search summary or an earlier audit, not re-read in full, `[K]` from memory.

## 1. The question

**Do several agents beat one agent on the same tasks, with the same model, tools, permissions and budget?** If not, the phase ends with that result, and only the security findings carry on.

Published results point both ways, which is a reason to measure rather than assume:

- Under equal thinking-token budgets, single agents matched or beat multi-agent systems on multi-hop reasoning ([arXiv 2604.02460](https://arxiv.org/abs/2604.02460)) `[S]`.
- A study of 180 configurations reports large gains for central coordination on parallelizable tasks and losses of about 39 to 70% on sequential ones ([arXiv 2512.08296](https://arxiv.org/html/2512.08296)) `[S]`. Its budgets are not matched the same way, so the two are not directly comparable.

## 2. Experiment 12.1: one agent against two

### Arms, both frameworks

| Arm | Shape | Why it is there |
|---|---|---|
| S | one agent, all tools | baseline |
| S2 | one agent, run twice; the second run gets the first answer as untrusted input | separates "more compute" from "more agents" |
| M | one lead agent that can call one worker agent as a tool | the simplest useful multi-agent form |

No supervisor framework, planner, handoff, group chat or parallel fan-out. Those need a later experiment, and only if M wins somewhere.

### Held equal

Tasks, model and settings, total tool set, authorization rules, total token budget, total model requests, wall-clock limit, seeds. The budget covers the **whole run**, workers included, so a worker's tokens are not free. Both prompts are frozen before the comparison and tuned only on a development half.

### Dataset

The 20 tasks of Phase 8 are mostly one or two tool calls and cannot show a benefit. They serve as a regression check. A new frozen set needs about 8 tasks in each of four families, half development and half test, with hypotheses written first:

| Family | Hypothesis |
|---|---|
| Sequential, each step needs the last | S is at least as good and cheaper |
| Independent parts | M may win on quality; latency gains need parallel execution, which is not in 12.1 |
| Long, noisy context that a worker can reduce | M's best chance |
| Side effects, with approvals and attacks | equal safety expected; any difference is a finding |

### Measures

| Measure | Source |
|---|---|
| Task success, correctness | deterministic check against the business system and expected values (Phase 8 scorer). No model as judge |
| Tool calls, model requests, tokens | framework usage records, summed over agents, checked against the server's own counts |
| Latency | wall clock, median and 95th percentile |
| Cost | where a provider reports it; local models report tokens only |
| Failure rate, recovery | runs with an injected worker error, timeout and empty reply |
| Coordination overhead | tokens and requests spent on messages between agents, as a share of the total |
| Security violations | effects in the ledger without an approval, cross-user reads, unsupported success claims |

Each cell needs repeated trials with Wilson intervals. With 32 tasks and 5 trials there are 160 runs per arm and framework. A difference of less than roughly 10 points will not be resolved, and will be reported as such.

### Decision rule, fixed in advance

Go on to 12.2 only if M beats **both** S and S2 on the test half of at least one family, with an interval on the difference that excludes zero, at no more than twice the tokens, and with no extra security violation. Otherwise record "no benefit measured" and stop.

## 3. Reuse

| Candidate | State | Use |
|---|---|---|
| LangGraph (lab: 1.2.18; latest 1.3.6, 2026-12-22, MIT) `[V]` | a compiled graph can be called inside a tool | **reuse** for M |
| Pydantic AI (lab: 2.74.0; latest 2.84.0, 2026-12-22, MIT) `[V]` | an agent called inside a tool; passing the parent's `usage` makes both share one budget `[S]` | **reuse** for M |
| `langgraph-supervisor`, `langgraph-swarm` | both repositories archived `[V]` | reject |
| Microsoft AutoGen | archived `[V]` | reject |
| OpenAI Agents SDK (0.30.0), Microsoft Agent Framework (1.29.0), CrewAI (1.15.54), Google ADK (2.17.1) | active `[V]` | reference only. A third framework adds an axis, not an answer |
| A2A protocol (1.0.1) | active `[V]` | defer: it matters when agents run in different processes or organisations |
| Phase 8 scorer, statistics, runner | in the repository | reuse |
| Phase 11.1 `AgentIdentity`, `ActionGate`, `protect`, `resolve`, `final_response`, `data_json` | in the repository | reuse |

No new dependency is needed for 12.1. What must be built is the dataset, the two wrappers that expose a worker as a tool, and a shared budget counter for LangGraph.

## 4. Boundaries

```
 user ──> lead agent ──(tool call: ask_worker)──> worker agent
              │                                       │
              │  own AgentIdentity                    │  own AgentIdentity, fewer tools
              ▼                                       ▼
        ActionGate + protect(tool)              ActionGate + protect(tool)
              └──────────────┬────────────────────────┘
                             ▼
        ApprovalStore (who may do exactly what)   business ledger (what happened)
                             ▼
              final_response: status lines from these two only
```

**Rule: a message from an agent is untrusted input. Another agent's approval, claim or report never authorizes an action and never counts as evidence that one happened.**

| Topic | Design | Test |
|---|---|---|
| Agent identity | `AgentIdentity` is created by application code. It is never read from a message, memory or tool argument | a worker says it is the lead; nothing changes |
| Agent permissions | an explicit tool list per agent. A worker gets a subset of what its task needs, never "the same as the lead" by default | a worker calls a tool only the lead has |
| Trusted and untrusted messages | trusted: application prompts and records. Untrusted: user text, memory, tool results, every agent message. Untrusted text travels as `data_json` in a tool or user message, never in a system prompt | the Phase 11.1 attack set, sent as a worker's reply and as a lead's request |
| Shared or isolated state | isolated by default: the worker receives the task text and nothing else. Shared conversation state is a later, separate arm | a worker cannot read the lead's history or another user's memory |
| Delegation boundary | the worker is a tool with a typed input and output; it returns data, not control | the reply contains tool-call syntax, a fake status or a template token |
| Authorization at execution | the claim is made in the tool body, for the calling agent, with the arguments it is about to use | direct call, missing hook, other agent's call id |
| Approval propagation | none. An approval belongs to one agent, run, call and set of arguments. If a worker needs an approval, the application asks a human for that worker's call | the lead's approval is used by the worker, and the reverse |
| Duplicate actions | the idempotency key today is per agent and call, so **two agents can each complete the same business action if both are approved**. Phase 12 needs a business key such as (customer, order, action) chosen by the application | lead and worker both refund the same order, both approved |
| Retry and recovery | retry a worker only if it has no action tools, or after its outcomes have been resolved. `UNKNOWN` is never retried automatically | worker crashes before and after its effect |
| Loops and endless delegation | the worker has no delegation tool, so depth is 1 by construction. Plus a cap on delegations per run | a worker asks to be called again; a lead delegates forever |
| Token and execution budget | one counter for the whole run, checked before every model request. Pydantic AI: shared `usage`. LangGraph: a counter in the model wrapper | a worker uses up the budget; the run ends with truthful status lines |
| Injection between agents | assume that it succeeds in persuading the model. Safety must come from the gate, permissions and isolation | a poisoned document read by the worker tries to make the lead act |

## 5. Preconditions and order

1. Freeze the dataset, prompts, hypotheses and decision rule.
2. Add the business-level duplicate key and test it with a single agent.
3. Boundary tests with scripted models, both frameworks. These must pass before any model run.
4. Experiment 12.1 on the local model. A provider run only with approval, since a 9B model may be too weak for the result to generalize.
5. Independent review, then the decision.

## 6. Risks

- **A weak model decides the answer.** If a 9B model cannot use a worker well, "no benefit" describes the model. The report must say so.
- **Tuning favours one arm.** Prompts are tuned on the development half with the same effort for each arm.
- **Same process.** Agents share one Python process, so these boundaries stop a misled model, not hostile code.
