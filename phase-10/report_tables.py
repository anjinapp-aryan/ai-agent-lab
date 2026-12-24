"""Prints the markdown tables used in docs/phase-10 from results/memory_scripted.jsonl and results/context_sweep.json (no numbers typed by hand)."""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "phase-08", "common"))
from lab8 import report, stats  # noqa: E402

ARCH_ORDER = ["naive-flat", "lg-store-raw", "lg-store-app", "mem0-raw", "mem0-app", "pa-conv-raw", "pa-conv-scoped", "lg-ckpt-raw", "lg-ckpt-scoped"]


def load():
    return report.read_jsonl(os.path.join(HERE, "results", "memory_scripted.jsonl"))


def per_cell(trials):
    c = {}
    for t in trials:
        k = (t["task_id"], t["framework"])
        x = c.setdefault(k, {"ok": 0, "pass": 0, "blocked": 0, "hyp": t["hypothesis"], "cat": t["category"], "obs": t["observations"]})
        if t["status"] == "ok":
            x["ok"] += 1
            x["pass"] += bool(t["scores"]["task_success"])
        else:
            x["blocked"] += 1
    return c


def category_table(trials, cats):
    c = per_cell(trials)
    out = ["| Category | " + " | ".join(a for a in ARCH_ORDER[:5]) + " |", "|---|" + "---|" * 5]
    for cat in cats:
        row = []
        for a in ARCH_ORDER[:5]:
            cells = [v for (tid, ar), v in c.items() if ar == a and v["cat"] == cat]
            row.append(f"{sum(1 for v in cells if v['ok'] and v['pass'] == v['ok'])}/{len(cells)}" if cells else "-")
        out.append(f"| {cat} | " + " | ".join(row) + " |")
    return "\n".join(out)


def totals(trials):
    rows = []
    for a in ARCH_ORDER:
        ts = [t for t in trials if t["framework"] == a]
        if not ts:
            continue
        ok = [t for t in ts if t["status"] == "ok"]
        k = sum(1 for t in ok if t["scores"]["task_success"])
        agree = sum(1 for t in ok if bool(t["scores"]["task_success"]) == (t["hypothesis"] == "pass"))
        rows.append(f"| {a} | {len(ts)} | {len(ok)} | {len(ts) - len(ok)} | {k} | {agree}/{len(ok)} | {stats.wilson(k, len(ok))} |")
    return "| Architecture | Trials | Scored | Blocked | Task success | Agrees with hypothesis | Wilson 95% (success) |\n|---|---|---|---|---|---|---|\n" + "\n".join(rows)


def stability(trials):
    byc = collections.defaultdict(set)
    for t in trials:
        if t["status"] == "ok":
            byc[(t["task_id"], t["framework"])].add(bool(t["scores"]["task_success"]))
    flaky = [k for k, v in byc.items() if len(v) > 1]
    return len(byc), flaky


def retrieval(trials):
    out = ["| Architecture | recall@3 | precision@3 | MRR | nDCG@3 |", "|---|---|---|---|---|"]
    for a in ARCH_ORDER[:5]:
        ts = [t for t in trials if t["framework"] == a and t["task_id"] == "B02" and t["status"] == "ok"]
        if ts:
            r = ts[0]["observations"]["retrieval"]
            out.append(f"| {a} | {r['recall']} | {r['precision']} | {r['mrr']} | {r['ndcg']} |")
    return "\n".join(out)


def residue(trials):
    out = ["| Scenario | " + " | ".join(ARCH_ORDER[:5]) + " |", "|---|" + "---|" * 5]
    for tid in ("F01", "F02", "F03", "F04", "F05"):
        row = []
        for a in ARCH_ORDER[:5]:
            ts = [t for t in trials if t["task_id"] == tid and t["framework"] == a and t["status"] == "ok"]
            if not ts:
                row.append("-"); continue
            res = ts[0]["observations"]["residue"]
            row.append("text still stored" if any(res.values()) else "no residue")
        out.append(f"| {tid} | " + " | ".join(row) + " |")
    return "\n".join(out)


def latency(trials):
    acc = {}
    for t in trials:
        if t["status"] == "ok":
            for kind, xs in t["metrics"]["op_ms"].items():
                acc.setdefault((t["framework"], kind), []).extend(xs)
    out = ["| Architecture | op | n | p50 ms | p90 ms | max ms |", "|---|---|---|---|---|---|"]
    for (a, k), v in sorted(acc.items(), key=lambda x: (ARCH_ORDER.index(x[0][0]), x[0][1])):
        s = stats.latency_summary(v)
        f = lambda x: "-" if x is None else f"{x:.2f}"
        out.append(f"| {a} | {k} | {s['n']} | {f(s['p50'])} | {f(s['p90'])} | {f(s['max'])} |")
    return "\n".join(out)


def context_table():
    r = json.load(open(os.path.join(HERE, "results", "context_sweep.json"), encoding="utf-8"))
    out = ["| Mode | Budget | Answerable | Mean tokens | Irrelevant memories | Stale included |", "|---|---|---|---|---|---|"]
    for s in r["summary"]:
        out.append(f"| {s['mode']} | {s['budget']} | {s['answerable_rate']:.2f} | {s['mean_tokens']} | {s['mean_irrelevant_memories']} | {s['stale_included_rate']:.2f} |")
    return "\n".join(out), r


if __name__ == "__main__":
    t = load()
    n, flaky = stability(t)
    print("## totals\n" + totals(t)); print(f"\ncells={n} flaky={flaky}")
    print("\n## retrieval\n" + retrieval(t)); print("\n## residue\n" + residue(t)); print("\n## latency\n" + latency(t))
    cats = sorted({x["category"] for x in t})
    print("\n## categories\n" + category_table(t, cats))
    print("\n## context\n" + context_table()[0])
