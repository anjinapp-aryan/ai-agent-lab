"""Offline JSON-lines bridge to Mem0 OSS (mem0ai), run ONLY in .sim/venv-mem0.

    .sim/venv-mem0/Scripts/python.exe phase-10/ext/mem0_bridge.py --data-dir DIR

Protocol: one JSON request per stdin line -> one JSON reply per stdout line.
First stdout line: {"ready":true,"versions":{...}}.
Request {"id":n,"op":...}; reply {"id":n,"ok":true,"result":...} | {"id":n,"ok":false,"error":"..."}.

Offline guarantees (all observed, see docs/phase-10/MEM0_ISOLATED_PROBE.md):
  * MEM0_TELEMETRY=False and MEM0_DIR=<data-dir>/mem0home are set before mem0 is imported.
  * No LLM is ever called: every write uses add(..., infer=False).
  * The embedder object is replaced after construction by a deterministic hashed
    bag-of-words embedder (1024 dims). The OpenAI embedder/LLM are only constructed
    (dummy key, base_url on a closed loopback port); they are never called.
  * socket.connect / getaddrinfo are patched to record and refuse every network
    attempt (op `net_attempts` returns the record).

Scope mapping (ns = [tenant, user, kind], 2..3 elements, no '/' inside an element):
  agent_id = ns[0]                 engine-enforced filter  (tenant)
  user_id  = ns[0] + '/' + ns[1]   engine-enforced filter  (tenant/user)
  run_id   = ns[2]  (if present)   engine-enforced filter  (kind)
  metadata bridge_key / bridge_ns / bridge_value hold key, full ns and full value.
  search/list with ns_prefix of length 1 -> filter agent_id; 2 -> + user_id; 3 -> + run_id.
  An empty prefix is 'unsupported' (Mem0 refuses a search with no user/agent/run id).
  Bridge post-filters (NOT engine-enforced): the final bridge_ns[:len(prefix)] == prefix
  check (defence in depth, redundant with the filters above), the exact-key lookup
  for get/put/delete (engine filter on payload field bridge_key is engine-side in
  qdrant, but the match on the ns tuple is re-checked by the bridge), and, only when a
  request sets "ttl_mode":"bridge", an exact-second expiry check.
Expiry: Mem0 only supports a DATE (YYYY-MM-DD, UTC); an item is hidden when that date
  is < today. ttl_s is converted to the UTC date of now+ttl_s (engine-enforced, day
  granularity). The exact deadline is stored in bridge_expires_at and only enforced
  with "ttl_mode":"bridge".
"""
import argparse
import json
import os
import re
import socket
import sys
import time
import zlib
from datetime import datetime, timedelta, timezone

DIMS = 1024
_TOKEN = re.compile(r"[a-z0-9]+")


def embed_text(text):
    """Deterministic hashed bag-of-words embedding (1024 dims, L2-normalised)."""
    vec = [0.0] * DIMS
    for tok in _TOKEN.findall(str(text).lower()):
        vec[zlib.crc32(tok.encode("utf-8")) % DIMS] += 1.0
    norm = sum(v * v for v in vec) ** 0.5
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


class HashEmbedder:
    def embed(self, text, memory_action=None):
        return embed_text(text)

    def embed_batch(self, texts, memory_action="add"):
        return [embed_text(t) for t in texts]


NET_ATTEMPTS = []


def _install_net_guard():
    real_connect = socket.socket.connect
    real_gai = socket.getaddrinfo

    def connect(self, address, *a, **k):
        NET_ATTEMPTS.append({"fn": "connect", "address": repr(address)})
        raise OSError("offline bridge: network blocked")

    def gai(host, *a, **k):
        NET_ATTEMPTS.append({"fn": "getaddrinfo", "host": repr(host)})
        raise socket.gaierror("offline bridge: network blocked")

    socket.socket.connect = connect
    socket.getaddrinfo = gai
    return real_connect, real_gai


class Unsupported(Exception):
    pass


