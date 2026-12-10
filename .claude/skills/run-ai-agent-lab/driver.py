"""Offline smoke driver for ai-agent-lab. Run from repo root:
    uv run python .claude/skills/run-ai-agent-lab/driver.py [quick|full]
No model key needed. Each step is a real entry point of the lab, not pytest.
"""
import os, subprocess, sys, time

env = {**os.environ, "PYDANTIC_AI_NO_BANNER": "1", "PYTHONIOENCODING": "utf-8", "LAB_NO_ENV_FILES": "1", "LAB_TRACE_EXPORT": "off"}
STEPS = [
    ("langgraph trace tree", ["phase-01/trace_demo.py", "langgraph", "seq"], "traces: 1"),
    ("pydantic-ai bad-args trace", ["phase-01/trace_demo.py", "pydantic-ai", "badargs"], "ERROR"),
    ("parallel vs sequential tools", ["phase-01/experiments.py", "parallel-offline"], "PARALLEL"),
    ("phase-2 wire/scripted batch1", ["phase-02/exp_batch1.py"], "saved"),
]
rc = 0
for name, args, expect in STEPS:
    t = time.perf_counter()
    p = subprocess.run([sys.executable, *args], env=env, capture_output=True,
                       text=True, encoding="utf-8", timeout=300)
    ok = p.returncode == 0 and expect in p.stdout
    rc |= not ok
    print(f"{'PASS' if ok else 'FAIL'} {name} ({time.perf_counter()-t:.1f}s)")
    if not ok:
        print(p.stdout[-800:], p.stderr[-800:])
if len(sys.argv) > 1 and sys.argv[1] == "full":
    p = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-m", "not live"], env=env)
    rc |= p.returncode
sys.exit(rc)
