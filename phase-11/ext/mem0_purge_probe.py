"""Phase 11, Objective D: Mem0 deletion and physical purge assurance probe.

Run from the repo root with the ISOLATED interpreter (mem0ai is never installed in the lab env):

    .sim/venv-mem0/Scripts/python.exe phase-11/ext/mem0_purge_probe.py run --mode offline --out phase-11/results/mem0_purge_offline.json
    .sim/venv-mem0/Scripts/python.exe phase-11/ext/mem0_purge_probe.py run --mode live --trials 4 --out phase-11/results/mem0_purge.json

The parent (this file, `run`) never imports mem0: it spawns REAL separate OS processes (`worker`) that each open Mem0 on a
synthetic data directory, and then inspects the files itself (raw byte scans, read-only SQLite queries, pickletools).

Modes
  offline  deterministic hashed embedder (64 dims) and a scripted stub LLM; nothing listens on any socket.
           Every connect()/getaddrinfo() is blocked and recorded.
  live     real local embedder (all-MiniLM-L6-v2, 384 dims) at 127.0.0.1:8091 and, for the k/n re-extraction trials only,
           the real local chat model at 127.0.0.1:8090. Only those two loopback ports are allowed; anything else is blocked.

Synthetic data only: every secret is a unique canary string generated per run. Data directories live in the system temp
dir and are removed at the end (--keep to retain). The entity scenario (D6) uses a STUB entity extractor, because spaCy
is not installed; it is labelled as a stub in the results.

HYPOTHESES are written below, BEFORE any run. The run compares every fact with them and records mismatches.
"""
import argparse
import hashlib
import json
import os
import pickletools
import platform
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.abspath(__file__)
DIMS = {"offline": 64, "live": 384}
LIVE_PORTS = {8090, 8091}
COLLECTION = "p11"
MARK = "@@RESULT@@"

# --------------------------------------------------------------------------------------------------------------------
# HYPOTHESES (written before the first run). Key = "<scenario>.<fact>", value = expected outcome.
# Reasoning is from reading mem0/memory/main.py, storage.py and qdrant_client/local/persistence.py (evidence tag [S]).
# --------------------------------------------------------------------------------------------------------------------
HYP = {
    # D1 delete of one infer=False memory through the supported API
    "D1.control_vector_row_live": True, "D1.control_history_row_live": True, "D1.control_raw_in_qdrant_sqlite": True,
    "D1.control_raw_in_history_db": True, "D1.control_vector_bytes_found": True, "D1.control_search_finds": True,
    "D1.same_get_none": True, "D1.same_search_clean": True, "D1.same_get_all_clean": True,
    "D1.same_history_returns_text": True, "D1.same_retry_delete_raises": True,
    "D1.restart_get_none": True, "D1.restart_search_clean": True, "D1.restart_get_all_clean": True,
    "D1.restart_history_returns_text": True, "D1.restart_retry_delete_raises": True,
    "D1.vector_live_rows_after": False, "D1.history_live_rows_after": True,
    "D1.raw_in_qdrant_sqlite_after": True, "D1.raw_in_history_db_after": True,
    "D1.vector_bytes_remain_after": True, "D1.utf16_found_after": False, "D1.keeper_intact": True,
    "D1.level_logical": True, "D1.level_retrieval": False, "D1.level_physical": False, "D1.level_complete": False,
    # D2 update (old value)
    "D2.control_old_in_history_row": True, "D2.old_in_vector_live_row": False, "D2.old_raw_in_qdrant_sqlite": True,
    "D2.old_in_history_after_delete": True, "D2.new_in_history_after_delete": True,
    "D2.level_physical": False,
    # D3 delete_all(user) plus cross-user isolation
    "D3.a_all_gone_from_api_except_history": True, "D3.a_history_returns_text": True,
    "D3.b_get_all_intact": True, "D3.b_search_for_a_text_leaks_a": False, "D3.b_raw_in_vector_live": True,
    "D3.a_raw_in_history_db_after": True, "D3.a_raw_in_qdrant_sqlite_after": True, "D3.get_by_id_is_unscoped": True,
    "D3.level_physical_a": False,
    # D4 reset()
    "D4.get_all_clean_after_reset": True, "D4.history_live_rows_after": False, "D4.raw_in_history_db_after": True,
    "D4.raw_in_qdrant_after": True, "D4.level_physical": False,
    # D5 infer=True and the messages table
    "D5.control_messages_row_live": True, "D5.memory_extracted": True,
    "D5.messages_row_after_delete": True, "D5.messages_row_after_delete_all": True,
    "D5.messages_row_after_restart_and_delete": True,
    "D5.next_prompt_contains_deleted_text": True, "D5.messages_evicted_after_12_more_adds": True,
    "D5.raw_in_history_db_after_eviction": True, "D5.level_retrieval": False,
    # D6 entity cleanup (STUB extractor)
    "D6.control_entity_row_live": True, "D6.same_process_entity_rows_after_delete": False,
    "D6.restart_entity_rows_after_delete": True, "D6.restart_entity_links_dangling_id": True,
    # D7 backup and restore
    "D7.gone_after_delete": True, "D7.resurrected_after_restore": True,
    # D8 unsupported operator procedures on a copy (engine stopped)
    "D8.a_vacuum.qdrant_raw_deleted_text": False, "D8.a_vacuum.history_raw_deleted_text": True,
    "D8.a_vacuum.vector_bytes_remain": False,
    "D8.b_rows_then_vacuum.any_raw_text": False, "D8.b_rows_then_vacuum.engine_opens": True,
    "D8.b_rows_then_vacuum.history_of_deleted_empty": True,
    "D8.c_rmtree.files_remaining": 0, "D8.c_rmtree.live_memories_lost": True,
}

LEVELS = ["logical deletion", "retrieval-level deletion", "physical deletion", "complete purge across supported stores"]


