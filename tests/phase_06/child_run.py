"""Subprocess driver for Phase 6 tests: tracing setup is process-global, so every traced run happens in a fresh interpreter.

Usage: python child_run.py <langgraph|pydantic-ai> <scenario>
Prints one JSON line (the outcome) on stdout. Scripted models only; no network except what LAB_TRACE_* selects.
"""
import json
import os
import sys
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for p in ("phase-01/common", "phase-01/langgraph-agent", "phase-01/pydantic-ai-agent", "tests/phase_01"):
    sys.path.insert(0, os.path.join(ROOT, p))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

SCRIPTS = {
    "seq": [("call", [("add", {"a": 120, "b": 45})]), ("text", "495")],
    "zero": [("call", [("divide", {"a": 10, "b": 0})]), ("text", "Cannot divide by zero.")],
}


def main():
    fw, scenario = sys.argv[1], sys.argv[2]
    from lab_common.tracing import setup_tracing
    from lab_common.obs import traced_run
    mode = setup_tracing(fw)
    import conftest
    if fw == "langgraph":
        import lg_agent
        run, mk = lg_agent.run, conftest.lg_model
    else:
        import pa_agent
        run, mk = pa_agent.run, conftest.pa_model
    question = os.environ.get("CHILD_QUESTION", "demo")
    out = {"mode": mode}
    if scenario == "concurrent":
        results = {}

        def work(sid):
            r = traced_run(run, question, framework=fw, session_id=sid, experiment_id="exp-" + sid, model=mk(SCRIPTS["seq"]))
            results[sid] = r.error
        ts = [threading.Thread(target=work, args=(s,)) for s in ("sess-A", "sess-B", "sess-C")]
        [t.start() for t in ts]
        [t.join() for t in ts]
        out["errors"] = results
    else:
        r = traced_run(run, question, framework=fw, session_id="sess-1", experiment_id="exp-1", model=mk(SCRIPTS[scenario]))
        out.update(error=r.error, answer=r.final_text, tools=[(t.name, t.status) for t in r.tool_calls])
    t0 = time.perf_counter()
    print(json.dumps(out), flush=True)
    print("RUN_DONE", flush=True)
    sys.stdout.flush()
    # normal interpreter exit follows: BatchSpanProcessor flushes in atexit; the parent measures that delay
    out_t = time.perf_counter() - t0
    _ = out_t


if __name__ == "__main__":
    main()
