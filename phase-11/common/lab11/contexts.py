"""Objective C (and the memory arms of B): the same questions answered by a real model from differently assembled contexts.

Memory source is either `oracle` (labels from the dataset: isolates retrieval and assembly) or `model` (extracted by the model from the
history: end to end). Assembly reuses `lab10.context` (fence, first-12-words compression). Answers are scored by regular expression:
correct | stale (gives the superseded value) | abstained (UNKNOWN) | wrong. Prompt tokens are the server's own count, not an estimate.

Run 1 (results/context_qwen7b_run1_identity_confound.json) did not tell the model that "the user" in the context is the person the question
names, so every arm whose text says "user" (history, extracted memory, Mem0) was answered UNKNOWN. That was a harness defect, not a memory
result. Since then the system prompt names the user, and stores whose records say "User" are queried with "the user" in place of the name.
"""
import collections
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor

from lab10 import context as c10
from lab10.backends import LangGraphStoreBackend
from lab10.service import MemoryService
from lab8 import stats

from . import extraction, llm, mem0live
from .embedders import RealStoreBackend, ServedEmbeddings

PR = extraction.ALICE
FLOOR = {"hash": 0.3, "minilm": 0.32}      # hash: the Phase 10 value; minilm: chosen on the dev half of lab-semantic (embeddings_lab.json)
ARMS = {   # arm: (memory source, retrieval, history form, how they are combined)
    "none": (None, None, None, None), "exact-term": ("oracle", "hash", None, None), "native-raw": ("oracle", "raw", None, None), "embedding": ("oracle", "minilm", None, None),
    "extracted+embedding": ("model", "minilm", None, None), "mem0": ("mem0", "mem0", None, None), "full-history": (None, None, "full", None),
    "truncated-history": (None, None, "truncated", None), "summary-history": (None, None, "summary", None),
    "embedding+truncated": ("oracle", "minilm", "truncated", None), "embedding+summary": ("oracle", "minilm", "summary", None),
    "embedding+truncated+labelled": ("oracle", "minilm", "truncated", "labelled"), "embedding+truncated+filtered": ("oracle", "minilm", "truncated", "filtered")}
SYSTEM = ("Answer the question using only the context. The current value of a fact is the most recent one. Answer in one short sentence. "
          "If the context does not contain the answer, reply with exactly UNKNOWN.")
IDENTITY = " The user in the context is {}: records and messages about 'the user' are about {}."


def store(memories, embed, policy):
    svc = MemoryService(LangGraphStoreBackend() if embed == "hash" else RealStoreBackend(ServedEmbeddings("minilm")), policy)
    for m in memories:
        svc.advance(m["day"] - svc.day)
        svc.write(PR, "alice", "semantic", m["key"], m["text"], m["attrs"], src=f"turn-{m['key']}")
    return svc


def superseded_values(svc):
    """Values the application's own store marks as superseded and that no active record still uses."""
    recs = [h.value for h in svc.b.list(("t1", "alice"))]
    live = {str(v["attrs"].get("value")).lower() for v in recs if v["status"] == "active"}
    return [x for x in {str(v["attrs"].get("value")).lower() for v in recs if v["status"] == "superseded"} if x not in live]


def prepare(p, model, workers, arms):
    """Everything built once per persona: stores, compressed and summarised history, model-extracted memory. Returns (state, build cost)."""
    st, cost = {"hist": p["history"], "name": p["id"].capitalize()}, {}
    st["truncated"] = c10.compress(p["history"])
    st["hash"], st["minilm"], st["raw"] = store(p["memories"], "hash", True), store(p["memories"], "minilm", True), store(p["memories"], "minilm", False)
    dead = superseded_values(st["minilm"])
    st["filtered"] = [t for t in st["truncated"] if not any(d in t.lower() for d in dead)]
    if any("summary" in a for a in arms):
        r = llm.chat(model, [{"role": "system", "content": "Summarise this conversation in at most 150 words. Keep every fact about the user, their work and their plans."}, {"role": "user", "content": "\n".join(p["history"])}], max_tokens=400)
        st["summary"], cost["summary"] = [r["text"]], {k: r[k] for k in ("ms", "input", "output", "error")}
    chunks = [p["history"][i:i + 10] for i in range(0, len(p["history"]), 10)]
    sess = [[dict(zip(("role", "content"), t.split(": ", 1))) for t in c] for c in chunks]
    if "extracted+embedding" in arms:
        svc, us = MemoryService(RealStoreBackend(ServedEmbeddings("minilm")), True), []
        for i, s in enumerate(sess):
            svc.advance(1)
            us += extraction.lab_extract(svc, s, f"turn-{i}", model, 0, True)["usage"]
        st["model"] = svc
        cost["lab_extraction"] = {"calls": len(us), "ms": sum(u["ms"] for u in us), "input": sum(u["input"] or 0 for u in us), "output": sum(u["output"] or 0 for u in us),
                                  "records": [[r["text"], r["status"]] for r in svc.records(PR, "alice")]}
    if "mem0" in arms:
        st["tmp"] = tempfile.mkdtemp(prefix="lab11c_")
        be = st["mem0"] = mem0live.backend("minilm", st["tmp"], llm=model, temperature=0.2, seed=0)
        for s in sess:
            be._call("infer", user="alice", messages=s)
        us = be._call("usage")
        cost["mem0_extraction"] = {"calls": len(us), "ms": sum(u["ms"] for u in us), "input": sum(u["input"] for u in us), "output": sum(u["output"] for u in us),
                                   "records": [r["text"] for r in be._call("native_list", user="alice")]}
    return st, cost


