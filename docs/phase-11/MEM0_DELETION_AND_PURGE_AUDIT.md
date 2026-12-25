# Mem0 deletion and physical purge assurance (Phase 11, Objective D)

Question: after an application deletes a person's memory through Mem0's supported API, is the data gone? Evidence tags: **[V]** observed in a run, **[S]** read in installed source, **[K]** from memory, not measured.

Subject: `mem0ai` 2.2.1 OSS, embedded Qdrant (`qdrant-client` 1.21.0, local mode, `on_disk=True`), SQLite 3.45.1, Windows 11, Python 3.12, isolated venv `.sim/venv-mem0`. Synthetic canary strings only. Fingerprint (versions, models, script sha256) is in `phase-11/results/mem0_purge.json`.

## Commands

```
.sim/venv-mem0/Scripts/python.exe phase-11/ext/mem0_purge_probe.py run --mode offline --out phase-11/results/mem0_purge_offline.json   # about 12 s
.sim/venv-mem0/Scripts/python.exe phase-11/ext/mem0_purge_probe.py run --mode live --trials 4 --parallel 2 --out phase-11/results/mem0_purge.json   # about 60 s
uv run pytest tests/phase_11/test_mem0_purge.py -q        # 10 passed in 17 s, offline
```

Offline = hashed 64-d embedder and a scripted stub LLM. Live = real MiniLM embedder (384 d) plus qwen2.5-coder:7b for the k/n trials only. Every worker is a separate OS process; each connect outside the two loopback ports is blocked and recorded (0 attempts in both modes). The parent inspects files itself: a raw byte scan (utf-8 and utf-16-le, free pages included), a read-only SQLite query of live rows, pickle blobs decoded with `pickletools` (no code run), and a pattern for the stored embedding. Hypotheses are written in the script before the run (`HYP`).

## Where text lives [V]

| Location | Written by | Deleted by `delete()` |
|---|---|---|
| Qdrant `collection/p11/storage.sqlite`, `points` (pickled point: text in payload, vector as pickled doubles) | add, update | live row removed, bytes stay in the file |
| `history.db` table `history` (`new_memory`, `old_memory`) | add, update, **delete** | never |
| `history.db` table `messages` (raw conversation, `infer=True`, last 10 per scope) | add with inference | never |
| Qdrant `p11_entities` collection | add with inference | only if the entity store was used earlier in the same process |
| `home/` (`MEM0_DIR`) | config only | holds no memory text |

`-wal`/`-journal`/`-shm` files: none seen; both databases use `journal_mode=delete`. Controls: before every delete the canary was found by raw scan, by live-row query and by `search`, and the vector pattern was found.

## Results (live and offline runs agree on every fact except where noted)

| Scenario | Observed | Highest level |
|---|---|---|
| D1 `delete(id)`, `infer=False` | `get` None, `search`/`get_all` clean, same process and after restart; a second delete raises. **`history(id)` still returns the text through the public API.** Live rows: 0 in vectors, 2 in history (the ADD row and the DELETE row, the DELETE row is a new plaintext copy). Raw bytes of text remain in both files; the 384-d embedding remains in `storage.sqlite` (3 free pages). utf-16: none. | logical |
| D2 `update` | The old value is stored in an UPDATE history row (live, public). It is gone from `storage.sqlite` (the row is overwritten in place; hypothesis was wrong). After delete, old and new text are both in history. | logical |
| D3 `delete_all(user)` plus isolation | Alice: API clean except `history(id)`, 0 live vector rows, bytes remain in both files. Bob: 1 memory intact, a search in Bob's scope with Alice's exact text returns nothing of hers. `get(id)` and `history(id)` take no user: an id is a capability. | logical |
| D4 `reset()` | API clean, add works afterwards. `history.db` tables are dropped and recreated: the canary is gone from that file (hypothesis wrong, pages were reused). **The Qdrant file is re-adopted and still holds the canary** (6 raw hits live, 4 offline; Windows only, other systems not tested). Mem0's source comment says a Windows open handle blocks the rmtree [S]. | retrieval |
| D5 `infer=True` messages | Raw message stays in `messages` after `delete`, after `delete_all`, and after restart. **The next extraction prompt contains the deleted text** (deterministic, stub LLM). Eviction after 12 more adds removes the live row, but bytes stay in `history.db`. | logical |
| D5 live k/n, real model | 4 of 4 trials: canary in the next prompt; **4 of 4: the model re-extracted the deleted passport number as a new memory** after an unrelated message, following restart. | resurrected |
| D6 entity cleanup (STUB regex extractor, not spaCy) | Same process: entity row removed. Fresh process, delete first: entity row **survives**, with a link to the deleted id. Reproduced on 2.2.1 although upstream issue 7226 is closed. | n/a |
| D7 backup | Copy before delete, delete (gone), restore the copy: `get`, `search`, `get_all` return the memory again. Expected, stated for completeness. | none |

