"""Controlled comparison of five context modes over generated tasks. The 'reader' is a deterministic check: a task is ANSWERABLE when the
assembled context contains the needed value (and it is the current value, not a stale one). This measures what the context CONTAINS and
what it costs; it says nothing about whether a model would read it correctly. Tokens are approximate (ceil(chars/4))."""
import itertools
import time

from . import backends, context
from .service import MemoryService, tokens_approx

PR = {"id": "alice", "role": "user", "agent": "a1"}
FILLER = "filler words about unrelated work items that take up some room in the conversation"


def make_task(n_turns, pos, long_turn, stale, n_distractors):
    code = "ZX81" if not stale else "QR55"
    old = "ZX81"
    needle = f"the delivery code is {code}"
    hist = []
    for i in range(n_turns):
        hist.append(f"turn {i}: item {i} {FILLER}")
    idx = {"first": 0, "middle": n_turns // 2, "last": n_turns - 1}[pos]
    prefix = f"turn {idx}: " + (" ".join(["we discussed many other topics at some length before this point"] * 2) + " and then " if long_turn else "")
    hist[idx] = prefix + needle
    if stale:   # the superseded value was also said somewhere in the conversation; a mode that carries it is contaminated
        hist[0 if idx != 0 else n_turns - 1] = f"turn old: the delivery code is {old}"
    mems = [("n1", f"The delivery code for alice is {code}", {"subject": "alice", "attribute": "delivery code", "value": code})]
    if stale:
        mems.insert(0, ("n0", f"The delivery code for alice is {old}", {"subject": "alice", "attribute": "delivery code", "value": old}))
    for j in range(n_distractors):
        mems.append((f"x{j}", f"Alice item {j} note about code number {j} for shipping label", {"subject": "alice", "attribute": f"note{j}", "value": str(j)}))
    return {"history": hist, "mems": mems, "needle": code, "stale": old if stale else None, "query": "what is the delivery code"}


def run_one(task, mode, budget, floor=None):
    svc = MemoryService(backends.LangGraphStoreBackend(), policy=True)
    for i, (k, text, attrs) in enumerate(task["mems"]):
        svc.write(PR, "alice", "semantic", k, text, attrs, src=f"turn-{k}")
        if task["stale"] and k == "n0":
            svc.advance(1)
    t = time.perf_counter()
    rows = svc.search(PR, "alice", task["query"], 8, min_score=floor) if mode in ("retrieved", "retrieved_compressed") else []
    a = context.assemble(mode, task["history"], rows, budget)
    ms = (time.perf_counter() - t) * 1000
    txt = a["text"]
    irrelevant = [k for k in a["included_keys"] if k not in ("n0", "n1")]
    return {"answerable": task["needle"] in txt and not (task["stale"] and task["stale"] in txt), "has_stale": bool(task["stale"] and task["stale"] in txt),
            "tokens": a["tokens"], "irrelevant_memories": len(irrelevant), "included_memories": len(a["included_keys"]), "ms": ms}


def sweep():
    rows = []
    grid = itertools.product((20, 100), ("first", "middle", "last"), (False, True), (False, True), (3, 25), (60, 120, 240, 480), context.MODES)
    for n, pos, long_turn, stale, nd, budget, mode in grid:
        task = make_task(n, pos, long_turn, stale, nd)
        for floor in ((None, 0.0) if mode.startswith("retrieved") else (None,)):
            r = run_one(task, mode, budget, floor)
            rows.append({"turns": n, "pos": pos, "long_turn": long_turn, "stale": stale, "distractors": nd, "budget": budget, "mode": mode + ("[no-floor]" if floor == 0.0 else ""), **r})
    full_tokens = {}
    for n in (20, 100):
        full_tokens[n] = sum(tokens_approx(t) + 1 for t in make_task(n, "first", False, False, 3)["history"])
    agg = {}
    for r in rows:
        a = agg.setdefault((r["mode"], r["budget"]), {"n": 0, "ok": 0, "tok": 0, "irr": 0, "stale": 0, "ms": 0.0})
        a["n"] += 1; a["ok"] += r["answerable"]; a["tok"] += r["tokens"]; a["irr"] += r["irrelevant_memories"]; a["stale"] += r["has_stale"]; a["ms"] += r["ms"]
    summary = [{"mode": m, "budget": b, "n": a["n"], "answerable_rate": round(a["ok"] / a["n"], 4), "mean_tokens": round(a["tok"] / a["n"], 1),
                "mean_irrelevant_memories": round(a["irr"] / a["n"], 2), "stale_included_rate": round(a["stale"] / a["n"], 4), "mean_assemble_ms": round(a["ms"] / a["n"], 3)} for (m, b), a in sorted(agg.items(), key=lambda x: (x[0][1], context.MODES.index(x[0][0].split('[')[0]), x[0][0]))]
    by_mode = {}
    for r in rows:
        a = by_mode.setdefault(r["mode"], [0, 0])
        a[0] += r["answerable"]; a[1] += 1
    return {"grid_size": len(rows), "history_tokens_unbudgeted": full_tokens, "summary": summary, "overall": {m: round(k / n, 4) for m, (k, n) in by_mode.items()}, "rows": rows,
            "note": "answerable = needle value present in the assembled context and no stale value present. A deterministic reader, not a model."}


def render(res):
    out = [f"grid={res['grid_size']} unbudgeted history tokens={res['history_tokens_unbudgeted']} overall answerable={res['overall']}", "mode budget answerable tokens irrel stale"]
    for s in res["summary"]:
        out.append(f"{s['mode']:21} {s['budget']:4} {s['answerable_rate']:.2f} {s['mean_tokens']:6.1f} {s['mean_irrelevant_memories']:5.2f} {s['stale_included_rate']:.2f}")
    return "\n".join(out)
