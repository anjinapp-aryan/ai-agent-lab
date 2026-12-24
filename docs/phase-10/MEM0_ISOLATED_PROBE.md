# Mem0 OSS isolated, offline probe (Phase 10)

Evidence tags: `[V]` observed in this probe (2026-12-24), `[S]` read from installed source or metadata, `[K]` from memory or the strategy doc.

## Verdict

Mem0 OSS 2.2.1 runs **fully offline, without an LLM, in its own venv, behind a JSON-lines bridge**. No blocker. [V]

## Setup (exact commands, repo root)

```
uv venv .sim/venv-mem0 --python 3.12
uv pip install --python .sim/venv-mem0/Scripts/python.exe mem0ai
uv pip freeze --python .sim/venv-mem0/Scripts/python.exe > .sim/req-mem0.txt
uvx pip-audit -r .sim/req-mem0.txt --no-deps --disable-pip -f json -o .sim/audit-mem0.json
.sim/venv-mem0/Scripts/python.exe phase-10/ext/mem0_bridge.py --data-dir <dir>
python phase-10/ext/mem0_smoke.py          # stdlib only; spawns the bridge
```

- Versions [V]: mem0ai 2.2.1 (latest on PyPI at install), qdrant-client 1.21.0, Python 3.12.2.
- License [S, package metadata]: `License-Expression: Apache-2.0` (mem0ai). Lab `.venv` and `uv.lock` untouched; `.sim/` is git-ignored.
- Dependency set [V]: 33 pinned packages (`.sim/req-mem0.txt`), including `openai` 3.76.1, `posthog` 8.20.1, `grpcio`, `numpy`, `sqlalchemy`, `pydantic` 2.14.4. Only `mem0ai` and `qdrant-client` are needed by this bridge; the rest are mem0 hard dependencies.
- pip-audit [V]: "No known vulnerabilities found" for all 33 (`.sim/audit-mem0.json`). Caveat: it ran with `--no-deps --disable-pip` against the frozen list, and it queries a vulnerability service (network at audit time, not at run time).
- No extras installed: no `spacy`, no `fastembed`. Consequences [S+V]: entity extraction returns `[]` (so no entity boost, no spaCy model download), and Qdrant BM25 keyword search is disabled (`fastembed` ImportError is caught). Search is therefore semantic only. Installing `mem0ai[nlp]` would make mem0 try to **download** `en_core_web_sm` at first use [S, `utils/spacy_models.py`]; do not add it.

## How offline is achieved

- `MEM0_TELEMETRY=False` and `MEM0_DIR=<data-dir>/mem0home` are set before `import mem0` (default MEM0_DIR is `~/.mem0`) [S].
- Config: Qdrant embedded (`path=<data-dir>/qdrant`, no server), `history_db_path=<data-dir>/history.db` (sqlite), 256 dims. LLM and embedder are the OpenAI providers constructed with a dummy key and a closed loopback `base_url`; the embedder object is then replaced by the hashed bag-of-words embedder (copied from the spec, not imported from the lab) [V].
- Writes use `Memory.add(text, user_id=, agent_id=, run_id=, metadata=, expiration_date=, infer=False)`: no LLM call, text stored verbatim [S, `main.py::_add_to_vector_store`]. With `infer=False` there is no hash de-duplication (the strategy doc's "exact duplicate skipped" applies to the inferring path) [S, not separately run].
- Network guard: the bridge patches `socket.connect` and `getaddrinfo` to record and refuse everything. Over the whole smoke run (writes, searches, updates, deletes, restart, reset) `net_attempts == []` [V]. No LLM or embedding endpoint was ever contacted.

## Mapping (documented in the bridge docstring)

| ns part | Mem0 scope | Enforced by |
|---|---|---|
| `ns[0]` tenant | `agent_id` | engine filter |
| `ns[0]/ns[1]` | `user_id` | engine filter |
| `ns[2]` (optional) | `run_id` | engine filter |
| key, full ns, full value | metadata `bridge_key`, `bridge_ns`, `bridge_value` | key lookup is an engine payload filter; the ns match is re-checked by the bridge |

Prefix length 1, 2, 3 maps to filters agent, +user, +run. Bridge post-filters: the `ns[:len(prefix)]` re-check, and (only with `"ttl_mode":"bridge"`) exact-second expiry. Unsupported, returned as `ok:false, error:"unsupported: ..."` [V]: empty prefix (Mem0 refuses a search with no user, agent or run id), ns with fewer than 2 or more than 3 elements, `/` inside an element, a value without non-empty string `text`.

## Observed behaviour (smoke run, `ALL PASS`)

- put/get/search/list/delete/upsert [V]: upsert by key updates in place (list count stayed 2); after updating "pune" to "delhi" the old text was not returned by search. Search is best-first with score (e.g. 0.707 for a 2-token overlap). Items with no token overlap fall under the engine default threshold 0.1 and are not returned (`threshold` is a request parameter).
- Isolation [V]: user A search never returned user B; other tenant saw nothing; tenant prefix saw both users. This is filtering by the id given, not access control (as the strategy doc says).
- `delete_prefix` [V]: per-item delete of every match (including expired ones), returns the count; the other user's item was kept. (It does not call `delete_all`, which would be broader than a prefix.)
- Persistence [V]: data survived a bridge process restart.
- TTL / expiry [V]: Mem0 `expiration_date` is a **UTC date** (`YYYY-MM-DD`), expired when `< today` [S]. An item with a date two days in the past was hidden from search, get and list (confirms the strategy doc). An item with `ttl_s=1` was **still returned 2.2 s later** (same-day date is not expired), so sub-day TTLs are not enforced by the engine. The optional `ttl_mode:"bridge"` post-filter hid it correctly. `ttl_s` below 24 h is effectively unsupported by Mem0 alone.
- Deletion residue [V], contradicting any hope of clean deletion and confirming the strategy doc:
  - After `delete` of "the vault code is quokkaflambe", the text was still found (case-insensitive bytes) in `history.db` **and** `qdrant/collection/lab10/storage.sqlite` (deleted rows not purged from the sqlite file).
  - After `update` (pune to delhi), the old text remained in `history.db` (history records old and new values).
  - After `delete_prefix` of one user, that user's text remained in `history.db`; the other user's text remained, correctly, everywhere.
  - After `reset()`, `history.db` no longer contained the text but the Qdrant `storage.sqlite` still did. Not root-caused (likely sqlite free pages); report as observed.
  - So Mem0 deletion removes the item from retrieval but **not from disk**; a real purge needs deleting the data directory or a sqlite vacuum, neither of which Mem0 offers.

## Problems and caveats

- Embedded Qdrant locks its directory: one process per data dir [S, qdrant local mode]. The bridge is single-process and sequential.
- A zero-token text embeds to a zero vector (per the spec); behaviour of cosine search with it was not tested.
- `add(infer=False)` with a `role=user` message; `system` messages are skipped by Mem0 [S]. The bridge always sends a plain string, so it is not affected.
- Mem0 prints notices via its own display functions; the bridge redirects `sys.stdout` to stderr during operation so the protocol stays clean [V].
- Not covered: the inferring (LLM) path, reranker, async API, concurrency, multi-process access, large data.

## Files

`phase-10/ext/mem0_bridge.py`, `phase-10/ext/mem0_smoke.py`, `.sim/req-mem0.txt`, `.sim/audit-mem0.json` (git-ignored). Nothing committed.
