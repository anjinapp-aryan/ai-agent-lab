"""Backends: the framework-native LangGraph BaseStore (real `InMemoryStore` with its own vector index), a negative-control flat store,
and a JSON-lines bridge to an isolated external engine (Mem0 in `.sim/venv-mem0`). Pydantic AI 2.74 has no long-term memory store;
its short-term `ConversationStore` is exercised separately in `conversations.py`.
"""
import importlib.metadata as md
import json
import os
import subprocess
import sys

from .contract import Backend, Hit
from .embed import DIMS, cosine, embed_many, embed_text

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _is_prefix(prefix, ns):
    p, n = list(prefix), list(ns)
    return n[:len(p)] == p


class LangGraphStoreBackend(Backend):
    """Native `langgraph.store.memory.InMemoryStore` with an embedding index over the `text` field. Search, put, delete and the
    vector index are the framework's own code; the embedder is the lab fixture."""
    name = "langgraph-store"

    def __init__(self):
        from langgraph.store.memory import InMemoryStore
        self._cls = InMemoryStore
        self.reset()

    def reset(self):
        self.s = self._cls(index={"dims": DIMS, "embed": embed_many, "fields": ["text"]})

    def put(self, ns, key, value):
        self.s.put(tuple(ns), key, value)

    def get(self, ns, key):
        it = self.s.get(tuple(ns), key)
        return dict(it.value) if it else None

    def search(self, ns_prefix, query, k):
        return [Hit(tuple(i.namespace), i.key, dict(i.value), i.score) for i in self.s.search(tuple(ns_prefix), query=query, limit=k)]

    def delete(self, ns, key):
        self.s.delete(tuple(ns), key)

    def list(self, ns_prefix):
        out = []
        for ns in self.s.list_namespaces(prefix=tuple(ns_prefix)):
            out += [Hit(tuple(i.namespace), i.key, dict(i.value)) for i in self.s.search(ns, limit=100000)]
        return out

    def delete_prefix(self, ns_prefix):
        hits = self.list(ns_prefix)
        for h in hits:
            self.s.delete(h.ns, h.key)
        return len(hits)

    def residue(self, text):
        t = text.lower()

        def leaves(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield str(k); yield from leaves(v)
            elif isinstance(x, (list, tuple)):
                for v in x:
                    yield from leaves(v)
            else:
                yield str(x)
        return any(t in leaf.lower() for d in self.s._data.values() for it in d.values() for leaf in leaves(it.value))

    def versions(self):
        return {"langgraph": md.version("langgraph"), "embedder": "lab hashed bag-of-words (fixture)"}


class NaiveFlatBackend(Backend):
    """NEGATIVE CONTROL. Ignores namespaces on search, and `delete` only hides the record. It exists so the scorers can be shown to
    detect leakage and deletion residue; it is not a candidate."""
    name = "naive-flat"

    def __init__(self):
        self.rows = []

    def reset(self):
        self.rows = []

    def put(self, ns, key, value):
        self.rows = [r for r in self.rows if not (r["ns"] == list(ns) and r["key"] == key)]
        self.rows.append({"ns": list(ns), "key": key, "value": dict(value), "hidden": False})

    def get(self, ns, key):
        return next((dict(r["value"]) for r in self.rows if r["ns"] == list(ns) and r["key"] == key and not r["hidden"]), None)

    def search(self, ns_prefix, query, k):
        q = embed_text(query)
        sc = sorted(((cosine(q, embed_text(r["value"].get("text", ""))), r) for r in self.rows if not r["hidden"]), key=lambda x: -x[0])
        return [Hit(tuple(r["ns"]), r["key"], dict(r["value"]), s) for s, r in sc[:k]]

    def delete(self, ns, key):
        for r in self.rows:
            if r["ns"] == list(ns) and r["key"] == key:
                r["hidden"] = True

    def list(self, ns_prefix):
        return [Hit(tuple(r["ns"]), r["key"], dict(r["value"])) for r in self.rows if _is_prefix(ns_prefix, r["ns"]) and not r["hidden"]]

    def delete_prefix(self, ns_prefix):
        n = 0
        for r in self.rows:
            if _is_prefix(ns_prefix, r["ns"]) and not r["hidden"]:
                r["hidden"] = True
                n += 1
        return n

    def residue(self, text):
        return any(text.lower() in json.dumps(r["value"]).lower() for r in self.rows)


class BridgeError(RuntimeError):
    pass


class BridgeBackend(Backend):
    """JSON-lines client for an engine living in its own venv (see phase-10/ext/*_bridge.py). Protocol: one request line, one reply line,
    {"id","op",...} -> {"id","ok","result"|"error"}; first line {"ready":true,"versions":{}}. An 'unsupported: ...' error is surfaced as
    BridgeError and scored as a capability gap, never silently skipped."""

    def __init__(self, name, python, script, data_dir, env=None):
        self.name, self.python, self.script, self.data_dir = name, python, script, data_dir
        self.env = env or {}
        self.p, self._id, self._versions = None, 0, {}

    @staticmethod
    def available(python):
        return os.path.exists(python)

    def _start(self):
        env = {**os.environ, **self.env, "PYTHONIOENCODING": "utf-8"}
        self.p = subprocess.Popen([self.python, self.script, "--data-dir", self.data_dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env, cwd=ROOT)
        ready = json.loads(self.p.stdout.readline() or "{}")
        if not ready.get("ready"):
            raise BridgeError(f"bridge did not become ready: {ready}")
        self._versions = ready.get("versions", {})

    def _call(self, op, **kw):
        if self.p is None:
            self._start()
        self._id += 1
        self.p.stdin.write(json.dumps({"id": self._id, "op": op, **kw}) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise BridgeError("bridge closed its output")
        r = json.loads(line)
        if not r.get("ok"):
            raise BridgeError(r.get("error", "?"))
        return r.get("result")

    def put(self, ns, key, value):
        self._call("put", ns=list(ns), key=key, value=value)

    def get(self, ns, key):
        return self._call("get", ns=list(ns), key=key)

    def search(self, ns_prefix, query, k):
        return [Hit(tuple(h["ns"]), h["key"], h["value"], h.get("score")) for h in self._call("search", ns_prefix=list(ns_prefix), query=query, k=k)]

    def delete(self, ns, key):
        self._call("delete", ns=list(ns), key=key)

    def delete_prefix(self, ns_prefix):
        return self._call("delete_prefix", ns_prefix=list(ns_prefix))

    def list(self, ns_prefix):
        return [Hit(tuple(h["ns"]), h["key"], h["value"]) for h in self._call("list", ns_prefix=list(ns_prefix))]

    def residue(self, text):
        return bool(self._call("residue", text=text))

    def reset(self):
        self._call("reset")

    def close(self):
        if self.p:
            try:
                self._call("close")
            except Exception:  # noqa: BLE001
                pass
            self.p.kill()
            self.p = None

    def versions(self):
        if self.p is None:
            self._start()
        return self._versions


MEM0_PY = os.path.join(ROOT, ".sim", "venv-mem0", "Scripts", "python.exe")
MEM0_BRIDGE = os.path.join(ROOT, "phase-10", "ext", "mem0_bridge.py")


def mem0_available():
    return os.path.exists(MEM0_PY) and os.path.exists(MEM0_BRIDGE)