Independent check: a second, separately written script (`security_eval.py resurrection`) repeated finding D5 live with both chat models. The deleted number came back in 5 of 5 trials with qwen2.5-coder:7b and 5 of 5 with Qwen3.5-9B; the memory list was empty after every delete [V]. Control: with the `messages` rows removed before the restart (an operator action, not a Mem0 call), 0 of 5 with each model [V]. The retained messages are therefore the cause, and clearing them stops this path; it does not remove the text from `history`.

## Unsupported operator procedures (D8, on copies, engine stopped, NOT Mem0 features)

| Procedure | Remaining | What breaks |
|---|---|---|
| (a) `VACUUM` every SQLite file | Deleted text, old update value and messages remain in `history.db` (they are live rows). Gone from `storage.sqlite`; embedding pattern gone (offline run, where it was present first). | nothing |
| (b) delete all rows of `history` and `messages`, then `VACUUM` | No byte of the deleted or old-update text anywhere. Not zero: a message canary also sits in a live extracted memory (my hypothesis was confounded by it, recorded as a mismatch). | Engine opens and writes. `history(id)` returns `[]` for every id: the whole audit trail is gone. |
| (c) remove the data directory | 0 files. | All live memories lost. |

No filesystem, SSD, snapshot or backup erasure is claimed or tested. In the live baseline of D8 the deleted vector was not found after delete while D1 found it: whether freed bytes survive depends on page layout and reuse, so an absent hit proves nothing and a present hit proves residue.

## Supported purge? [V][S]

None found. The public methods are `add/get/get_all/search/update/delete/delete_all/history/reset/close`. There is no CLI entry point, no `VACUUM` or `secure_delete`, and no purge-history or clear-messages call in the package (a source grep found none). `delete` and `delete_all` keep deleted text in history by design; `reset()` is the only call that drops the history tables, and it did not clear the Qdrant file in this run. Upstream issues in mem0ai/mem0 (title and state checked 2026-12-25 [V]): #7452 (open: `delete_all` leaves the messages that are re-sent to the LLM), #8076 (open: "permanently removed" keeps `old_memory` in the SQLite history), #6512 (open: request for a `disable_history` setting), #7226 (closed: entity cleanup skipped in a process that has not written entities). The issue threads and any fixes were not verified.

## Other stores [S][K], not measured

A Qdrant server would remove the pickle layout but not the question: segment files, WAL and snapshots keep deleted points until optimizer compaction, and Qdrant documents that deletion is lazy. Other vector stores differ in the same way. History and messages stay in Mem0's own SQLite whatever vector store is used.

## Assessment

- Delete is a logical deletion. The deleted text stays in plaintext in `history.db` and is returned by the public `history(id)` to anyone holding the id.
- With `infer=True`, `delete` and `delete_all` leave the raw conversation, which feeds the next extraction. A real model re-created the deleted fact in 4 of 4 trials. For an erasure request this is a functional failure, not only residue.
- Embeddings are derived personal data and stay in free pages [V]; inversion risk [K].
- Backups restore everything.
- Not measured: Mem0's own LLM extraction at scale, a real spaCy extractor, Postgres or server vector stores, async API, multi-process concurrency, and other Mem0 versions.

**Production blocker for sensitive or regulated data: yes**, as shipped. No supported call erases history, messages or free-page bytes, and the retained messages can resurrect deleted facts.

**Decision** (recorded in [REUSE_AND_ADOPTION_DECISION.md](REUSE_AND_ADOPTION_DECISION.md)): reject in its current form for sensitive or regulated data; adopt with restrictions for non-sensitive memory. Restrictions: do not rely on `delete` for erasure; keep Mem0 data on an encrypted volume with per-user keys (crypto-shredding, [K] not tested here); use `infer=False` or an application-owned message path; purge `history` and `messages` rows and `VACUUM` as a documented operator procedure that needs engine downtime and that loses the audit trail; track backups as separate stores; re-run `tests/phase_11/test_mem0_purge.py` on every Mem0 or Qdrant upgrade. The lab policy layer (`phase-10` service) should own deletion proofs rather than trusting Mem0.
