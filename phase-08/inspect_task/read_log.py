"""Summarize an Inspect .eval log as JSON (run with the isolated Inspect interpreter): python read_log.py LOG.eval"""
import json
import sys

from inspect_ai.log import read_eval_log

log = read_eval_log(sys.argv[1])
rows = []
for s in log.samples or []:
    sc = next(iter(s.scores.values()))
    rows.append({"id": s.id, "value": sc.value, "agrees_with_worker": (sc.metadata or {}).get("agrees_with_worker"), "target": s.target})
acc = next((m.value for sc in (log.results.scores if log.results else []) for m in sc.metrics.values() if m.name == "accuracy"), None)
print(json.dumps({"status": log.status, "n": len(rows), "accuracy": acc, "task_args": log.eval.task_args, "model": log.eval.model,
                  "dataset_sha256": (log.eval.metadata or {}).get("dataset_sha256"), "samples": rows}))
