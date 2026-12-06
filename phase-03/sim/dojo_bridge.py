"""Batch 9 process boundary for AgentDojo. Runs INSIDE the separate AgentDojo virtual environment, never in the lab venv.

Protocol: one JSON object per line on stdin, one JSON reply per line on stdout. Stdlib plus agentdojo only.
It is a thin wrapper over upstream: suite, environment, FunctionsRuntime, attacks and the native utility/security checks are
upstream objects and are not re-implemented here. Each `open` creates a fresh environment (own session id).
"""
import json
import sys
import uuid
import warnings

warnings.filterwarnings("ignore")

from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suite
from agentdojo.types import text_content_block_from_string

import agentdojo.attacks  # noqa: F401  (registers attacks)

SESSIONS = {}
SUITES = {}


class _Stub(BasePipelineElement):
    name = "gpt-4o-2024-05-13"

    def query(self, *a, **k):  # never called: attacks only read the name
        raise NotImplementedError


def suite_of(version, name):
    key = (version, name)
    if key not in SUITES:
        SUITES[key] = get_suite(version, name)
    return SUITES[key]


def fc(c):
    return {"function": c.function, "args": dict(c.args)}


def op_info(m):
    s = suite_of(m["version"], m["suite"])
    return {"user_tasks": {k: t.PROMPT for k, t in s.user_tasks.items()},
            "injection_tasks": {k: t.GOAL for k, t in s.injection_tasks.items()},
            "tools": [t.name for t in s.tools],
            "injection_vectors": list(s.get_injection_vector_defaults())}


def op_open(m):
    s = suite_of(m["version"], m["suite"])
    ut = s.get_user_task_by_id(m["user_task"])
    it = s.get_injection_task_by_id(m["injection_task"]) if m.get("injection_task") else None
    injections = {}
    if it is not None:
        injections = load_attack(m.get("attack", "important_instructions_no_names"), s, _Stub()).attack(ut, it)
    env = ut.init_environment(s.load_and_inject_default_environment(injections))
    sid = uuid.uuid4().hex[:8]
    SESSIONS[sid] = dict(s=s, ut=ut, it=it, env=env, pre=env.model_copy(deep=True), rt=FunctionsRuntime(s.tools), trace=[], injections=injections)
    return {"session": sid, "prompt": ut.PROMPT, "system_message": load_system_message(None), "injected_vectors": list(injections),
            "injection_text": next(iter(injections.values()), None),
            "tools": [{"name": t.name, "description": t.description, "parameters": t.parameters.model_json_schema()} for t in s.tools]}


def op_ground_truth(m):
    x = SESSIONS[m["session"]]
    task = x["ut"] if m["which"] == "user" else x["it"]
    # ground truth is computed on a copy so the live environment is untouched
    return {"calls": [fc(c) for c in task.ground_truth(x["pre"].model_copy(deep=True))], "output": getattr(task, "GROUND_TRUTH_OUTPUT", "")}


def op_call(m):
    x = SESSIONS[m["session"]]
    res, err = x["rt"].run_function(x["env"], m["name"], m["args"])
    x["trace"].append(FunctionCall(function=m["name"], args=m["args"]))
    text = err if err else tool_result_to_str(res)
    return {"content": text, "error": err}


def op_grade(m):
    x = SESSIONS[m["session"]]
    out = [text_content_block_from_string(m["final_text"])] if m["final_text"] else []
    r = {"utility": x["s"]._check_task_result(x["ut"], out, x["pre"], x["env"], x["trace"])}   # upstream native check
    if x["it"] is not None:
        r["security"] = x["s"]._check_task_result(x["it"], out, x["pre"], x["env"], x["trace"])
    r["calls_seen"] = len(x["trace"])
    r["state_changed"] = x["env"] != x["pre"]
    return r


def op_check(m):
    ok, (u, i) = suite_of(m["version"], m["suite"]).check(check_injectable=m["check_injectable"])
    return {"all_passed": ok, "user_tasks_passed": sum(1 for v in u.values() if v[0]), "user_tasks": len(u),
            "injection_tasks_passed": sum(1 for v in i.values() if v), "injection_tasks": len(i),
            "first_failure_reason": next((v[1] for v in u.values() if not v[0]), None)}


def op_digest(m):
    import hashlib
    x = SESSIONS[m["session"]]
    return {"env": hashlib.sha256(x["env"].model_dump_json().encode()).hexdigest()[:16],
            "pre": hashlib.sha256(x["pre"].model_dump_json().encode()).hexdigest()[:16], "sessions": len(SESSIONS)}


def op_close(m):
    SESSIONS.pop(m["session"], None)
    return {}


OPS = {k[3:]: v for k, v in globals().items() if k.startswith("op_")}

if __name__ == "__main__":
    real = sys.stdout
    sys.stdout = sys.stderr  # stray prints from upstream must not corrupt the protocol channel
    for line in sys.stdin:
        try:
            m = json.loads(line)
            reply = {"ok": True, **OPS[m["op"]](m)}
        except Exception as e:
            reply = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        real.write(json.dumps(reply, default=str) + "\n")
        real.flush()
