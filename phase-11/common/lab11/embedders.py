"""Real embedding models behind the Phase 10 backend contract.

Reuse: `langchain_openai.OpenAIEmbeddings` (already a lab dependency) talks to a local llama.cpp server; LangGraph's own `InMemoryStore`
index does the storage and cosine ranking. The only code here is the task prefix some models require (`OpenAIEmbeddings` has no such option),
a latency log, and SQLite FTS5 BM25 as a stronger lexical baseline than the Phase 10 hashed bag-of-words fixture.
"""
import re
import sqlite3
import time

from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings

import local_models
from lab10.backends import LangGraphStoreBackend


class ServedEmbeddings(Embeddings):
    def __init__(self, name, prefixes=True, base_url=None):
        self.name, m = name, local_models.EMBED[name]
        self.dims = m["dims"]
        self.q, self.d = (m["query_prefix"], m["doc_prefix"]) if prefixes else ("", "")
        self.client = OpenAIEmbeddings(model=m["model"], base_url=base_url or local_models.base_url(name), api_key="local", check_embedding_ctx_length=False,
                                       chunk_size=64, max_retries=0, timeout=60)
        self.query_ms, self.doc_ms = [], []      # (milliseconds, number of texts)

    def embed_documents(self, texts):
        t = time.perf_counter()
        out = self.client.embed_documents([self.d + x for x in texts])
        self.doc_ms.append(((time.perf_counter() - t) * 1000, len(texts)))
        return out

    def embed_query(self, text):
        t = time.perf_counter()
        out = self.client.embed_query(self.q + text)
        self.query_ms.append(((time.perf_counter() - t) * 1000, 1))
        return out


class RealStoreBackend(LangGraphStoreBackend):
    """The Phase 10 LangGraph backend with a real embedder in the framework's own index. Nothing else changes."""

    def __init__(self, embedder):
        self.e = embedder
        self.name = f"langgraph-store+{embedder.name}"
        super().__init__()

    def reset(self):
        self.s = self._cls(index={"dims": self.e.dims, "embed": self.e, "fields": ["text"]})

    def versions(self):
        m = local_models.EMBED[self.e.name]
        return {**super().versions(), "embedder": f"{m['model']} {m['quant']} sha256:{m['sha256'][:12]}"}


class Bm25:
    """SQLite FTS5 bm25() with the porter stemmer: ranks (key, text) pairs. Terms are OR-ed, so any shared stem can match."""

    def __init__(self, rows):
        self.c = sqlite3.connect(":memory:")
        self.c.execute("CREATE VIRTUAL TABLE d USING fts5(key UNINDEXED, text, tokenize='porter unicode61')")
        self.c.executemany("INSERT INTO d VALUES (?,?)", rows)

    def rank(self, query, k):
        terms = re.findall(r"[a-z0-9]+", query.lower())
        if not terms:
            return []
        return [r[0] for r in self.c.execute("SELECT key FROM d WHERE d MATCH ? ORDER BY bm25(d) LIMIT ?", (" OR ".join(f'"{t}"' for t in terms), k))]


def model_card(name):
    m = local_models.EMBED[name]
    return {k: m[k] for k in ("model", "source", "license", "quant", "sha256", "dims", "pooling", "query_prefix", "doc_prefix")} | {
        "runtime": "llama.cpp v1.2.0 (b13368) Vulkan", "similarity": "cosine (LangGraph InMemoryStore)", "normalised_by_server": True, "chunking": "none: one memory or turn per vector"}