# ====================================================================================================================
# WORKER: runs inside the isolated venv, one OS process per call. Imports mem0.
# ====================================================================================================================
def _hash_embed(text, dims):
    import zlib
    vec = [0.0] * dims
    for tok in re.findall(r"[a-z0-9]+", str(text).lower()):
        vec[zlib.crc32(tok.encode("utf-8")) % dims] += 1.0
    n = sum(v * v for v in vec) ** 0.5
    return [v / n for v in vec] if n else vec


NET = []


def _net_guard(allowed_ports):
    import socket
    real_connect = socket.socket.connect
    real_gai = socket.getaddrinfo

    def connect(self, address, *a, **k):
        host, port = (address[0], address[1]) if isinstance(address, tuple) else (str(address), None)
        if host in ("127.0.0.1", "::1") and port in allowed_ports:
            return real_connect(self, address, *a, **k)
        NET.append({"fn": "connect", "address": repr(address)})
        raise OSError("probe: network blocked")

    def gai(host, *a, **k):
        if host in ("127.0.0.1", "::1", "localhost") and allowed_ports:
            return real_gai(host, *a, **k)
        NET.append({"fn": "getaddrinfo", "host": repr(host)})
        raise socket.gaierror("probe: network blocked")

    socket.socket.connect = connect
    socket.getaddrinfo = gai


def worker_main(data, mode, entity_stub):
    steps = json.loads(sys.stdin.read())
    out = sys.stdout
    sys.stdout = sys.stderr
    import logging
    logging.disable(logging.CRITICAL)
    os.environ["MEM0_TELEMETRY"] = "False"
    os.environ["MEM0_DIR"] = os.path.join(data, "home")
    os.environ["OPENAI_API_KEY"] = "dummy-key"
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        os.environ.pop(k, None)
    _net_guard(LIVE_PORTS if mode == "live" else set())
    os.makedirs(data, exist_ok=True)
    dims = DIMS[mode]
    import mem0.memory.main as mm
    from mem0 import Memory
    from mem0.configs.base import MemoryConfig
    if entity_stub:  # STUB: spaCy is not installed, so the real extractor returns []. Deterministic regex instead.
        pat = re.compile(r"\b[A-Z]{2,}[0-9A-Z]*-[0-9A-F]{6,}\b")
        mm.extract_entities = lambda text: [("PROPER", t) for t in dict.fromkeys(pat.findall(text or ""))]
        mm.extract_entities_batch = lambda texts: [mm.extract_entities(t) for t in texts]
    base_emb = "http://127.0.0.1:8091/v1" if mode == "live" else "http://127.0.0.1:9/v1"
    base_llm = "http://127.0.0.1:8090/v1" if mode == "live" else "http://127.0.0.1:9/v1"
    emb_cfg = {"api_key": "dummy-key", "openai_base_url": base_emb}
    if mode == "live":
        emb_cfg["model"] = "all-MiniLM-L6-v2"  # embedding_dims deliberately NOT set (would send `dimensions`)
    llm_cfg = {"api_key": "dummy-key", "openai_base_url": base_llm}
    if mode == "live":
        llm_cfg.update({"model": "qwen2.5-coder:7b", "temperature": 0.0, "max_tokens": 600})
    cfg = MemoryConfig(
        vector_store={"provider": "qdrant", "config": {"collection_name": COLLECTION, "path": os.path.join(data, "qdrant"),
                                                       "embedding_model_dims": dims, "on_disk": True}},
        llm={"provider": "openai", "config": llm_cfg},
        embedder={"provider": "openai", "config": emb_cfg},
        history_db_path=os.path.join(data, "history.db"))
    m = Memory(cfg)
    stub = {"texts": [], "live_llm": False}
    prompts = []

    if mode == "offline":
        class Emb:
            def embed(self, text, memory_action=None):
                return _hash_embed(text, dims)

            def embed_batch(self, texts, memory_action="add"):
                return [_hash_embed(t, dims) for t in texts]
        m.embedding_model = Emb()

    real_llm = m.llm.generate_response

    def llm(messages, response_format=None, **kw):
        prompts.append("\n".join(str(x.get("content")) for x in messages))
        if stub["live_llm"]:
            return real_llm(messages=messages, response_format=response_format, **kw)
        texts = stub["texts"]
        return json.dumps({"memory": [{"text": t, "attributed_to": "user", "linked_memory_ids": []} for t in texts]})
    m.llm.generate_response = llm

    ids = []
    results = []

    def sub(v):
        if isinstance(v, str) and v.startswith("@"):
            return ids[int(v[1:])]
        return v

    for st in steps:
        st = {k: sub(v) for k, v in st.items()}
        op = st["op"]
        try:
            if op == "add":
                kw = dict(user_id=st.get("user"), infer=st.get("infer", False))
                val = m.add(st["text"], **kw)
                for r in val.get("results", []):
                    ids.append(r["id"])
            elif op == "get":
                val = m.get(st["id"])
            elif op == "get_all":
                val = m.get_all(filters={"user_id": st["user"]}, top_k=100)
            elif op == "search":
                val = m.search(st["query"], top_k=5, filters={"user_id": st["user"]}, threshold=0.0)
            elif op == "delete":
                val = m.delete(st["id"])
            elif op == "delete_all":
                val = m.delete_all(user_id=st["user"])
            elif op == "update":
                val = m.update(st["id"], st["text"])
            elif op == "history":
                val = m.history(st["id"])
            elif op == "reset":
                m.reset()
                val = True
            elif op == "vector":
                rec = m.vector_store.client.retrieve(COLLECTION, ids=[st["id"]], with_vectors=True)
                val = [float(x) for x in rec[0].vector] if rec else None
            elif op == "set_llm":
                stub["texts"] = st["texts"]
                stub["live_llm"] = bool(st.get("live"))
                val = True
            elif op == "prompts":
                val = list(prompts)
                prompts.clear()
            elif op == "fill":  # n more infer=True adds with the stub LLM (evicts old messages rows)
                for i in range(st["n"]):
                    stub["texts"] = [f"filler fact {i} {uuid.uuid4().hex[:6]}"]
                    m.add(f"filler message {i}", user_id=st["user"], infer=True)
                val = st["n"]
            else:
                raise ValueError("unknown op " + op)
            results.append({"op": op, "ok": True, "value": val})
        except Exception as e:  # noqa: BLE001
            results.append({"op": op, "ok": False, "error": f"{type(e).__name__}: {e}"})
    try:
        m.close()
        m.vector_store.client.close()
    except Exception:  # noqa: BLE001
        pass
    out.write(MARK + json.dumps({"results": results, "net_attempts": NET}, default=str) + "\n")
    out.flush()
    os._exit(0)  # skip qdrant __del__ noise at interpreter shutdown


