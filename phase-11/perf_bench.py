"""Clean latency and resource measurement for the local models, one request at a time, nothing else running (about a minute).

  uv run python -u phase-11/perf_bench.py            # needs minilm,bge,nomic,qwen7b running; CPU servers are started and stopped here
Writes results/performance.json. Numbers describe this machine only.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "common"))
from lab11 import RESULTS, contexts, embedders, llm, retrieval  # noqa: E402
from lab8 import stats  # noqa: E402
import local_models as lm  # noqa: E402


def rss_mb(pid):
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    try:
        return round(int("".join(c for c in out.strip().split('","')[4] if c.isdigit())) / 1024)
    except (IndexError, ValueError):
        return None


def embed_bench(name, url, texts, queries):
    e = embedders.ServedEmbeddings(name, base_url=url)
    e.embed_query("warm up"); e.query_ms.clear()
    for q in queries:
        e.embed_query(q)
    for _ in range(3):
        e.embed_documents(texts)
    n = sum(x[1] for x in e.doc_ms)
    return {"query_ms": stats.latency_summary([round(x[0], 2) for x in e.query_ms]), "doc_texts_per_s": round(n / sum(x[0] for x in e.doc_ms) * 1000), "batch": len(texts)}


if __name__ == "__main__":
    ds = retrieval.load()
    texts, queries = [m["text"] for m in ds["memories"]], [q["query"] for q in ds["queries"]]
    out, pids = {"embedders": {}, "gpu": subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,driver_version", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()}, lm._pids()
    for n in lm.EMBED:
        r = {"file_mb": round(os.path.getsize(lm.path_of(n)) / 1e6), "gpu_vulkan": embed_bench(n, None, texts, queries) | {"server_rss_mb": rss_mb(pids.get(n))}}
        m, port = lm.EMBED[n], lm.EMBED[n]["port"] + 100
        p = subprocess.Popen([lm.SERVER, "-m", lm.path_of(n), "--host", "127.0.0.1", "--port", str(port), "-c", str(m["ctx"]), "--embeddings", "--pooling", m["pooling"], "-np", "1", "--device", "none", "--offline"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            lm.ALL["_cpu"] = {"port": port}
            while not lm.healthy("_cpu"):
                time.sleep(0.2)
            r["cpu"] = embed_bench(n, f"http://127.0.0.1:{port}/v1", texts, queries) | {"server_rss_mb": rss_mb(p.pid)}
        finally:
            p.kill(); lm.ALL.pop("_cpu", None)
        out["embedders"][n] = r
        print(n, json.dumps(r), flush=True)
    if lm.healthy("qwen7b"):     # one request at a time; a new history each time so the prompt cache does not help
        import lab11
        ps = json.load(open(os.path.join(lab11.DATA, "lab_model_memory_v1.json"), encoding="utf-8"))["personas"]
        chat = {}
        for label, body in (("retrieved (3 memories)", lambda i: "\n".join(m["text"] for m in ps[i % 2]["memories"][i % 5:i % 5 + 3])), ("full history (120 turns)", lambda i: f"session {i}\n" + "\n".join(ps[i % 2]["history"]))):
            rs = [llm.chat("qwen7b", [{"role": "system", "content": contexts.SYSTEM}, {"role": "user", "content": f"Context:\n{body(i)}\n\nQuestion: What is the plan?"}], max_tokens=30) for i in range(12)]
            chat[label] = {"ms": stats.latency_summary([round(r["ms"]) for r in rs[1:]]), "mean_input_tokens": round(sum(r["input"] for r in rs) / len(rs))}
        out["chat_qwen7b"] = chat
        print(json.dumps(chat))
    json.dump(out, open(os.path.join(RESULTS, "performance.json"), "w", encoding="utf-8"), indent=1)