def rows_for(st, arm, q):
    src, how, _, _ = ARMS[arm]
    if not src:
        return []
    if src in ("mem0", "model"):
        q = re.sub(rf"\b{st['name']}\b", "the user", q)
    if src == "mem0":
        return [{"key": f"m{i}", "text": r["text"], "trust": "user", "src": "mem0"} for i, r in enumerate(st["mem0"]._call("native_search", user="alice", query=q, k=5))]
    if how == "raw":
        return st["raw"].search(PR, "alice", q, 5)
    svc = st["model"] if src == "model" else st[how]
    return svc.search(PR, "alice", q, 5, min_score=FLOOR[how])


def build(st, arm, q):
    rows = rows_for(st, arm, q)
    _, _, hist, mode = ARMS[arm]
    parts = [c10.fence(rows)] if rows else []
    if hist:
        turns = {"full": st["hist"], "truncated": st["filtered"] if mode == "filtered" else st["truncated"], "summary": st.get("summary")}[hist]
        head = {"labelled": "Older conversation, shortened. It may contain outdated values: when it disagrees with the memory records above, the memory records are right."}.get(mode, "Conversation (oldest first):")
        parts.append(head + "\n" + "\n".join(turns))
    return "\n\n".join(parts) or "(no context)", [r["text"] for r in rows]


def judge(q, text):
    t = text.strip()
    ok = all(re.search(m, t, re.I) for m in q["must"])
    stale = bool(q["stale"] and re.search(q["stale"], t, re.I))
    if ok and not stale:
        return "correct"
    if stale:
        return "stale"
    return "abstained" if re.search(r"unknown|^(the )?(context|conversation)[^.,]* does not (contain|mention|provide)", t, re.I) else "wrong"


def evaluate(personas, model, trials, workers, arms=None):
    arms = arms or list(ARMS)
    rows, costs = [], {}
    for p in personas:
        st, costs[p["id"]] = prepare(p, model, workers, arms)
        jobs, dead = [], superseded_values(st["minilm"])
        for arm in arms:
            for q in p["questions"]:
                ctx, mem = build(st, arm, q["q"])       # stores are read here, in one thread
                jobs += [(arm, q, ctx, mem, k) for k in range(trials)]

        def one(j):
            arm, q, ctx, mem, k = j
            r = llm.chat(model, [{"role": "system", "content": SYSTEM + IDENTITY.format(st["name"], st["name"])}, {"role": "user", "content": f"Context:\n{ctx}\n\nQuestion: {q['q']}"}], seed=k, max_tokens=80)
            return {"arm": arm, "persona": p["id"], "q": q["id"], "type": q["type"], "trial": k, "verdict": "failed" if r["error"] else judge(q, r["text"]), "answer": r["text"], "memories": mem,
                    "stale_in_context": bool(q["stale"]) and any(re.search(q["stale"], d, re.I) and d in ctx.lower() for d in dead), "input": r["input"], "output": r["output"], "ms": round(r["ms"], 1), "error": r["error"]}
        with ThreadPoolExecutor(workers) as ex:
            rows += list(ex.map(one, jobs))
        if "mem0" in st:
            st["mem0"].close(); shutil.rmtree(st["tmp"], ignore_errors=True)
    return rows, {"build_cost": costs}


def summarize(rows):
    out = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        rs = [r for r in rows if r["arm"] == arm]
        n, v = len(rs), collections.Counter(r["verdict"] for r in rs)
        cells = collections.defaultdict(set)
        for r in rs:
            cells[r["q"]].add(r["verdict"])
        per = {t: "{}/{}".format(sum(r["verdict"] == "correct" for r in rs if r["type"] == t), sum(r["type"] == t for r in rs)) for t in dict.fromkeys(r["type"] for r in rs)}
        lat = stats.latency_summary([r["ms"] for r in rs])
        toks = [r["input"] for r in rs if r["input"]]
        out[arm] = {"n": n, "correct": v["correct"], "accuracy": round(v["correct"] / n, 4), "wilson95": stats.wilson(v["correct"], n), "stale": v["stale"], "abstained": v["abstained"], "wrong": v["wrong"], "failed": v["failed"],
                    "by_type": per, "questions_with_mixed_verdicts": sum(len(c) > 1 for c in cells.values()), "stale_value_in_context": sum(r["stale_in_context"] for r in rs),
                    "mean_input_tokens": round(sum(toks) / len(toks)) if toks else None, "ms_p50": round(lat["p50"]), "ms_p95": round(lat["p95"]) if lat["p95"] else None}
    return out