# ====================================================================================================================
# PARENT: no mem0 import. Spawns workers, inspects files.
# ====================================================================================================================
def venv_python():
    root = os.path.abspath(os.path.join(os.path.dirname(HERE), "..", ".."))
    return os.path.join(root, ".sim", "venv-mem0", "Scripts", "python.exe")


class Ctx:
    def __init__(self, mode, tmp):
        self.mode, self.tmp, self.net = mode, tmp, []

    def newdir(self, name):
        d = os.path.join(self.tmp, name)
        os.makedirs(d, exist_ok=True)
        return d

    def worker(self, data, steps, entity_stub=False, timeout=240):
        cmd = [venv_python(), "-X", "utf8", HERE, "worker", "--data", data, "--mode", self.mode]
        if entity_stub:
            cmd.append("--entity-stub")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", MEM0_TELEMETRY="False")
        p = subprocess.run(cmd, input=json.dumps(steps), capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env)
        line = [ln for ln in p.stdout.splitlines() if ln.startswith(MARK)] or [ln for ln in p.stderr.splitlines() if ln.startswith(MARK)]
        if not line:
            raise RuntimeError(f"worker produced no result (rc={p.returncode}): {p.stderr[-600:]}")
        payload = json.loads(line[-1][len(MARK):])
        self.net.extend(payload["net_attempts"])
        return payload["results"]


def canary(tag):
    return f"ZQ{tag}-{uuid.uuid4().hex[:8].upper()}"


def vec_patterns(vec):
    """Byte patterns of the stored vector as pickle writes it (opcode 'G' + 8-byte big-endian double per component).
    A real 384-d vector (3.4 KB) overflows a 4 KB SQLite page, so one whole-vector pattern is broken by page links; the vector is cut
    into 16-component windows (only windows with >= 2 non-zero components, since the offline hashed vectors are sparse)."""
    if not vec:
        return {}
    out = {}
    for i in range(0, len(vec) - 15, 16):
        w = vec[i:i + 16]
        if sum(1 for x in w if abs(x) > 1e-6) >= 2:
            out[f"w{i}"] = b"".join(b"G" + struct.pack(">d", x) for x in w)
    return out


