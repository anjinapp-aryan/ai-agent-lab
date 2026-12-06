# Phase 3 Decision Records

## DR-3.1-1: offline trajectory labels (`phase-03/common/lab3/patterns.py`, Batch 4)

**Decision:** BUILD a 30-line pure function `classify(executions) -> REPEATED_CALL | OSCILLATION | NO_PROGRESS | NONE`. Measurement only.

**Capability needed:** label recorded experiment trajectories, to find out how much a syntactic check can and cannot decide. It is needed to show false alarms and misses as evidence, not to protect anything.

**Existing OSS considered** (audit: [reuse-audit.md](reuse-audit.md#batch-4-focused-audit-loop-repetition-and-no-progress-detection-2026-10-31)):
- `agent-loop-guard` (MIT): the closest match, and the one that nearly replaces this. Not adopted, because adding it is a new dependency for a 1-star, v0.1.1 project whose commits since 2026-04 are documentation, and it is a runtime gate (`ALLOW/WARN/STOP`) rather than an offline label. Its design is the reference.
- Framework limits (`recursion_limit`, `UsageLimits`) and LangChain `ToolCallLimitMiddleware` count events; they do not recognize patterns.
- `agentevals` compares against a reference trajectory. These runaway shapes have no reference.

**What it is:** input is already-recorded `(tool, args, outcome)` tuples. Thresholds: 3+ consecutive identical calls, 2+ exact A,B cycles. Standard library only (`json`).

**Excluded:** it never runs during an agent run, and it cannot retry, stop, block or execute. It is not middleware, not a hook, not a policy. A test asserts it imports nothing but `json` and exposes one function. Fuzzy or semantic matching is deliberately excluded.

**Known weaknesses (measured, kept visible):**
- False alarms on legitimate polling.
- Misses reworded no-progress.
- Cannot decide changing-argument oscillation.
- Counts a framework retry as repetition.

**Revisit if:** a later phase needs runtime protection. In that case, evaluate OSS and framework hooks first; do not promote this function.

## DR-3.1-2: approval record, tool-boundary gate and business ledger fixtures (`phase-03/common/lab3/approvals.py`, `phase-03/b8_worker.py`, Batch 8)

**Decision:** BUILD (measurement fixtures only), after the reuse check below found nothing that provides an approval record.

**Reuse check (Batch 8 brief, section 3):**

| Need | Looked at | Result |
|---|---|---|
| Pause before a tool | LangGraph `interrupt_before` / `interrupt()`, Pydantic AI `requires_approval` / `CallDeferred` | REUSE (native). |
| Durable framework state | LangGraph `InMemorySaver(factory=PersistentDict)` (shipped in `langgraph.checkpoint.memory`); `langgraph-checkpoint-sqlite` / `-postgres` not installed; Pydantic AI message history via `ModelMessagesTypeAdapter` | REUSE `PersistentDict` and the JSON adapter. A sqlite saver would be a dependency (`uv pip install --dry-run`: `langgraph-checkpoint-sqlite 3.1.3` + `aiosqlite` + `sqlite-vec`); it was NOT added. |
| Inline resolution of approvals | Pydantic AI `HandleDeferredToolCalls`, `Hooks(deferred_tool_calls=)` | Not durable and in-process; not used. |
| Tool-boundary interception | LangGraph `ToolNode(wrap_tool_call)`, Pydantic AI `Hooks(tool_execute=)` | REUSE (native hooks carry the gate). |
| Approval record, argument binding, single-winner claim, expiry, revocation, replay result | Both frameworks (docs and source): none. Pydantic AI `DeferredToolResults` is a dict keyed by `tool_call_id`, LangGraph `Command(resume=)` carries any value; neither stores who decided, what was shown, when, or whether it was used. | BUILD, about 130 lines of stdlib `sqlite3`, `hashlib`, `hmac`, `json`. |

**Excluded:** no user-facing approval service, no UI, no policy language, no notification, no retry engine. It is not exported, not used by Phase 1 agents, and not a recommendation to build one: the lab owner decides in a later phase between building, adopting a workflow engine, or using a hosted approval product.

**Known weaknesses (kept visible):** single-host sqlite; the signing key is a constant in the experiment; `PersistentDict` is a pickle (verify before load); lease length is a guess; no audit log beyond the row.

**Revisit if:** a later phase needs a production approval path. Evaluate Temporal / DBOS / LangGraph Platform / Pydantic AI durable-execution capabilities first.

## DR-3.1-3: AgentDojo in a separate environment behind a JSON-lines bridge (`phase-03/sim/dojo_bridge.py`, `phase-03/common/lab3/dojo_adapter.py`, Batch 9)

**Decision:** REUSE AgentDojo (banking suite) unchanged; ADAPT with a bridge and tool builder (about 290 lines of fixture code, no new lab dependency). τ²-bench: **not adopted** (dependency gate failed, below).

**Reuse check:**

| Need | Looked at | Result |
|---|---|---|
| Environment, tools, attacks, utility and security checks | AgentDojo `089ed468` (MIT, 0 advisories in 72 packages) | REUSE as is. |
| Same, stateful mock tasks | τ²-bench `65e418bb` (MIT code; mock fixtures original) | Blocked: `litellm>=1.80.15,<1.82.7` resolves to 1.82.6 with 31 advisories, all fixed only in 1.83+. Not installed for use, not stubbed, not replaced. |
| Dependency conflict | co-install in the lab venv | Rejected: upgrades `langchain-core`, `openai`, `pydantic`. Separate venv instead; lab `pyproject.toml` and `uv.lock` unchanged. |
| Run upstream checks without a process boundary | `run_task_with_pipeline` | Needs an in-process pipeline object, so AgentDojo would have to live in the lab venv. The bridge calls the private `_check_task_result` instead. |
| Tool schemas for two frameworks | `StructuredTool.from_function(args_schema=dict)`, `Tool.from_schema` | REUSE native APIs with the upstream JSON schema. |

**Excluded:** no generic plugin or benchmark framework, no second simulator, no scorer, no change to either agent, no `instructions` argument (not needed offline).

**Known weaknesses (kept visible):** depends on a private upstream method at a pinned commit; the child interpreter path is a convention (`LAB_DOJO_PY` overrides it); one child process per `Bridge`; scripted models only.

**Revisit if:** a live batch is approved (then the `instructions` argument and per-call simulator traces are needed), τ² widens its `litellm` range, or AgentDojo changes `TaskSuite`.

