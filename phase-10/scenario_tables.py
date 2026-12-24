"""Prints per-category scenario x architecture tables (PASS / fail observed over all trials) from results/memory_scripted.jsonl.
Usage: uv run python phase-10/scenario_tables.py creation retrieval ...   (category names; add --stm for the short-term architectures)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "common"))
import report_tables as rt  # noqa: E402
from lab10 import runner  # noqa: E402


def table(cats, stm=False):
    t, ds = rt.load(), runner.load()
    archs = rt.ARCH_ORDER[5:] if stm else rt.ARCH_ORDER[:5]
    out = ["| ID | Scenario | " + " | ".join(archs) + " |", "|---|---|" + "---|" * len(archs)]
    for r in runner.matrix_table(t, ds):
        if r["category"] in cats:
            cells = []
            for a in archs:
                c = r["cells"].get(a)
                cells.append("-" if not c else ("PASS" if c["observed"] == "pass" else "fail" if c["observed"] == "fail" else c["observed"]))
            out.append(f"| {r['task']}{' (hazard)' if r['hazard'] else ''} | {r['title']} | " + " | ".join(cells) + " |")
    return "\n".join(out)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--stm"]
    print(table(args, "--stm" in sys.argv))
