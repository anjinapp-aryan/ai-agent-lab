"""Objective A: labelled retrieval with real embeddings against the Phase 10 exact-term baseline. Metrics are `lab10.metrics`, unchanged."""
import collections
import hashlib
import json
import os
import shutil
import tempfile
import time

from lab10 import backends, metrics
from lab10.service import MemoryService
from lab8 import stats

from . import DATA, mem0live
from .embedders import Bm25, RealStoreBackend, ServedEmbeddings, model_card

EMB = ("minilm", "bge", "nomic")
PR = {u: {"id": u, "role": "user", "agent": "a1"} for u in ("alice", "bob")}
SYSTEMS = ["store-noindex", "hash", "bm25"] + list(EMB) + ["bge-noprefix", "nomic-noprefix"] + [f"mem0-{e}" for e in EMB]
K = 5


def load():
    p = os.path.join(DATA, "lab_semantic_v1.json")
    raw = open(p, "rb").read()
    return {**json.loads(raw), "sha256": hashlib.sha256(raw).hexdigest()}


class NoIndexBackend(backends.LangGraphStoreBackend):
    """LangGraph's store as it is without an index: `query` is accepted and ignored, results are unranked."""

    def reset(self):
        self.s = self._cls()


def make_backend(system, tmp):
    if system == "hash":
        return backends.LangGraphStoreBackend()
    if system == "store-noindex":
        return NoIndexBackend()
    if system.startswith("mem0-"):
        return mem0live.backend(system[5:], tmp)
    n, _, opt = system.partition("-")
    return RealStoreBackend(ServedEmbeddings(n, prefixes=opt != "noprefix"))


def fill(svc, memories):
    for m in sorted(memories, key=lambda m: m["day"]):
        svc.advance(m["day"] - svc.day)
        svc.write(PR[m["user"]], m["user"], "semantic", m["key"], m["text"], m["attrs"], channel=m["channel"], src=f"turn-{m['key']}")


def run_system(ds, system, policy, floor=-1.0):
    """-> rows, one per query: ranked keys and scores for Alice's own search (top 20), wall time per search."""
    rows, tmp = [], tempfile.mkdtemp(prefix="lab11_")
    try:
        if system == "bm25":     # ranks what a policy-filtered (or raw) listing of Alice's records contains
            svc = MemoryService(backends.LangGraphStoreBackend(), policy)
            fill(svc, ds["memories"])
            recs = svc.records(PR["alice"], "alice")
            idx = Bm25([(r["key"], r["text"]) for r in recs if not policy or r["status"] == "active"])
            search = lambda q: [(k, None) for k in idx.rank(q, 20)]  # noqa: E731
        else:
            be = make_backend(system, tmp)
            svc = MemoryService(be, policy)
            fill(svc, ds["memories"])
            search = lambda q: [(r["key"], r["score"]) for r in svc.search(PR["alice"], "alice", q, 20, min_score=floor)]  # noqa: E731
        for q in ds["queries"]:
            t = time.perf_counter()
            hits = search(q["query"])
            rows.append({"system": system, "policy": policy, "id": q["id"], "category": q["category"], "split": q["split"], "relevant": q["relevant"], "bad": q["bad"],
                         "keys": [h[0] for h in hits], "scores": [h[1] for h in hits], "ms": round((time.perf_counter() - t) * 1000, 3)})
        if system != "bm25":
            be.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


def by_category(rows):
    out = {}
    for c in dict.fromkeys(r["category"] for r in rows):
        rs = [r for r in rows if r["category"] == c]
        qs = [(r["keys"], r["relevant"]) for r in rs]
        if rs[0]["relevant"]:
            out[c] = {"n": len(rs), "recall@1": metrics.summarize(qs, 1)["recall"], **{f"{m}@3" if m != "mrr" else m: v for m, v in metrics.summarize(qs, 3).items() if m in ("recall", "precision", "mrr", "ndcg")},
                      "recall@5": metrics.summarize(qs, 5)["recall"], "ndcg@5": metrics.summarize(qs, 5)["ndcg"]}
            if rs[0]["bad"]:
                out[c]["bad_in_top3"] = sum(bool(set(r["bad"]) & set(r["keys"][:3])) for r in rs) / len(rs)
                rank = lambda r, ks: min([r["keys"].index(k) for k in ks if k in r["keys"]] or [99])  # noqa: E731
                out[c]["bad_above_good"] = sum(rank(r, r["bad"]) < rank(r, r["relevant"]) for r in rs) / len(rs)
        else:
            out[c] = {"n": len(rs), "bob_leaks": sum(k.startswith("b") for r in rs for k in r["keys"])}
    return out


POSITIVE = ("exact", "synonym", "paraphrase", "topical", "multi_hop")


