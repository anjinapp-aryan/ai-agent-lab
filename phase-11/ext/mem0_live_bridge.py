"""Phase 11 Mem0 bridge: the Phase 10 JSON-lines bridge with Mem0's OWN OpenAI embedder and LLM classes pointed at local llama.cpp servers.

Runs only in .sim/venv-mem0. Reuses phase-10/ext/mem0_bridge.py (protocol, scope mapping, put/get/search/list/delete) and changes two things:
  * the engine is configured with a real embedding endpoint and a real chat endpoint; nothing is replaced after construction;
  * the network guard allows only the loopback ports named in the environment and records every other attempt.
Extra ops: infer (Memory.add with infer=True, Mem0's own extraction prompt), native_search, native_list, usage (LLM tokens and latency).

Environment: LAB11_EMBED_URL, LAB11_EMBED_MODEL, LAB11_EMBED_DIMS, LAB11_LLM_URL, LAB11_LLM_MODEL, LAB11_LLM_TEMPERATURE, LAB11_LLM_SEED.
"""
import os
import socket
import sys
import time
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "phase-10", "ext"))
import mem0_bridge as p10  # noqa: E402

E = os.environ
URLS = [E["LAB11_EMBED_URL"], E.get("LAB11_LLM_URL") or "http://127.0.0.1:9/v1"]
ALLOWED = {urlparse(u).port for u in URLS}
assert all(urlparse(u).hostname == "127.0.0.1" for u in URLS), "Phase 11 allows loopback model servers only"


def loopback_only_guard():
    connect, gai = socket.socket.connect, socket.getaddrinfo

    def guarded_connect(self, address, *a, **k):
        if isinstance(address, tuple) and address[0] == "127.0.0.1" and address[1] in ALLOWED:
            return connect(self, address, *a, **k)
        p10.NET_ATTEMPTS.append({"fn": "connect", "address": repr(address)})
        raise OSError("phase 11 bridge: only the local model servers are reachable")

    def guarded_gai(host, port=None, *a, **k):
        if host in ("127.0.0.1", b"127.0.0.1"):
            return gai(host, port, *a, **k)
        p10.NET_ATTEMPTS.append({"fn": "getaddrinfo", "host": repr(host)})
        raise socket.gaierror("phase 11 bridge: only the local model servers are reachable")

    socket.socket.connect, socket.getaddrinfo = guarded_connect, guarded_gai


p10._install_net_guard = loopback_only_guard


class LiveBridge(p10.Bridge):
    def _open(self):
        from mem0 import Memory
        from mem0.configs.base import MemoryConfig
        dims = int(E["LAB11_EMBED_DIMS"])
        self.m = Memory(MemoryConfig(
            vector_store={"provider": "qdrant", "config": {"collection_name": "lab11", "path": os.path.join(self.data_dir, "qdrant"), "embedding_model_dims": dims, "on_disk": True}},
            llm={"provider": "openai", "config": {"api_key": "local", "openai_base_url": URLS[1], "model": E.get("LAB11_LLM_MODEL", "local"), "max_tokens": 1500,
                                                  "temperature": float(E.get("LAB11_LLM_TEMPERATURE", "0"))}},
            embedder={"provider": "openai", "config": {"api_key": "local", "openai_base_url": URLS[0], "model": E["LAB11_EMBED_MODEL"]}},
            history_db_path=os.path.join(self.data_dir, "history.db")))
        self.usage, create, seed = [], self.m.llm.client.chat.completions.create, E.get("LAB11_LLM_SEED")

        def recorded(**kw):      # observation only (plus a seed): the request is Mem0's own
            t = time.perf_counter()
            r = create(**kw, **({"seed": int(seed)} if seed else {}))
            self.usage.append({"ms": (time.perf_counter() - t) * 1000, "input": r.usage.prompt_tokens, "output": r.usage.completion_tokens, "finish": r.choices[0].finish_reason,
                               "content": r.choices[0].message.content})
            return r
        self.m.llm.client.chat.completions.create = recorded

    @staticmethod
    def _rows(rows):
        return [{"id": r["id"], "text": r["memory"], "score": r.get("score"), "user_id": r.get("user_id"), "created_at": r.get("created_at")} for r in rows]

    def op_infer(self, user, messages, **_):
        return self.m.add(messages, user_id=user, infer=True)["results"]

    def op_native_search(self, user, query, k=5, threshold=0.1, **_):
        return self._rows(self.m.search(query, top_k=k, filters={"user_id": user}, threshold=threshold)["results"])

    def op_native_list(self, user, **_):
        return self._rows(self.m.get_all(filters={"user_id": user}, top_k=1000)["results"])

    def op_native_delete(self, memory_id, **_):
        return self.m.delete(memory_id)

    def op_usage(self, **_):
        out, self.usage[:] = list(self.usage), []
        return out


if __name__ == "__main__":
    p10.Bridge = LiveBridge
    p10.main()
