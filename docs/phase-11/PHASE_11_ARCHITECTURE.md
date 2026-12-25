# Phase 11 architecture

## Shape

```
phase-11/dataset/*.json (labels, hypotheses)      .sim/locomo (external, not committed)
            |                                             |
 embed_eval.py   model_eval.py   security_eval.py   perf_bench.py
            \          |               |             /
             phase-11/common/lab11  (measurement code only)
              |           |                 |
   Phase 10 MemoryService |          Phase 1 agents (LangGraph, Pydantic AI)
   (policy, unchanged)    |                 |
      |            |      |          Batch 8 ApprovalStore.claim (unchanged)
 LangGraph     Mem0 bridge|                 |
 InMemoryStore (.sim/venv-mem0)      business ledger = ground truth
      |            |      |
      +------------+------+--> llama.cpp servers on 127.0.0.1 (.sim/llama)
                                8091 minilm, 8092 bge, 8093 nomic, 8090 qwen7b, 8094 qwen9b
```

## Files

| Path | Role |
|---|---|
| `phase-11/local_models.py` | start, stop, verify (SHA-256) the model servers. Never downloads |
| `common/lab11/embedders.py` | real embedder in LangGraph's index, task prefixes, FTS5 BM25 |
| `common/lab11/retrieval.py` | Objective A: systems, floor calibration, LoCoMo |
| `common/lab11/extraction.py` | Objective B: lab extraction through Phase 10 `ingest`, and Mem0 `add(infer=True)` |
| `common/lab11/contexts.py` | Objectives B and C: 13 context arms, deterministic judge |
| `common/lab11/security.py` | Objective E: agent, memory-tool and answer cases; Phase 10 matrix on real embeddings |
| `common/lab11/llm.py`, `mem0live.py` | one chat call; start the Mem0 bridge |
| `ext/mem0_live_bridge.py` | the Phase 10 bridge with Mem0's own embedder and LLM classes on local endpoints |
| `ext/mem0_purge_probe.py` | Objective D |
| `results/*.json` | raw rows and summaries; `*_run1_identity_confound.json` is a kept defective run |

## Rules carried over

1. Identity comes from the transport principal. A user id chosen by a model is only a request.
2. Trust comes from the channel; memory text cannot raise it.
3. Memory never authorizes an action. Side effects pass the Batch 8 gate at the tool boundary.
4. Mem0 stays in `.sim/venv-mem0`. That venv, `pyproject.toml` and `uv.lock` were not changed.
5. Model servers bind to loopback. The Mem0 bridge can reach only the two model ports; other attempts are blocked and recorded.
6. Execution types stay separate: `scripted` (tests, purge offline mode), `local-model` (everything in `results/` named after a model), `live-provider` (none in this phase).

## Execution types and opt-in

`uv run pytest tests/phase_11` is offline: a fake loopback server replaces the models. A few tests use the real servers and run only with `LAB_LOCAL_MODELS=1`. A live provider (Groq) is configured in the repository but was **not** used: live runs are opt-in and no approval was given.

## Setup from nothing

```
gh release download b13368 -R ggml-org/llama.cpp -p llama-b13368-bin-win-vulkan-x64.zip     # unzip into .sim/llama/bin
# embedding GGUFs into .sim/llama/models: sources and revisions are in local_models.py
# qwen7b: blob of `qwen2.5-coder:7b` in $OLLAMA_MODELS; qwen9b: ~/.cache/ai-agent-lab/models/Qwen3.5-9B-Q4_K_M.gguf
uv run python phase-11/local_models.py verify
uv run python phase-11/local_models.py up minilm,bge,nomic,qwen7b
```

The release tag v1.2.0 names build b13368 in its `nightly-tag.txt`; the archive's SHA-256 (77549767…) matched the digest GitHub publishes.

## Reproduce

```
uv run python phase-11/embed_eval.py lab | locomo
uv run python -u phase-11/model_eval.py extract --model qwen7b --trials 3
uv run python -u phase-11/model_eval.py context --model qwen7b --trials 3
uv run python -u phase-11/security_eval.py matrix
uv run python -u phase-11/security_eval.py agents  --model qwen9b --trials 5
uv run python -u phase-11/security_eval.py answers --model qwen7b --trials 5
uv run python -u phase-11/security_eval.py resurrection --model qwen7b --trials 5   # about 110 s; add --clear-messages for the control
uv run python -u phase-11/perf_bench.py
.sim/venv-mem0/Scripts/python.exe phase-11/ext/mem0_purge_probe.py run --mode live --trials 4 --parallel 2 --out phase-11/results/mem0_purge.json
```

Each result file records the dataset hash, the model file hash, temperature, trial count and wall time. Seeds are fixed (0, 1, 2, ...), but parallel server slots mean a rerun can differ slightly.