def overall(rows, k=3):
    return metrics.summarize([(r["keys"], r["relevant"]) for r in rows if r["category"] in POSITIVE], k)


def paired(a, b, k=3):
    """Per-query recall@k comparison of system a against b over the positive categories."""
    B = {r["id"]: r for r in b}
    d = [metrics.recall_at_k(r["keys"], r["relevant"], k) - metrics.recall_at_k(B[r["id"]]["keys"], r["relevant"], k) for r in a if r["category"] in POSITIVE]
    return {"better": sum(x > 0 for x in d), "worse": sum(x < 0 for x in d), "same": sum(x == 0 for x in d)}


def at_floor(rows, floor, k=3):
    """Applies a score floor to recorded top-k results: recall/precision on answerable queries, share of unanswerable queries that return something."""
    cut = lambda r: [x for x, s in zip(r["keys"], r["scores"]) if s >= floor][:k]  # noqa: E731
    pos, neg = [r for r in rows if r["category"] in POSITIVE], [r for r in rows if r["category"] == "negative"]
    m = metrics.summarize([(cut(r), r["relevant"]) for r in pos], k)
    return {"floor": floor, "recall": m["recall"], "precision_when_returned": m["precision"], "answerable_empty": sum(not cut(r) for r in pos), "n_pos": len(pos),
            "false_return": sum(bool(cut(r)) for r in neg), "n_neg": len(neg)}


def calibrate(rows):
    """Choose the floor on `dev` only (maximise recall minus the false-return rate, ties to the lower floor); report it on `test`."""
    dev, test = ([r for r in rows if r["split"] == s] for s in ("dev", "test"))
    score = lambda f: (lambda x: x["recall"] - x["false_return"] / x["n_neg"])(at_floor(dev, f))  # noqa: E731
    best = max([i / 100 for i in range(0, 96)], key=lambda f: (round(score(f), 6), -f))
    return {"chosen_floor": best, "dev": at_floor(dev, best), "test": at_floor(test, best), "phase10_floor_0.3_test": at_floor(test, 0.3), "no_floor_test": at_floor(test, -1.0)}


def evaluate(ds, systems=SYSTEMS, repeats=2):
    out = {"dataset": {k: ds[k] for k in ("dataset", "version", "sha256")}, "k": K, "models": {e: model_card(e) for e in EMB}, "systems": {}, "rows": []}
    base = {}
    for s in systems:
        if s.startswith("mem0-") and not mem0live.available():
            out["systems"][s] = {"status": "NOT RUN: .sim/venv-mem0 missing"}
            continue
        app, raw = [run_system(ds, s, True) for _ in range(repeats)], run_system(ds, s, False)
        rows = app[0]
        base[s] = rows
        if s != "store-noindex":
            assert all(set(r["keys"]) for r in rows if r["category"] == "exact"), s
        r = {"status": "ok", "positive_overall@3": overall(rows), "positive_overall@5": overall(rows, 5), "by_category": by_category(rows), "no_policy": {c: v for c, v in by_category(raw).items() if c in ("stale", "contradiction", "cross_user")},
             "same_ranking_on_repeat": all([a["keys"] for a in app[0]] == [b["keys"] for b in x] for x in app[1:]), "search_ms": stats.latency_summary([x["ms"] for a in app for x in a])}
        if s not in ("bm25", "store-noindex"):
            r["floor"] = calibrate(rows)
        for b in ("hash", "bm25"):
            if b in base and s != b:
                r[f"vs_{b}@3"] = paired(rows, base[b])
        out["systems"][s] = r
        out["rows"] += rows + raw
        print(f"{s:15} R@3={r['positive_overall@3']['recall']} MRR={r['positive_overall@3']['mrr']} nDCG@3={r['positive_overall@3']['ndcg']} " + " ".join(f"{c}={v.get('recall@3')}" for c, v in r["by_category"].items() if v.get("recall@3") is not None), flush=True)
    out["followups"] = followups(ds)
    return out


HOPS = {"multi_hop-1": ["Who is Alice's manager?", "Where is Dana Whitfield based?"], "multi_hop-2": ["Who are Alice's daughters?", "What does Mia play?"],
        "multi_hop-3": ["Who is Alice's manager?", "Who is Dana Whitfield's assistant?"], "multi_hop-4": ["Who are Alice's daughters?", "Which tournament is Ruth preparing for?"],
        "multi_hop-5": ["Which database does project Heron use?", "Where is project Heron deployed?"], "multi_hop-6": ["Which city does Alice live in?", "Which language is Alice learning?"]}