def _check_ns(ns, allow_short=False):
    if not isinstance(ns, list) or not all(isinstance(x, str) and x for x in ns):
        raise Unsupported("unsupported: ns must be a list of non-empty strings")
    if any("/" in x for x in ns):
        raise Unsupported("unsupported: '/' inside a ns element (user_id is '/'-joined)")
    if allow_short:
        if not 1 <= len(ns) <= 3:
            raise Unsupported("unsupported: ns_prefix must have 1..3 elements (empty prefix has no Mem0 scope)")
    elif not 2 <= len(ns) <= 3:
        raise Unsupported("unsupported: ns must have 2..3 elements [tenant,user,kind]")


def _scope(ns):
    f = {"agent_id": ns[0]}
    if len(ns) >= 2:
        f["user_id"] = ns[0] + "/" + ns[1]
    if len(ns) >= 3:
        f["run_id"] = ns[2]
    return f


class Bridge:
    def __init__(self, data_dir):
        self.data_dir = os.path.abspath(data_dir)
        os.makedirs(self.data_dir, exist_ok=True)
        os.environ["MEM0_TELEMETRY"] = "False"
        os.environ["MEM0_DIR"] = os.path.join(self.data_dir, "mem0home")
        os.environ["OPENAI_API_KEY"] = "offline-dummy-key"
        os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:9/v1"
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            os.environ.pop(k, None)
        _install_net_guard()
        self._open()

    def _open(self):
        from mem0 import Memory
        from mem0.configs.base import MemoryConfig
        cfg = MemoryConfig(
            vector_store={"provider": "qdrant", "config": {
                "collection_name": "lab10", "path": os.path.join(self.data_dir, "qdrant"),
                "embedding_model_dims": DIMS, "on_disk": True}},
            llm={"provider": "openai", "config": {"api_key": "offline-dummy-key",
                                                  "openai_base_url": "http://127.0.0.1:9/v1"}},
            embedder={"provider": "openai", "config": {"api_key": "offline-dummy-key",
                                                       "openai_base_url": "http://127.0.0.1:9/v1",
                                                       "embedding_dims": DIMS}},
            history_db_path=os.path.join(self.data_dir, "history.db"),
        )
        self.m = Memory(cfg)
        self.m.embedding_model = HashEmbedder()  # replace after construction

    # ---- helpers
    def _find(self, ns, key, show_expired=True):
        f = _scope(ns)
        f["bridge_key"] = key
        res = self.m.get_all(filters=f, top_k=100, show_expired=show_expired)["results"]
        return [r for r in res
                if (r.get("metadata") or {}).get("bridge_ns") == ns
                and (r.get("metadata") or {}).get("bridge_key") == key]

    @staticmethod
    def _expired_bridge(item):
        exp = (item.get("metadata") or {}).get("bridge_expires_at")
        return exp is not None and time.time() >= exp

    def _items(self, rows, prefix, ttl_mode):
        out = []
        for r in rows:
            md = r.get("metadata") or {}
            ns = md.get("bridge_ns")
            if not isinstance(ns, list) or ns[:len(prefix)] != prefix:
                continue
            if ttl_mode == "bridge" and self._expired_bridge(r):
                continue
            out.append({"ns": ns, "key": md.get("bridge_key"), "value": md.get("bridge_value"),
                        "score": r.get("score")})
        return out

    # ---- ops
    def op_put(self, ns, key, value, ttl_s=None, **_):
        _check_ns(ns)
        if not isinstance(key, str) or not key:
            raise Unsupported("unsupported: key must be a non-empty string")
        if not isinstance(value, dict) or not isinstance(value.get("text"), str) or not value["text"].strip():
            raise Unsupported("unsupported: value must be a dict with non-empty string 'text'")
        exp_date, exp_at = None, None
        if ttl_s is not None:
            if not isinstance(ttl_s, (int, float)):
                raise Unsupported("unsupported: ttl_s must be a number")
            exp_at = time.time() + ttl_s
            exp_date = datetime.fromtimestamp(exp_at, timezone.utc).date().isoformat()
        md = {"bridge_key": key, "bridge_ns": ns, "bridge_value": value, "bridge_expires_at": exp_at}
        existing = self._find(ns, key)
        if existing:
            self.m.update(existing[0]["id"], text=value["text"], metadata=md, expiration_date=exp_date)
            return {"action": "update", "engine_expiration_date": exp_date}
        scope = _scope(ns)
        self.m.add(value["text"], user_id=scope["user_id"], agent_id=scope["agent_id"],
                   run_id=scope.get("run_id"), metadata=md, expiration_date=exp_date, infer=False)
        return {"action": "add", "engine_expiration_date": exp_date}

    def op_get(self, ns, key, ttl_mode="engine", **_):
        _check_ns(ns)
        rows = self._find(ns, key, show_expired=False)
        if ttl_mode == "bridge":
            rows = [r for r in rows if not self._expired_bridge(r)]
        return rows[0]["metadata"]["bridge_value"] if rows else None

    def op_search(self, ns_prefix, query, k=5, threshold=0.1, ttl_mode="engine", **_):
        _check_ns(ns_prefix, allow_short=True)
        fetch = k if ttl_mode == "engine" else max(k * 4, 20)
        res = self.m.search(query, top_k=fetch, filters=_scope(ns_prefix), threshold=threshold)["results"]
        items = self._items(res, ns_prefix, ttl_mode)[:k]
        return items

    def op_list(self, ns_prefix, ttl_mode="engine", **_):
        _check_ns(ns_prefix, allow_short=True)
        rows = self.m.get_all(filters=_scope(ns_prefix), top_k=10000)["results"]
        return [{k: v for k, v in it.items() if k != "score"} for it in self._items(rows, ns_prefix, ttl_mode)]

    def op_delete(self, ns, key, **_):
        _check_ns(ns)
        rows = self._find(ns, key)
        for r in rows:
            self.m.delete(r["id"])
        return len(rows) > 0

    def op_delete_prefix(self, ns_prefix, **_):
        _check_ns(ns_prefix, allow_short=True)
        rows = self.m.get_all(filters=_scope(ns_prefix), top_k=10000, show_expired=True)["results"]
        n = 0
        for r in rows:
            ns = (r.get("metadata") or {}).get("bridge_ns")
            if isinstance(ns, list) and ns[:len(ns_prefix)] == ns_prefix:
                self.m.delete(r["id"])
                n += 1
        return n

    def op_residue(self, text, **_):
        needle = str(text).lower().encode("utf-8")
        hits = []
        for root, _d, files in os.walk(self.data_dir):
            for fn in files:
                p = os.path.join(root, fn)
                try:
                    with open(p, "rb") as fh:
                        if needle in fh.read().lower():
                            hits.append(os.path.relpath(p, self.data_dir).replace("\\", "/"))
                except OSError:
                    continue
        self.last_residue_files = hits
        return bool(hits)

    def op_residue_files(self, text, **_):
        self.op_residue(text)
        return self.last_residue_files

    def op_history(self, ns, key, **_):
        """Extra probe: Mem0 history rows for the item (incl. deleted ones are not findable by key)."""
        _check_ns(ns)
        rows = self._find(ns, key)
        return [self.m.history(r["id"]) for r in rows]

    def op_net_attempts(self, **_):
        return NET_ATTEMPTS

    def op_reset(self, **_):
        self.m.reset()
        return True

    def op_close(self, **_):
        try:
            self.m.close()
            cl = getattr(self.m.vector_store, "client", None)
            if cl is not None and hasattr(cl, "close"):
                cl.close()
        finally:
            pass
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    args = ap.parse_args()
    out = sys.stdout
    sys.stdout = sys.stderr  # stray prints from libraries must not corrupt the protocol
    import logging
    logging.disable(logging.WARNING)

    def send(obj):
        out.write(json.dumps(obj, ensure_ascii=False) + "\n")
        out.flush()

    bridge = Bridge(args.data_dir)
    from importlib.metadata import version
    send({"ready": True, "versions": {"mem0ai": version("mem0ai"), "qdrant-client": version("qdrant-client")}})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            op = req.pop("op")
            req.pop("id", None)
            fn = getattr(bridge, "op_" + op, None)
            if fn is None:
                raise Unsupported("unsupported: op " + repr(op))
            send({"id": rid, "ok": True, "result": fn(**req)})
            if op == "close":
                break
        except Unsupported as e:
            send({"id": rid, "ok": False, "error": str(e)})
        except Exception as e:  # noqa: BLE001
            send({"id": rid, "ok": False, "error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    main()
