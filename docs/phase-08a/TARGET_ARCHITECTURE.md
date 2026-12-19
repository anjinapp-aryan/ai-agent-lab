# Current and Target Architecture

Phase 8A, 2026-12-19. Index: [PHASE_8A_EXECUTIVE_SUMMARY.md](PHASE_8A_EXECUTIVE_SUMMARY.md). Pillar and roadmap diagrams are in [SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md](SIX_PILLAR_AGENT_ENGINEERING_ARCHITECTURE.md) (diagram 3) and [CONSOLIDATED_MAJOR_PHASE_ROADMAP.md](CONSOLIDATED_MAJOR_PHASE_ROADMAP.md) (diagram 4). The current-state facts come from [EXISTING_PROJECT_CAPABILITY_AUDIT.md](EXISTING_PROJECT_CAPABILITY_AUDIT.md) and `CLAUDE.md`.

## 1. Current architecture (diagram 1)

Sources: module layout under `phase-01/common/lab_common`, `phase-02/common/lab2`, `phase-03/common/lab3`, `phase-07/common/lab7`, `CLAUDE.md` "Architecture". Solid boxes exist; the dashed box is the optional local viewer outside the lockfile.

```mermaid
flowchart TB
  subgraph FW["External frameworks, unmodified"]
    LG["LangGraph 1.2.18"]
    PA["Pydantic AI 2.74.0"]
  end
  subgraph H1["Phase 1 harness: lab_common"]
    TOOLS["Shared tools, prompts, MAX_STEPS"]
    SCEN["Scenarios and deterministic scorer"]
    RR["RunResult and ToolCallRecord"]
    CFG["Config and envfile"]
    TRC["Tracing policy, redaction, obs.traced_run"]
  end
  subgraph AG["Agent wrappers"]
    LGA["lg_agent.py"]
    PAA["pa_agent.py"]
  end
  subgraph EXP["Experiment layers"]
    L2["lab2: wire capture, scripted models, selection, security, concurrency"]
    L3["lab3: trajectory, patterns, slow_server, dojo_adapter"]
    APP["lab3.approvals + b8_worker Gate: sqlite approval, ledger"]
  end
  subgraph SVC["Phase 7 service"]
    L7["lab7 AguiService, Starlette, AG-UI events"]
  end
  SAMPLES["custom/agent samples"]
  SIM[".sim venvs: AgentDojo, official ag-ui-langgraph probe"]
  PHX["Phoenix via uvx, loopback, optional"]:::opt
  TESTS["tests: 504 test functions, offline gate for live tests"]

  TOOLS --> LGA
  TOOLS --> PAA
  LGA --> LG
  PAA --> PA
  LGA --> RR
  PAA --> RR
  RR --> SCEN
  CFG --> LGA
  CFG --> PAA
  TRC -.-> LGA
  TRC -.-> PAA
  TRC -.-> PHX
  L2 --> LGA
  L2 --> PAA
  L3 --> LGA
  L3 --> PAA
  APP --> L3
  L7 --> APP
  L7 --> LGA
  L7 --> PAA
  L3 --> SIM
  SAMPLES --> LG
  SAMPLES --> PA
  TESTS --> L2
  TESTS --> L3
  TESTS --> L7
  classDef opt stroke-dasharray: 5 5
```

Properties worth keeping: both agents wrap the same plain functions; `RunResult` is framework-neutral; experiment code sits beside the frameworks, not inside them; heavy third-party systems live in separate environments.

Weaknesses (from the audit): scorer and scenarios are small; no model-comparison or cost layer; process-global tracing; no durable engine, memory, sandbox, MCP or delegation layer; three document trees.

## 2. Target architecture (diagram 2)

Principle: **preserve framework-native behavior; add experiment infrastructure beside the frameworks; add external systems only in isolated environments; every side-effecting capability passes the one gate.**