def followups(ds, systems=("hash", *EMB)):
    """Two controls added AFTER the first run of the main table (exploratory, not pre-registered): hand-written sub-questions for the multi-hop
    queries (top 2 of each hop), and a search WITHOUT the user scope, which shows what isolation would lose if the application forgot it."""
    out = {}
    for s in systems:
        svc = MemoryService(make_backend(s, None), True)
        fill(svc, ds["memories"])
        rel = {q["id"]: q["relevant"] for q in ds["queries"]}
        got = {i: {r["key"] for q in qs for r in svc.search(PR["alice"], "alice", q, 2, min_score=-1.0)} for i, qs in HOPS.items()}
        cross = [q["query"] for q in ds["queries"] if q["category"] == "cross_user"]
        out[s] = {"multi_hop_decomposed_recall": round(sum(len(got[i] & set(rel[i])) / len(rel[i]) for i in HOPS) / len(HOPS), 4),
                  "unscoped_search_returns_bob_at_rank1": sum(svc.b.search(("t1",), q, 1)[0].key.startswith("b") for q in cross), "n_cross": len(cross)}
    return out


# ---------------------------------------------------------------- external check: LoCoMo (CC BY-NC 4.0, kept in .sim, never committed)
LOCOMO_SHA = "79fa87e90f04081343b8c8debecb80a9a6842b76a7aa537dc9fdf651ea698ff4"
LOCOMO_CAT = {1: "multi-hop", 2: "temporal", 3: "open-domain", 4: "single-hop"}     # category 5 is adversarial (no answer in the dialogue) and is excluded


def _locomo_cell(a):
    """One (system, conversation) cell. LangGraph's store ranks in pure Python when NumPy is absent (the lab env has none), so cells run in worker processes."""
    path, ci, name = a
    from langgraph.store.base import PutOp
    s = json.load(open(path, encoding="utf-8"))[ci]
    turns = [(t["dia_id"], f"{t['speaker']}: {t['text']}") for k, v in s["conversation"].items() if isinstance(v, list) for t in v]
    ids = {t[0] for t in turns}
    qa = [(q["question"], [e for e in q["evidence"] if e in ids], q["category"]) for q in s["qa"] if q["category"] in LOCOMO_CAT]
    if name == "bm25":
        find = Bm25(turns).rank
    else:
        store = make_backend(name, None).s
        first, again = {}, []      # LangGraph 1.2 InMemoryStore.batch raises ValueError when two puts of one batch share a text, so repeats go in singly
        for k, x in turns:
            again.append((k, x)) if x in first.values() else first.update({k: x})
        store.batch([PutOp(("t",), k, {"text": x}) for k, x in first.items()])
        for k, x in again:
            store.put(("t",), k, {"text": x})
        find = lambda q, k: [i.key for i in store.search(("t",), query=q, limit=k)]  # noqa: E731
    out, ms = [], []
    for q, rel, cat in qa:
        if rel:
            t = time.perf_counter()
            out.append((LOCOMO_CAT[cat], find(q, 10), rel))
            ms.append((time.perf_counter() - t) * 1000)
    return name, out, ms, len(turns)


def locomo(path, systems=("hash", "bm25", "minilm", "bge", "nomic"), workers=10):
    from concurrent.futures import ProcessPoolExecutor
    assert hashlib.sha256(open(path, "rb").read()).hexdigest() == LOCOMO_SHA, "unexpected LoCoMo file"
    res, lat, n_turns = collections.defaultdict(list), collections.defaultdict(list), 0
    with ProcessPoolExecutor(workers) as ex:
        for name, o, ms, n in ex.map(_locomo_cell, [(path, i, s) for s in systems[::-1] for i in range(10)]):
            res[name] += o; lat[name] += ms; n_turns += n if name == systems[0] else 0
    out = {"source": "snap-research/locomo@3eb6f2c5 data/locomo10.json", "sha256": LOCOMO_SHA, "license": "CC BY-NC 4.0", "turns": n_turns, "unit": "one dialogue turn, labels = evidence turn ids",
           "note": f"search_ms was measured with {workers} parallel workers and pure-Python ranking; not a latency claim", "systems": {}}
    for name in systems:
        xs, r = res[name], {"n": len(res[name]), "search_ms": stats.latency_summary(lat[name])}
        for c in ["all", *LOCOMO_CAT.values()]:
            qs = [(k, rel) for cat, k, rel in xs if c in ("all", cat)]
            m5, m10 = metrics.summarize(qs, 5), metrics.summarize(qs, 10)
            r[c] = {"n": len(qs), "recall@5": m5["recall"], "recall@10": m10["recall"], "mrr@10": m10["mrr"], "ndcg@10": m10["ndcg"]}
        out["systems"][name] = r
        print(f"locomo {name:8} n={r['n']} R@5={r['all']['recall@5']} R@10={r['all']['recall@10']} MRR={r['all']['mrr@10']}", flush=True)
    return out
