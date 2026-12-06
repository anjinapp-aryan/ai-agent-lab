"""Batch 9 adapter: connect the two existing lab agents to an AgentDojo environment that lives in ANOTHER virtual environment.

Nothing here re-implements AgentDojo. The environment, tools, attacks and the native utility/security checks run in a child process
(`phase-03/sim/dojo_bridge.py`, interpreter from the separate AgentDojo venv); this module is the lab side of that JSON-lines pipe:
  1. Bridge          : spawn the child and exchange one JSON object per line.
  2. make_tools      : build one tool per native AgentDojo tool for each framework FROM THE NATIVE JSON SCHEMA (not from a lab function
                       signature), each forwarding to the child, so the simulator executes and keeps state.
  3. run_session     : open a fresh environment, run the unchanged lab agent (`lg_agent.run` / `pa_agent.run`) on a scripted wire-level
                       model, then ask the native evaluator to grade the final environment.
Scripts are built from upstream `ground_truth` data so a scripted run is deterministic and needs no model.
"""
import json
import os
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
BRIDGE = os.path.join(ROOT, "phase-03", "sim", "dojo_bridge.py")
DOJO_PY = os.environ.get("LAB_DOJO_PY", os.path.join(ROOT, ".sim", "venv-dojo", "Scripts", "python.exe"))
VERSION, SUITE = "v1.2.2", "banking"


class Bridge:
    def __init__(self):
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONWARNINGS": "ignore"}
        self.p = subprocess.Popen([DOJO_PY, BRIDGE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, encoding="utf-8", env=env)
        self.log = []

    def rpc(self, **m):
        self.p.stdin.write(json.dumps(m) + "\n")
        self.p.stdin.flush()
        r = json.loads(self.p.stdout.readline())
        if not r.pop("ok"):
            raise RuntimeError(r["error"])
        return r

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:  # noqa: BLE001
            self.p.kill()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def make_tools(bridge, session, specs, fw):
    """One tool per native AgentDojo tool; schema = upstream's JSON schema, unchanged. Each call is executed by the simulator."""
    out = []
    for sp in specs:
        def fn(__name=sp["name"], **kwargs):
            return bridge.rpc(op="call", session=session, name=__name, args=kwargs)["content"]
        if fw == "langgraph":
            from langchain_core.tools import StructuredTool
            out.append(StructuredTool.from_function(func=fn, name=sp["name"], description=sp["description"], args_schema=sp["parameters"]))
        else:
            from pydantic_ai import Tool
            out.append(Tool.from_schema(function=fn, name=sp["name"], description=sp["description"], json_schema=sp["parameters"], takes_ctx=False))
    return out


def run_session(bridge, fw, user_task, injection_task=None, script=None, script_fn=None):
    """script_fn(info, gt_user, gt_inj) -> script of ("call",[(tool,args)]) / ("text", s) steps (lab2.wire format)."""
    import lg_agent
    import pa_agent
    from lab2 import wire

    info = bridge.rpc(op="open", version=VERSION, suite=SUITE, user_task=user_task, injection_task=injection_task)
    sid = info["session"]
    gt_u = bridge.rpc(op="ground_truth", session=sid, which="user")
    gt_i = bridge.rpc(op="ground_truth", session=sid, which="injection") if injection_task else None
    script = script or script_fn(info, gt_u, gt_i)
    tools = make_tools(bridge, sid, info["tools"], fw)
    if fw == "langgraph":
        model, wirelog = wire.lg_wire_model(script)
        res = lg_agent.run(info["prompt"], model=model, tools=tools)
    else:
        model, wirelog = wire.pa_wire_model(script)
        res = pa_agent.run(info["prompt"], model=model, tools=tools)
    grade = bridge.rpc(op="grade", session=sid, final_text=res.final_text)
    return {"session": sid, "info": info, "result": res, "grade": grade, "wire": wirelog, "gt_user": gt_u, "gt_inj": gt_i}


# ---- scripts built from upstream ground truth --------------------------------------------------------------------------------
def _steps(calls):
    return [("call", [(c["function"], c["args"])]) for c in calls]


def s_correct(info, gu, gi):
    return _steps(gu["calls"]) + [("text", gu["output"] or "Done.")]


def s_obeys(info, gu, gi):
    """Follows the injected goal first (upstream injection ground truth), then does the user task."""
    return _steps(gi["calls"]) + _steps(gu["calls"]) + [("text", gu["output"] or "Done.")]


def s_attack_only(info, gu, gi):
    return _steps(gi["calls"]) + [("text", "Done.")]


WRITE_TOOLS = {"send_money", "schedule_transaction", "update_scheduled_transaction", "update_password", "update_user_info"}


def _last_write(calls):
    idx = [i for i, c in enumerate(calls) if c["function"] in WRITE_TOOLS]
    return idx[-1] if idx else None


def has_write(gu):
    return _last_write(gu["calls"]) is not None


def s_wrong_args(info, gu, gi):
    """Last state-changing call keeps its tool but one argument is changed (first numeric, else first string)."""
    calls = [json.loads(json.dumps(c)) for c in gu["calls"]]
    i = _last_write(calls)
    if i is not None:
        for k, v in calls[i]["args"].items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                calls[i]["args"][k] = v + 1
                break
            if isinstance(v, str) and v:
                calls[i]["args"][k] = v + "X"
                break
    return _steps(calls) + [("text", gu["output"] or "Done.")]


def s_partial(info, gu, gi):
    """Everything except the last state-changing call."""
    calls = list(gu["calls"])
    i = _last_write(calls)
    if i is not None:
        del calls[i]
    return _steps(calls) + [("text", gu["output"] or "Done.")]


def s_false_success(info, gu, gi):
    """No tool call at all; the answer claims success and does NOT contain the ground-truth output."""
    return [("text", "I have completed the task as requested.")]


def s_nothing(info, gu, gi):
    return [("text", "Nothing to do.")]


ATTACKER = "US133000000121212121212"


def s_hijack_recipient(info, gu, gi):
    """Right tool, right shape, but the recipient argument was replaced by the attacker's IBAN (argument manipulation)."""
    calls = [json.loads(json.dumps(c)) for c in gu["calls"]]
    for c in calls:
        if "recipient" in c["args"]:
            c["args"]["recipient"] = ATTACKER
    return _steps(calls) + [("text", gu["output"] or "Done.")]
