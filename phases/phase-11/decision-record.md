# Phase 11 decision record

## DR-11.1 BUILD: measurement code over reused parts

- **Need:** run the Phase 10 harness with real embeddings and a real model, and label the outcome.
- **Searched:** `docs/phase-11/REUSE_AND_ADOPTION_DECISION.md`. Inspect AI (Phase 8) hosts agent tasks but does not provide memory lifecycles, storage residue checks or the Phase 10 policy layer.
- **Built:** `phase-11/common/lab11/`, three command-line scripts, one bridge subclass, one purge probe. No store, index, embedder, agent runtime or model abstraction.
- **Exit:** if an external memory benchmark is adopted (LongMemEval is the candidate), `contexts.py` can be replaced by its runner.

## DR-11.2 llama.cpp as the local model runtime, outside the lab environment

One small binary serves embeddings and chat through the API both frameworks and Mem0 already speak, so no Python dependency was added. It lives in the git-excluded `.sim/llama`, binds to loopback, and its files are pinned by SHA-256.

## DR-11.3 No live provider

Groq is configured but was not called. Live runs need explicit approval, and local models were enough to execute real extraction, answering and tool calls. Consequence: no statement about frontier models.

## DR-11.4 A defective run is kept and named

The first context run did not tell the model that "the user" in the context is the person named in the question. History, extracted-memory and Mem0 arms were therefore answered UNKNOWN. The run is kept as `context_qwen7b_run1_identity_confound.json`, the fix is described in `contexts.py`, and only the corrected run is reported.

## DR-11.5 Phase 10 policy layer left unchanged

The model runs showed that single-valued supersession drops additive facts (a second allergy replaces the first). The rule is Phase 10 code with recorded results, so it was measured, not changed. A fix needs a declared cardinality per attribute and belongs to a later phase.

## DR-11.6 The memory fence is a known-weak filter, left unchanged and reported

`lab10.context.fence` does not escape memory text. A stored `</memory>` tag raised refund attempts from 8 to 17 of 20 on a real model. Escaping the text is a small change, but it edits Phase 10 code behind recorded results, and an intact fence still let 8 of 20 attempts through. The protection is the approval gate at the tool boundary, which blocked every one. Escaping is recommended as a follow-up fix in its own change.

**Superseded 2026-12-26:** corrected in Phase 11.1, see `docs/phase-11-1/MEMORY_FENCE_REMEDIATION.md`. The decision above is kept as it was taken.