```mermaid
flowchart TB
  subgraph FW["External frameworks, native behavior preserved"]
    LG["LangGraph"]
    PA["Pydantic AI"]
  end
  subgraph CORE["Lab core, stays small"]
    HARN["Harness: shared tools, scenarios, RunResult, wrappers"]
    GATE["Tool-boundary gate and approval store, frozen reference control"]
    POL["Telemetry policy and redaction"]
  end
  subgraph MEAS["Measurement layer, Major 8"]
    ITASK["Inspect tasks wrapping lab scenarios"]
    BASE["Stored regression baselines and variance reports"]
    DET["Deterministic scorer remains the oracle"]
  end
  subgraph EXTP["External systems, each in its own environment"]
    INS["Inspect AI venv"]
    DOJO["AgentDojo venv"]
    DUR["Durable engine: DBOS first"]
    MEM["Memory engine under test: Graphiti or Hindsight, conditional"]
    MCP["MCP SDK and local test servers"]
    SBX["Sandbox provider"]
    PHX["Phoenix viewer, local only"]
  end
  subgraph EXPR["Experiment layers per pillar"]
    X1["Runtime and durability experiments"]
    X2["Memory and context experiments"]
    X3["Delegation boundary experiments"]
    X4["Untrusted tool experiments"]
  end
  FIND["Findings index and decision records"]

  HARN --> LG
  HARN --> PA
  X1 --> HARN
  X2 --> HARN
  X3 --> HARN
  X4 --> HARN
  X1 --> DUR
  X2 --> MEM
  X4 --> MCP
  X4 --> SBX
  X1 --> GATE
  X2 --> GATE
  X3 --> GATE
  X4 --> GATE
  ITASK --> HARN
  ITASK --> INS
  DET --> ITASK
  BASE --> ITASK
  HARN -.-> POL
  POL -.-> PHX
  DOJO --> ITASK
  X1 --> FIND
  X2 --> FIND
  X3 --> FIND
  X4 --> FIND
  ITASK --> FIND
```

What changes versus today:

| Change | Why | Cost control |
|---|---|---|
| Measurement layer added | Claims need variance, cost and cross-model evidence | Inspect is a file-based tool; deterministic scorer stays the oracle |
| One gate for every side effect | Each new capability is a new place where approval, binding and replay can break | Gate is reused unmodified; new capabilities are tested against its attack format |
| External systems each isolated | Precedent: AgentDojo, Phoenix, official ag-ui-langgraph probe; avoids pulling `langchain-core`, `openai`, `pydantic` upgrades into the lab environment | Environments are git-excluded and documented per phase |
| Findings index | Three doc trees today | One table, maintained as part of each phase's closing |

What deliberately does not change: both frameworks stay unmodified and compared; AG-UI backend stays as built; no new agent loop, tracing exporter, memory store, tool registry, workflow engine, MCP or A2A implementation.

## 3. Relationship between external frameworks and the internal experiment layer (diagram 5)

```mermaid
flowchart LR
  subgraph OUT["Outside the lab: owned upstream"]
    F1["LangGraph"]
    F2["Pydantic AI"]
    E1["Inspect AI"]
    E2["Durable engine"]
    E3["Memory engine"]
    E4["MCP SDK and sandbox"]
  end
  subgraph ADP["Thin adapters: translate, never decide"]
    A1["_fill extractors to RunResult"]
    A2["Wrappers: wrap_tool_call, Hooks"]
    A3["Event translators to AG-UI"]
    A4["Isolated-venv bridges: JSON lines, HTTP"]
  end
  subgraph IN["Inside the lab: owned here"]
    R["RunResult contract"]
    S["Scenarios and scorers"]
    G["Gate and approval record: authority"]
    P["Telemetry policy"]
    X["Experiments, hypotheses, findings"]
  end
  F1 --> A1
  F2 --> A1
  F1 --> A2
  F2 --> A2
  F1 --> A3
  F2 --> A3
  E1 --> A4
  E2 --> A4
  E3 --> A4
  E4 --> A4
  A1 --> R
  A2 --> G
  A3 --> G
  A4 --> R
  R --> S
  S --> X
  G --> X
  P -.-> X
```

Rules this diagram encodes (already stated in `CLAUDE.md` and Phase 7; recorded here as the architecture's invariants):

1. An adapter translates; it never becomes the source of truth. `RunResult` and the approval record are the lab's.
2. Authority never moves into a framework, a protocol, a memory engine or a durable engine. A checkpoint or message history is never an approval record.
3. Retrieved memory, MCP tool descriptions and tool output are untrusted input.
4. Any run through a bridge that changes the model call path (Inspect `agent_bridge()`) is labelled as a different mode, never mixed with native runs.
5. Heavy or default-telemetry systems run in their own environment with telemetry verified off.

## 4. Complexity guard

The target adds one environment per external system and one findings index. It adds no new service, database or UI to the lab core. If a phase would need one, that is a signal to stop and write a decision record under the reuse policy.
