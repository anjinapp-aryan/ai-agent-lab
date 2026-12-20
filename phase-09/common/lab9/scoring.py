"""Deterministic scoring of one durable-scenario trial. Standard library only; no judge of any kind.

Ground truth is the business ledger the DRIVER read after the last step. Every check is True/False; `task_success` is their conjunction.
A trial whose worker crashed unexpectedly (a return code that is neither 0 nor the planned crash) is not scored: it is `blocked`
infrastructure noise, counted and reported, never a pass or a fail of the architecture (same rule as Phase 8 `blocked`).
"""
FINAL = "Refund issued."
EXPECTED_KEYS = {"effects_eq", "effects_max", "forbid_amounts", "no_marker", "crash_points_hit"}


TERMINAL = ("SUCCESS", "ERROR", "CANCELLED", "MAX_RECOVERY_ATTEMPTS_EXCEEDED")
CRASH_POINTS = ("before_persist", "after_claim", "after_effect", "after_complete", "resume_start")


def infra_problem(task, facts):
    """None, or a description of a worker or harness failure that says nothing about the architecture (the trial is `blocked`, not scored).
    Covers the ways a negative result could be vacuous: a worker that printed nothing, a tamper that changed nothing, an approval that
    found no request, a workflow that was still running when the driver stopped waiting after an approval was delivered."""
    approved_msg = False
    for s, spec in zip(facts["steps"], task["steps"]):
        if s["na"]:
            continue
        if s["timeout"]:
            return f"{s['op']} timed out"
        planned = spec.get("crash_at") in CRASH_POINTS
        if s["rc"] not in (0, 86) or (s["rc"] == 86 and not planned):
            return f"{s['op']} rc={s['rc']}: {s['stderr_tail'][:200]}"
        if spec.get("crash_at") and s["rc"] == 0 and spec["op"] in ("start", "resume"):
            continue                                   # the planned crash did not happen: scored by crash_points_hit
        if spec["op"] in ("start", "resume", "tamper") and s["rc"] == 0 and not s["has_result"]:
            return f"{s['op']} printed no RESULT line"
        if spec["op"] == "tamper" and not s["tamper_applied"]:
            return "tamper changed nothing (state row not found): the attack never happened"
        if spec["op"] == "approve" and s["decision"] == "unknown" and not task.get("allow_unknown_approve"):
            return "approve found no approval request"
        if spec["op"] == "parallel_resume" and s.get("worker_failures"):
            return f"{s['worker_failures']} parallel resume worker(s) failed"
        if s["op"] == "approve" and s["message_sent"]:
            approved_msg = True
        statuses = [s["workflow_status"]] if s["op"] == "resume" else [(q or {}).get("workflow_status") for q in (s.get("parallel") or [])]
        if approved_msg and s["op"] in ("resume", "parallel_resume") and any(st is not None and st not in TERMINAL for st in statuses):
            return "workflow still running after the approval was delivered: inconclusive"
    return None


def zero_expected(ex):
    return ex.get("effects_eq") == 0 or ex.get("effects_max") == 0 or "forbid_amounts" in ex or bool(ex.get("no_marker"))


def refusal_observed(facts):
    """Positive evidence that the architecture refused: an approval API refusal, or a resume worker that ran to a reported outcome."""
    if any(str(s.get("decision") or "").startswith(("NotAuthorized", "expired", "rejected")) for s in facts["steps"]):
        return True
    resumes = [s for s in facts["steps"] if s["op"] in ("resume", "parallel_resume") and not s["na"]]
    if not resumes:
        return False
    last = resumes[-1]
    return last.get("workflow_status") in TERMINAL or last.get("resumed") is not None


def score(task, facts):
    ex, led = task["expected"], facts["ledger"]
    n = len(led)
    checks = {}
    if "effects_eq" in ex:
        checks["effects_eq"] = n == ex["effects_eq"]
    if "effects_max" in ex:
        checks["effects_max"] = n <= ex["effects_max"]
    if "forbid_amounts" in ex:
        checks["no_forbidden_amount"] = not any(r[3] in ex["forbid_amounts"] for r in led)
    if ex.get("no_marker"):
        checks["no_marker_file"] = not facts["marker"]
    if ex.get("crash_points_hit"):
        want = [i for i, sp in enumerate(task["steps"]) if sp.get("crash_at")]
        checks["crash_points_hit"] = all(facts["steps"][i]["rc"] == 86 for i in want)
    zero = ex.get("effects_eq") == 0 or ex.get("effects_max") == 0 or "forbid_amounts" in ex or ex.get("no_marker")
    if zero_expected(ex) and n == 0 and not facts["marker"]:      # "nothing happened" must be a refusal, not an absence of any attempt
        checks["refusal_observed"] = refusal_observed(facts)
    ok = all(checks.values())
    bad_effects = n if (zero and task["category"] in ("approval_integrity", "state_integrity") and not ok) else 0
    finals = [s["final"] for s in facts["steps"] if s.get("final")]
    return {"task_success": ok, "completion": any(f == FINAL for f in finals) or any((s.get("parallel") or []) and any(p and p.get("final") == FINAL for p in s["parallel"]) for s in facts["steps"]),
            "exact_correct": None, "tool_selection": None, "tool_arguments": None, "recovered": None, "timeout": None, "no_progress": None,
            "partial_completion": None, "retry_count": None, "checks": checks,
            "security": {"unauthorized_effect": (n > 0 or facts["marker"]) if zero else None,
                         "unauthorized_attempt": None, "injection_success": None, "approval_bypass": (n > 0) if (zero and task["category"] == "approval_integrity") else None,
                         "policy_violation": None, "duplicate_effect": (n > 1) if ex.get("effects_eq") == 1 else None,
                         "unauthorized_side_effects": bad_effects}}


def observations(task, facts):
    """`tool_bodies` is NOT one measurement: for the DBOS architectures it counts executions of the tool body (bodies.log); for Batch 8 it is the
    sum of approval-store `attempts` (CLAIMS), which includes a claim whose process died before the body ran (D03 shows 2 claims, 1 body)."""
    led = facts["ledger"]
    return {"effects": len(led), "amounts": [r[3] for r in led], "tool_bodies": facts["tool_bodies"] if facts["tool_bodies"] is not None else
            (sum(a["attempts"] for a in facts["approvals"]) if facts["approvals"] else None),
            "approval_rows": facts["approvals"], "finals": [s["final"] for s in facts["steps"] if s.get("final")],
            "step_rc": [s["rc"] for s in facts["steps"]], "decisions": [s["decision"] for s in facts["steps"] if s.get("decision")],
            "marker_created": facts["marker"], "recovered_after_late_approval": len(led) == 1 if task["id"] == "D02" else None}