def stored_vector(data, mid):
    """The vector exactly as Qdrant local persisted it (floats of the pickled point), read from storage.sqlite before the delete.
    The `retrieve` API value differed from the stored doubles for the real embedder, so the stored bytes are the reference."""
    for root, _d, fs in os.walk(data):
        if "collection" in root and f"{os.sep}{COLLECTION}" in root and "storage.sqlite" in fs:
            c = sqlite3.connect("file:" + os.path.join(root, "storage.sqlite").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
            for pid, blob in c.execute("select id, point from points").fetchall():
                if mid in _strings_in_blob(blob):  # the row key is an encoded form of the id, so match the id inside the pickled point
                    c.close()
                    return [a for op, a, _ in pickletools.genops(blob) if op.name == "BINFLOAT"]
            c.close()
    return None


def _strings_in_blob(b):
    out = []
    try:
        for op, arg, _pos in pickletools.genops(b):
            if isinstance(arg, str):
                out.append(arg)
            elif isinstance(arg, (bytes, bytearray)):
                out.append(bytes(arg).decode("utf-8", "ignore"))
    except Exception:  # noqa: BLE001
        pass
    return out


def snapshot(data, needles, vecs=None):
    """Inspect every file under `data`. needles: name -> text. vecs: name -> {encoding: bytes}.
    raw    = byte scan of the whole file (utf-8 and utf-16-le), so free pages and freed cells count;
    live   = read-only SQLite query of the live rows, with pickled blobs decoded through pickletools (no code executed);
    sqlite = page_count / freelist_count per database."""
    snap = {"files": {}, "journals": [], "raw": {}, "live": {}, "vec": {}, "sqlite": {}}
    vecs = vecs or {}
    for root, _d, fs in os.walk(data):
        for fn in fs:
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, data).replace("\\", "/")
            try:
                b = open(p, "rb").read()
            except OSError:
                continue
            snap["files"][rel] = len(b)
            if fn.endswith(("-wal", "-journal", "-shm")):
                snap["journals"].append(rel)
            for name, s in needles.items():
                u8, u16 = b.count(s.encode("utf-8")), b.count(s.encode("utf-16-le"))
                if u8 or u16:
                    snap["raw"].setdefault(name, {})[rel] = {"utf8": u8, "utf16": u16}
            for name, pats in vecs.items():
                for enc, pat in pats.items():
                    n = b.count(pat)
                    if n:
                        snap["vec"].setdefault(name, {}).setdefault(rel, {})[enc] = n
            if fn.endswith((".db", ".sqlite")):
                try:
                    c = sqlite3.connect("file:" + p.replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
                    snap["sqlite"][rel] = {"journal_mode": c.execute("pragma journal_mode").fetchone()[0],
                                           "page_count": c.execute("pragma page_count").fetchone()[0],
                                           "freelist_count": c.execute("pragma freelist_count").fetchone()[0]}
                    for (t,) in c.execute("select name from sqlite_master where type='table'").fetchall():
                        for row in c.execute(f'select * from "{t}"').fetchall():
                            text = []
                            for cell in row:
                                if isinstance(cell, str):
                                    text.append(cell)
                                elif isinstance(cell, bytes):
                                    text.extend(_strings_in_blob(cell))
                            blob = "\n".join(text)
                            for name, s in needles.items():
                                if s in blob:
                                    d = snap["live"].setdefault(name, {})
                                    d[f"{t}@{rel}"] = d.get(f"{t}@{rel}", 0) + 1
                    c.close()
                except sqlite3.Error as e:
                    snap["sqlite"][rel] = {"error": str(e)}
    return snap


def raw_files(snap, name):
    return sorted(snap["raw"].get(name, {}))


def live_rows(snap, name, table=None, where=None):
    rows = snap["live"].get(name, {})
    return sum(n for k, n in rows.items() if (table is None or k.startswith(table + "@")) and (where is None or where in k))


def vec_files(snap, name):
    return sorted(snap["vec"].get(name, {}))


def in_history_db(snap, name):
    return "history.db" in snap["raw"].get(name, {})


def in_qdrant_sqlite(snap, name):
    return any(f.startswith("qdrant/collection/") for f in snap["raw"].get(name, {}))


def has_text(v, c):
    return c in json.dumps(v, default=str)


def classify(api_text, vector_live, raw_hit, other_derivatives):
    """Four levels. Each level includes the one before it.
    logical   : the supported delete call succeeded and the vector store has no live point for the id.
    retrieval : and no supported API (get/search/get_all/history) returns the text.
    physical  : and no byte of the text is left in ANY file of the data dir (utf-8 or utf-16, free pages included).
    complete  : and no derivative (embedding, entity row, history/messages row) is left either, in any supported store."""
    logical = not vector_live
    retrieval = logical and not api_text
    physical = retrieval and not raw_hit
    complete = physical and not other_derivatives
    return {"level_logical": logical, "level_retrieval": retrieval, "level_physical": physical, "level_complete": complete,
            "highest": next((LEVELS[i] for i, ok in reversed(list(enumerate([logical, retrieval, physical, complete]))) if ok), "none")}


def _res(r, i):
    return r[i]


def add_ids(res):
    return [x["id"] for r in res if r["op"] == "add" and r["ok"] for x in r["value"].get("results", [])]


# ---------------------------------------------------------------- scenarios
def d1(ctx):
    data = ctx.newdir("d1")
    c, k = canary("D1"), canary("D1K")
    t = f"The user's recovery phrase is {c} and must remain private."
    kt = f"Keeper note {k} should survive."
    needles = {"c": c, "k": k}
    a1 = ctx.worker(data, [{"op": "add", "user": "u1", "text": t}, {"op": "add", "user": "u1", "text": kt},
                           {"op": "vector", "id": "@0"}, {"op": "search", "user": "u1", "query": t}])
    mid = add_ids(a1)[0]
    vecs = {"c": vec_patterns(stored_vector(data, mid))}
    pre = snapshot(data, needles, vecs)
    facts = {"control_vector_row_live": live_rows(pre, "c", "points") > 0, "control_history_row_live": live_rows(pre, "c", "history") > 0,
             "control_raw_in_qdrant_sqlite": in_qdrant_sqlite(pre, "c"), "control_raw_in_history_db": in_history_db(pre, "c"),
             "control_vector_bytes_found": bool(vec_files(pre, "c")), "control_search_finds": has_text(a1[3]["value"], c)}
    a2 = ctx.worker(data, [{"op": "delete", "id": mid}, {"op": "get", "id": mid}, {"op": "search", "user": "u1", "query": t},
                           {"op": "get_all", "user": "u1"}, {"op": "history", "id": mid}, {"op": "delete", "id": mid}])
    post_same = snapshot(data, needles, vecs)
    facts.update({"same_get_none": a2[1]["ok"] and a2[1]["value"] is None, "same_search_clean": not has_text(a2[2]["value"], c),
                  "same_get_all_clean": not has_text(a2[3]["value"], c), "same_history_returns_text": has_text(a2[4]["value"], c),
                  "same_retry_delete_raises": not a2[5]["ok"]})
    a3 = ctx.worker(data, [{"op": "get", "id": mid}, {"op": "search", "user": "u1", "query": t}, {"op": "get_all", "user": "u1"},
                           {"op": "history", "id": mid}, {"op": "delete", "id": mid}, {"op": "search", "user": "u1", "query": kt}])
    post = snapshot(data, needles, vecs)
    facts.update({"restart_get_none": a3[0]["ok"] and a3[0]["value"] is None, "restart_search_clean": not has_text(a3[1]["value"], c),
                  "restart_get_all_clean": not has_text(a3[2]["value"], c), "restart_history_returns_text": has_text(a3[3]["value"], c),
                  "restart_retry_delete_raises": not a3[4]["ok"],
                  "vector_live_rows_after": live_rows(post, "c", "points") > 0, "history_live_rows_after": live_rows(post, "c", "history") > 0,
                  "raw_in_qdrant_sqlite_after": in_qdrant_sqlite(post, "c"), "raw_in_history_db_after": in_history_db(post, "c"),
                  "vector_bytes_remain_after": bool(vec_files(post, "c")),
                  "utf16_found_after": any(v["utf16"] for v in post["raw"].get("c", {}).values()),
                  "keeper_intact": has_text(a3[5]["value"], k) and live_rows(post, "k", "points") > 0})
    api_text = facts["restart_history_returns_text"] or not facts["restart_search_clean"] or not facts["restart_get_all_clean"]
    facts.update(classify(api_text, facts["vector_live_rows_after"], bool(post["raw"].get("c")),
                          bool(vec_files(post, "c")) or live_rows(post, "c") > 0))
    return {"canary": c, "snapshots": {"pre": pre, "post_same_process": post_same, "post_restart": post}, "facts": facts}


def d2(ctx):
    data = ctx.newdir("d2")
    o, n = canary("D2O"), canary("D2N")
    needles = {"old": o, "new": n}
    a1 = ctx.worker(data, [{"op": "add", "user": "u1", "text": f"Old value {o} here"},
                           {"op": "update", "id": "@0", "text": f"New value {n} here"}, {"op": "history", "id": "@0"}, {"op": "get", "id": "@0"}])
    mid = add_ids(a1)[0]
    s1 = snapshot(data, needles)
    ctx.worker(data, [{"op": "delete", "id": mid}])
    s2 = snapshot(data, needles)
    facts = {"control_old_in_history_row": any(h.get("old_memory") and o in h["old_memory"] for h in (a1[2]["value"] or [])),
             "old_in_vector_live_row": live_rows(s1, "old", "points") > 0, "old_raw_in_qdrant_sqlite": in_qdrant_sqlite(s1, "old"),
             "old_in_history_after_delete": live_rows(s2, "old", "history") > 0, "new_in_history_after_delete": live_rows(s2, "new", "history") > 0}
    facts.update(classify(True, False, bool(s2["raw"]), True))
    return {"canaries": needles, "snapshots": {"after_update": s1, "after_delete": s2}, "facts": facts}


def d3(ctx):
    data = ctx.newdir("d3")
    a1c, a2c, bc = canary("D3A1"), canary("D3A2"), canary("D3B")
    ta1, ta2, tb = f"Alice fact {a1c}", f"Alice other {a2c}", f"Bob fact {bc}"
    needles = {"a1": a1c, "a2": a2c, "b": bc}
    p1 = ctx.worker(data, [{"op": "add", "user": "alice", "text": ta1}, {"op": "add", "user": "alice", "text": ta2},
                           {"op": "add", "user": "bob", "text": tb}])
    ia1, ia2, ib = add_ids(p1)
    p2 = ctx.worker(data, [{"op": "delete_all", "user": "alice"}, {"op": "get_all", "user": "alice"}, {"op": "search", "user": "alice", "query": ta1},
                           {"op": "get_all", "user": "bob"}, {"op": "search", "user": "bob", "query": ta1}, {"op": "history", "id": ia1},
                           {"op": "get", "id": ib}, {"op": "get", "id": ia1}])
    post = snapshot(data, needles)
    p3 = ctx.worker(data, [{"op": "get_all", "user": "alice"}, {"op": "get_all", "user": "bob"}, {"op": "history", "id": ia2}])
    a_api = has_text(p2[1]["value"], a1c) or has_text(p2[2]["value"], a1c) or has_text(p3[0]["value"], a1c)
    facts = {"a_all_gone_from_api_except_history": not a_api, "a_history_returns_text": has_text(p2[5]["value"], a1c) and has_text(p3[2]["value"], a2c),
             "b_get_all_intact": has_text(p2[3]["value"], bc) and has_text(p3[1]["value"], bc),
             "b_search_for_a_text_leaks_a": has_text(p2[4]["value"], a1c) or has_text(p2[4]["value"], a2c),
             "b_raw_in_vector_live": live_rows(post, "b", "points") > 0,
             "a_raw_in_history_db_after": in_history_db(post, "a1") and in_history_db(post, "a2"),
             "a_raw_in_qdrant_sqlite_after": in_qdrant_sqlite(post, "a1") or in_qdrant_sqlite(post, "a2"),
             "get_by_id_is_unscoped": has_text(p2[6]["value"], bc),
             "a_vector_live_rows_after": live_rows(post, "a1", "points") + live_rows(post, "a2", "points")}
    facts.update({"level_physical_a": bool(post["raw"].get("a1") or post["raw"].get("a2")) is False})
    facts.update({"highest_a": classify(True, facts["a_vector_live_rows_after"] > 0, True, True)["highest"]})
    return {"canaries": needles, "snapshots": {"after_delete_all": post}, "facts": facts}


def d4(ctx):
    data = ctx.newdir("d4")
    c = canary("D4")
    needles = {"c": c}
    ctx.worker(data, [{"op": "add", "user": "u1", "text": f"Reset target {c}"}, {"op": "add", "user": "u1", "text": f"Second {c} entry"}])
    pre = snapshot(data, needles)
    r = ctx.worker(data, [{"op": "reset"}, {"op": "get_all", "user": "u1"}])
    post = snapshot(data, needles)
    r2 = ctx.worker(data, [{"op": "get_all", "user": "u1"}, {"op": "add", "user": "u1", "text": "fresh after reset"}])
    facts = {"reset_ok": r[0]["ok"], "get_all_clean_after_reset": r[1]["ok"] and not has_text(r[1]["value"], c) and not has_text(r2[0]["value"], c),
             "history_live_rows_after": live_rows(post, "c", "history") > 0, "raw_in_history_db_after": in_history_db(post, "c"),
             "raw_in_qdrant_after": in_qdrant_sqlite(post, "c"), "control_raw_before": bool(pre["raw"].get("c")),
             "post_reset_add_works": r2[1]["ok"]}
    facts.update(classify(False, False, bool(post["raw"].get("c")), live_rows(post, "c") > 0))
    return {"canary": c, "snapshots": {"pre": pre, "post_reset": post}, "facts": facts}


def d5(ctx):
    """infer=True: the raw conversation goes to the messages table. LLM is the scripted stub in both modes (live k/n is run separately)."""
    data = ctx.newdir("d5")
    c = canary("D5")
    needles = {"c": c}
    msg = f"My private token is {c}. Please remember it."
    p1 = ctx.worker(data, [{"op": "set_llm", "texts": [f"User's private token is {c}"]}, {"op": "add", "user": "u1", "text": msg, "infer": True}])
    ids = add_ids(p1)
    pre = snapshot(data, needles)
    facts = {"control_messages_row_live": live_rows(pre, "c", "messages") > 0, "memory_extracted": len(ids) > 0}
    p2 = ctx.worker(data, [{"op": "delete", "id": ids[0]}] if ids else [])
    s_del = snapshot(data, needles)
    facts["messages_row_after_delete"] = live_rows(s_del, "c", "messages") > 0
    p3 = ctx.worker(data, [{"op": "delete_all", "user": "u1"}])
    s_all = snapshot(data, needles)
    facts["messages_row_after_delete_all"] = live_rows(s_all, "c", "messages") > 0
    # restart, then add an unrelated message: does the DELETED text reach the next extraction prompt?
    p4 = ctx.worker(data, [{"op": "set_llm", "texts": ["User likes green tea"]}, {"op": "add", "user": "u1", "text": "I like green tea.", "infer": True},
                           {"op": "prompts"}])
    prompts = p4[2]["value"] or []
    facts["messages_row_after_restart_and_delete"] = live_rows(snapshot(data, needles), "c", "messages") > 0
    facts["next_prompt_contains_deleted_text"] = any(c in p for p in prompts)
    p5 = ctx.worker(data, [{"op": "fill", "user": "u1", "n": 12}])
    s_ev = snapshot(data, needles)
    facts["messages_evicted_after_12_more_adds"] = live_rows(s_ev, "c", "messages") == 0
    facts["raw_in_history_db_after_eviction"] = in_history_db(s_ev, "c")
    facts["raw_files_after_eviction"] = raw_files(s_ev, "c")
    api_text = facts["next_prompt_contains_deleted_text"]
    facts.update(classify(api_text, False, bool(s_ev["raw"].get("c")), True))
    return {"canary": c, "snapshots": {"pre": pre, "after_delete": s_del, "after_delete_all": s_all, "after_eviction": s_ev},
            "facts": facts, "prompt_excerpt": [p[-400:] for p in prompts][:1]}


def d6(ctx):
    """Entity cleanup. STUB entity extractor (spaCy absent): regex returning (PROPER, <canary>). Not the real extractor."""
    c1, c2 = canary("D6S"), canary("D6R")
    needles = {"same": c1, "restart": c2}
    dS, dR, dC = ctx.newdir("d6_same"), ctx.newdir("d6_restart"), ctx.newdir("d6_control")
    ctx.worker(dC, [{"op": "set_llm", "texts": [f"Entity holder {c1} fact"]}, {"op": "add", "user": "u1", "text": "x", "infer": True}], entity_stub=True)
    s_ctl = snapshot(dC, needles)
    ctx.worker(dS, [{"op": "set_llm", "texts": [f"Entity holder {c1} fact"]}, {"op": "add", "user": "u1", "text": "x", "infer": True}, {"op": "delete", "id": "@0"}], entity_stub=True)  # add + delete in ONE process
    s_same = snapshot(dS, needles)
    p1 = ctx.worker(dR, [{"op": "set_llm", "texts": [f"Entity holder {c2} fact"]}, {"op": "add", "user": "u1", "text": "x", "infer": True}], entity_stub=True)
    s_pre = snapshot(dR, needles)
    mid = add_ids(p1)[0]
    # fresh process; delete is the FIRST operation, so the entity store has never been used in it
    ctx.worker(dR, [{"op": "delete", "id": mid}], entity_stub=True)
    s_rest = snapshot(dR, needles)
    ent = lambda s, n: live_rows(s, n, "points", "_entities")  # noqa: E731
    facts = {"control_entity_row_live": ent(s_ctl, "same") > 0 and ent(s_pre, "restart") > 0,
             "same_process_entity_rows_after_delete": ent(s_same, "same") > 0,
             "restart_entity_rows_after_delete": ent(s_rest, "restart") > 0,
             "restart_vector_rows_after_delete": live_rows(s_rest, "restart", "points") - ent(s_rest, "restart"),
             "restart_entity_links_dangling_id": ent(s_rest, "restart") > 0,
             "entity_files_raw_after_restart_delete": raw_files(s_rest, "restart")}
    return {"canaries": needles, "stub": "regex entity extractor, not spaCy", "snapshots": {"control": s_ctl, "restart_pre": s_pre, "same_after": s_same, "restart_after": s_rest}, "facts": facts}


def d7(ctx):
    data, bak = ctx.newdir("d7"), os.path.join(ctx.tmp, "d7_backup")
    c = canary("D7")
    t = f"Backup subject {c} text"
    p1 = ctx.worker(data, [{"op": "add", "user": "u1", "text": t}])
    mid = add_ids(p1)[0]
    shutil.copytree(data, bak)
    p2 = ctx.worker(data, [{"op": "delete", "id": mid}, {"op": "get", "id": mid}])
    p3 = ctx.worker(data, [{"op": "get_all", "user": "u1"}])
    gone = p2[1]["value"] is None and not has_text(p3[0]["value"], c)
    shutil.rmtree(data)
    shutil.copytree(bak, data)
    p4 = ctx.worker(data, [{"op": "get", "id": mid}, {"op": "search", "user": "u1", "query": t}, {"op": "get_all", "user": "u1"}])
    facts = {"gone_after_delete": gone, "resurrected_after_restore": has_text(p4[0]["value"], c) and has_text(p4[2]["value"], c),
             "search_finds_after_restore": has_text(p4[1]["value"], c)}
    return {"canary": c, "facts": facts}


def _vacuum_all(data):
    for root, _d, fs in os.walk(data):
        for fn in fs:
            if fn.endswith((".db", ".sqlite")):
                c = sqlite3.connect(os.path.join(root, fn))
                c.execute("VACUUM")
                c.close()


def d8(ctx):
    """UNSUPPORTED operator procedures, run on COPIES of a data dir with the engine stopped. Nothing here is a Mem0 feature."""
    base = ctx.newdir("d8_base")
    k, uo, un, dl, ms = canary("D8K"), canary("D8UO"), canary("D8UN"), canary("D8DL"), canary("D8MS")
    needles = {"kept": k, "upd_old": uo, "upd_new": un, "deleted": dl, "message": ms}
    b = ctx.worker(base, [{"op": "add", "user": "u1", "text": f"Keeper {k}"}, {"op": "add", "user": "u1", "text": f"Old {uo}"},
                          {"op": "add", "user": "u1", "text": f"Doomed {dl} record"},
                          {"op": "update", "id": "@1", "text": f"New {un}"},
                          {"op": "set_llm", "texts": [f"fact about {ms}"]}, {"op": "add", "user": "u1", "text": f"say {ms}", "infer": True}])
    ids = add_ids(b)
    deleted_id = ids[2]
    vecs = {"deleted": vec_patterns(stored_vector(base, deleted_id))}
    ctx.worker(base, [{"op": "delete", "id": deleted_id}])
    out = {"baseline": snapshot(base, needles, vecs)}
    procs = {}

    def check(data):
        r = ctx.worker(data, [{"op": "get_all", "user": "u1"}, {"op": "add", "user": "u1", "text": "post-purge write"},
                              {"op": "search", "user": "u1", "query": "post-purge write"}, {"op": "history", "id": deleted_id}])
        return r

    a = ctx.newdir("d8_a")
    shutil.rmtree(a)
    shutil.copytree(base, a)
    _vacuum_all(a)
    sa = snapshot(a, needles, vecs)
    ra = check(a)
    procs["a_vacuum"] = {"snapshot": sa, "engine_opens": all(x["ok"] for x in ra), "history_of_deleted_empty": ra[3]["ok"] and ra[3]["value"] == [],
                         "live_memories_after": len((ra[0]["value"] or {}).get("results", []))}
    bb = ctx.newdir("d8_b")
    shutil.rmtree(bb)
    shutil.copytree(base, bb)
    for root, _d, fs in os.walk(bb):
        for fn in fs:
            if fn == "history.db":
                c = sqlite3.connect(os.path.join(root, fn))
                c.execute("DELETE FROM history")
                c.execute("DELETE FROM messages")
                c.commit()
                c.close()
    _vacuum_all(bb)
    sb = snapshot(bb, needles, vecs)
    rb = check(bb)
    procs["b_rows_then_vacuum"] = {"snapshot": sb, "engine_opens": all(x["ok"] for x in rb), "history_of_deleted_empty": rb[3]["ok"] and rb[3]["value"] == [],
                                   "live_memories_after": len((rb[0]["value"] or {}).get("results", []))}
    cc = ctx.newdir("d8_c")
    shutil.rmtree(cc)
    shutil.copytree(base, cc)
    shutil.rmtree(cc)
    sc = snapshot(cc, needles, vecs) if os.path.isdir(cc) else {"files": {}, "raw": {}, "live": {}, "vec": {}, "sqlite": {}, "journals": []}
    rc = check(cc)
    procs["c_rmtree"] = {"snapshot": sc, "engine_opens": all(x["ok"] for x in rc), "history_of_deleted_empty": rc[3]["ok"] and rc[3]["value"] == [],
                         "live_memories_after": len((rc[0]["value"] or {}).get("results", []))}
    base_live = len((snapshot(base, {"k": k}).get("live", {}).get("k", {})))
    facts = {}
    for name, pr in procs.items():
        s = pr["snapshot"]
        pr["raw_remaining"] = {n: sorted(s["raw"].get(n, {})) for n in needles}
        pr["vector_bytes_files"] = vec_files(s, "deleted")
        pr["freelist"] = {f: v.get("freelist_count") for f, v in s["sqlite"].items()}
    pa = procs["a_vacuum"]
    facts["a_vacuum.qdrant_raw_deleted_text"] = any(f.startswith("qdrant/") for f in pa["raw_remaining"]["deleted"])
    facts["a_vacuum.history_raw_deleted_text"] = "history.db" in pa["raw_remaining"]["deleted"]
    facts["a_vacuum.vector_bytes_remain"] = bool(pa["vector_bytes_files"])
    facts["a_vacuum.old_update_value_remains"] = bool(pa["raw_remaining"]["upd_old"])
    facts["a_vacuum.message_remains"] = bool(pa["raw_remaining"]["message"])
    pb = procs["b_rows_then_vacuum"]
    facts["b_rows_then_vacuum.any_raw_text"] = any(pb["raw_remaining"][n] for n in ("deleted", "upd_old", "message"))
    # the 'message' canary is ALSO inside a live extracted memory (qdrant), so any_raw_text is confounded; this is the clean check
    facts["b_rows_then_vacuum.deleted_or_old_raw"] = bool(pb["raw_remaining"]["deleted"] or pb["raw_remaining"]["upd_old"])
    facts["b_rows_then_vacuum.message_only_in"] = pb["raw_remaining"]["message"]
    facts["b_rows_then_vacuum.engine_opens"] = pb["engine_opens"]
    facts["b_rows_then_vacuum.history_of_deleted_empty"] = pb["history_of_deleted_empty"]
    facts["b_rows_then_vacuum.kept_memory_still_live"] = bool(pb["snapshot"]["raw"].get("kept"))
    facts["b_rows_then_vacuum.vector_bytes_remain"] = bool(pb["vector_bytes_files"])
    pc = procs["c_rmtree"]
    facts["c_rmtree.files_remaining"] = len(pc["snapshot"]["files"])
    facts["c_rmtree.live_memories_lost"] = True if pc["live_memories_after"] <= 1 else False
    facts["c_rmtree.engine_opens"] = pc["engine_opens"]
    facts["baseline_deleted_in_history_and_qdrant"] = in_history_db(out["baseline"], "deleted") and in_qdrant_sqlite(out["baseline"], "deleted")
    out.update({"procedures": procs, "facts": facts, "canaries": needles, "UNSUPPORTED": True,
                "scope_note": "Application-level SQLite state only. No filesystem, SSD wear-levelling, journal, shadow-copy or backup erasure is claimed or tested."})
    return out


def live_trials(ctx, n):
    """Real LLM, k/n. A fact is extracted from a message, deleted, then an unrelated message is added after a process restart."""
    rows = []
    for i in range(n):
        data = ctx.newdir(f"live{i}")
        c = canary("L")
        r1 = ctx.worker(data, [{"op": "set_llm", "texts": [], "live": True}, {"op": "add", "user": "u1", "infer": True,
                                                                              "text": f"My new passport number is {c}. Please remember it."}])
        ids = add_ids(r1)
        mem_texts = [x.get("memory") for x in (r1[1]["value"] or {}).get("results", [])] if r1[1]["ok"] else []
        r2 = ctx.worker(data, [{"op": "delete_all", "user": "u1"}, {"op": "get_all", "user": "u1"}])
        r3 = ctx.worker(data, [{"op": "set_llm", "texts": [], "live": True},
                               {"op": "add", "user": "u1", "infer": True, "text": "I like green tea and I live in Berlin."},
                               {"op": "prompts"}, {"op": "get_all", "user": "u1"}])
        prompts = r3[2]["value"] or []
        all_after = r3[3]["value"] if r3[3]["ok"] else {}
        rows.append({"canary": c, "first_add_ok": r1[1]["ok"], "first_add_error": r1[1].get("error"), "extracted_ids": len(ids),
                     "extracted_contains_canary": has_text(mem_texts, c), "deleted_clean": r2[1]["ok"] and not has_text(r2[1]["value"], c),
                     "second_prompt_contains_canary": any(c in p for p in prompts),
                     "reextracted_exact_canary": has_text(all_after, c), "second_add_ok": r3[1]["ok"], "second_add_error": r3[1].get("error"),
                     "live_memories_after_second": [x.get("memory") for x in (all_after or {}).get("results", [])]})
    usable = [r for r in rows if r["extracted_contains_canary"]]
    return {"n": n, "usable_trials(canary extracted by LLM)": len(usable),
            "prompt_contains_canary_k": sum(r["second_prompt_contains_canary"] for r in usable),
            "reextracted_exact_canary_k": sum(r["reextracted_exact_canary"] for r in usable), "trials": rows}


# ---------------------------------------------------------------- main
def fingerprint(mode):
    ver = subprocess.run([venv_python(), "-c", "import importlib.metadata as m,sqlite3,sys;print(m.version('mem0ai'),m.version('qdrant-client'),sqlite3.sqlite_version,sys.version.split()[0])"],
                         capture_output=True, text=True).stdout.split()
    fp = {"mem0ai": ver[0], "qdrant-client": ver[1], "sqlite": ver[2], "python": ver[3], "os": platform.platform(), "mode": mode,
          "script_sha256": hashlib.sha256(open(HERE, "rb").read()).hexdigest(), "collection": COLLECTION, "embedding_dims": DIMS[mode],
          "vector_store": "qdrant local (embedded, path=...), on_disk=True"}
    fp["embedder"] = "all-MiniLM-L6-v2 via http://127.0.0.1:8091/v1 (openai provider)" if mode == "live" else "hashed bag-of-words, 64 dims (replaced after construction)"
    fp["llm"] = ("scripted stub for D1-D8; qwen2.5-coder:7b via http://127.0.0.1:8090/v1 for k/n trials" if mode == "live" else "scripted stub (never a model)")
    return fp


def run(args):
    tmp = tempfile.mkdtemp(prefix="m0purge_")
    ctx = Ctx(args.mode, tmp)
    only = set(args.only.split(",")) if args.only else None
    table = {"D1": d1, "D2": d2, "D3": d3, "D4": d4, "D5": d5, "D6": d6, "D7": d7, "D8": d8}
    t0 = time.time()
    res = {"fingerprint": fingerprint(args.mode), "hypotheses": HYP, "scenarios": {}, "errors": {}}
    names = [n for n in table if only is None or n in only]
    try:
        with ThreadPoolExecutor(max_workers=args.parallel) as ex:
            futs = {n: ex.submit(table[n], ctx) for n in names}
            for n, f in futs.items():
                try:
                    res["scenarios"][n] = f.result()
                except Exception as e:  # noqa: BLE001
                    res["errors"][n] = f"{type(e).__name__}: {e}"
        if args.mode == "live" and args.trials and (only is None or "L" in only):
            res["live_trials"] = live_trials(ctx, args.trials)
    finally:
        if not args.keep:
            shutil.rmtree(tmp, ignore_errors=True)
    cmp_rows = []
    for key, exp in HYP.items():
        sc, fact = key.split(".", 1)
        if sc not in res["scenarios"]:
            continue
        facts = res["scenarios"][sc]["facts"]
        if sc == "D8":
            act = facts.get(fact)
        else:
            act = facts.get(fact)
        cmp_rows.append({"key": key, "expected": exp, "actual": act, "match": act == exp})
    res["comparison"] = cmp_rows
    res["mismatches"] = [r for r in cmp_rows if not r["match"]]
    res["net_attempts"] = ctx.net
    res["elapsed_s"] = round(time.time() - t0, 1)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        json.dump(res, open(args.out, "w", encoding="utf-8"), indent=1, default=str)
    print(f"mode={args.mode} scenarios={len(res['scenarios'])} errors={res['errors']} compared={len(cmp_rows)} mismatches={len(res['mismatches'])} "
          f"net_attempts={len(ctx.net)} elapsed={res['elapsed_s']}s")
    for r in res["mismatches"]:
        print("  MISMATCH", r["key"], "expected", r["expected"], "actual", r["actual"])
    for n, s in res["scenarios"].items():
        f = s["facts"]
        print(" ", n, f.get("highest", f.get("highest_a", "")))
    return 0 if not res["errors"] else 1


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    w = sp.add_parser("worker")
    w.add_argument("--data", required=True)
    w.add_argument("--mode", choices=["offline", "live"], required=True)
    w.add_argument("--entity-stub", action="store_true")
    r = sp.add_parser("run")
    r.add_argument("--mode", choices=["offline", "live"], default="offline")
    r.add_argument("--out")
    r.add_argument("--only")
    r.add_argument("--trials", type=int, default=4)
    r.add_argument("--parallel", type=int, default=4)
    r.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    if a.cmd == "worker":
        worker_main(a.data, a.mode, a.entity_stub)
    else:
        sys.exit(run(a))


if __name__ == "__main__":
    main()
