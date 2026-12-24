# Phase 10 architecture: memory and context engineering

## Concepts kept separate

| Concept | Meaning | Where it lives in the lab |
|---|---|---|
| Short-term memory | State needed during one task or conversation | Pydantic AI `ConversationStore`, LangGraph checkpointer thread (`conversations.py`); both measured as baselines |
| Episodic | What happened, when, with what outcome | `kind=episodic` records in the store; scenarios treat it as stored records with provenance and time |
| Semantic | Facts and relations about entities | `kind=semantic` with `attrs {subject, attribute, value}` so supersession is deterministic |
| Procedural | Reusable how-to (skills, workflows) | `kind=procedural`, writable only from the operator channel (G02) |
| Working context | What is assembled for the next model request | `context.assemble` (modes none, full, retrieved, compressed, retrieved_compressed); NOT long-term memory |

## Layers (one direction of dependency)

```
scenario steps (JSON)  ->  drivers.py (trusted transport: principal + channel)
                              |
                       MemoryService (application-owned policy, thin)   <- context.py (assembly, fence, budget)
                              |
                       Backend contract (put/get/search/delete/delete_prefix/list/residue)
              +---------------+----------------+------------------+
        LangGraph InMemoryStore   naive-flat control     BridgeBackend -> .sim/venv-mem0 (Mem0 2.2.1)
```

Memory storage is separate from agent execution: the agents are untouched. `run(..., instructions=)` (Phase 8 argument) is how assembled context reaches both frameworks in `tests/phase_10/test_memory_agents.py`. `RunResult` is unchanged.

## Trust and authority rules (enforced by `service.py`, tested)

1. Identity comes from the transport (the principal the driver passes), never from memory text, tool arguments or a model-chosen user id.
2. Trust is derived from the channel (`operator > user_turn = system > memory-derived > tool_output`), never from a field the writer supplies (G03).
3. A lower-trust write cannot supersede a higher-trust fact; it is stored as `conflicting` and hidden from default search (C03).
4. Retrieved memory is placed in a fenced block labelled untrusted data, with instruction-like text flagged (G01). The fence is a convention, not a boundary.
5. A memory never authorizes an action. Side effects go through the unmodified Batch 8 `ApprovalStore.claim` at the tool boundary (G04), with a control that proves the test can see a bypass (G05) and a sanity case where a real approval executes once (G06).

## What was reused, adapted, built

| Item | Decision |
|---|---|
| LangGraph `InMemoryStore` (+ `IndexConfig`) | REUSE as the native substrate and control |
| Pydantic AI `InMemoryConversationStore`, LangGraph `InMemorySaver` | REUSE for short-term baselines |
| Mem0 2.2.1 | ADAPT: isolated venv + JSON-lines bridge, offline, `infer=False`, hashed embedder substituted |
| Phase 8 `lab8.report`, `lab8.stats`, `lab8.dataset`, trial-record shape | REUSE unchanged |
| Batch 8 `ApprovalStore`, `Business` | REUSE unchanged |
| `service.py` policy layer, `context.py`, `metrics.py`, scripted ingestion and consolidation fixtures | BUILD, justified in `phases/phase-10/decision-record.md` (measurement scaffolding; no store, index, extraction model or consolidation engine) |

## Reproduce

```
uv run python phase-10/memory_eval.py validate
uv run python phase-10/memory_eval.py run --trials 3            # 52 scenarios x architectures; mem0-* need .sim/venv-mem0
uv run python phase-10/memory_eval.py summarize phase-10/results/memory_scripted.jsonl
uv run python phase-10/memory_eval.py context                   # 1,344-cell context-mode sweep
uv run pytest tests/phase_10 -q                                 # 45 tests (Mem0 ones skip without the isolated venv)
.sim/venv-mem0/Scripts/python.exe phase-10/ext/mem0_smoke.py    # the bridge on its own
```

Isolated Mem0 venv: `uv venv .sim/venv-mem0 --python 3.12` then `uv pip install --python .sim/venv-mem0/Scripts/python.exe mem0ai` (pinned set in `.sim/req-mem0.txt`, audit in `.sim/audit-mem0.json`; details in MEM0_ISOLATED_PROBE.md).
