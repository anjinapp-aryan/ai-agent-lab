"""Provider configuration (data-driven, secrets stay in the environment). Standard library only.

Status values: CONFIGURED | NOT PROBED (local server, no probe requested) | NOT CONFIGURED (no credentials / service not running) | BLOCKED (configured but known unusable, with reason).
An offline run never needs any provider. Nothing here makes a network call unless probe=True (Ollama, localhost only).
"""
import json
import os
import urllib.request

PATH = os.path.join(os.path.dirname(__file__), "..", "..", "config", "providers.json")


def table(path=PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["providers"]


def resolve(pid: str, model=None, env=None, probe=False, path=PATH) -> dict:
    env = os.environ if env is None else env
    cfg = table(path).get(pid)
    if cfg is None:
        return {"provider": pid, "status": "NOT CONFIGURED", "reason": "unknown provider id"}
    model_id = model or cfg["default_model"]
    out = {"provider": pid, "model_id": model_id, "base_url": cfg["base_url"], "exec_type": cfg["exec_type"],
           "independent": cfg["independent"], "aggregator": cfg["aggregator"], "min_interval_s": cfg.get("min_interval_s", 0),
           "pricing": cfg.get("pricing"), "model_verified": cfg.get("verified", False) if model in (None, cfg["default_model"]) else False,
           "api_key": None, "status": "CONFIGURED", "reason": ""}
    key_env = cfg.get("key_env")
    if key_env:
        key = (env.get(key_env) or "").strip()
        if not key and cfg.get("legacy_generic_key") and (env.get("MODEL_PROVIDER") or "").strip().lower() == pid:
            key = (env.get("API_KEY") or "").strip()  # the Phase 1 convention: MODEL_PROVIDER/API_KEY select the one baseline provider
            if key and not model and (env.get("MODEL_NAME") or "").strip():
                out["model_id"] = env["MODEL_NAME"].strip()
        if not key:
            out.update(status="NOT CONFIGURED", reason=f"{key_env} not set")
            return out
        out["api_key"] = key
    else:
        out["api_key"] = "local"
        if probe:
            try:
                with urllib.request.urlopen(cfg["probe_url"], timeout=1.5) as r:  # localhost only (probe_url comes from the table)
                    tags = json.load(r)
                have = {m.get("name") for m in tags.get("models", [])}
                if out["model_id"] not in have:
                    out.update(status="BLOCKED", reason=f"model {out['model_id']} not pulled (never pulled automatically)")
            except Exception as e:  # noqa: BLE001
                out.update(status="NOT CONFIGURED", reason=f"local server not reachable ({type(e).__name__})")
        else:
            out.update(status="NOT PROBED", reason="local server not probed (pass probe=True / --probe)")
    if out["status"] == "CONFIGURED" and cfg.get("known_issue"):
        out["reason"] = cfg["known_issue"]
    return out


def public(status: dict) -> dict:
    """The status without the secret."""
    return {k: v for k, v in status.items() if k != "api_key"}


def independent_live_count(statuses) -> int:
    """Genuinely independent providers that actually ran: aggregators and local servers do not count."""
    return len({s["provider"] for s in statuses if s["status"] == "CONFIGURED" and s["independent"] and not s["aggregator"]
                and s["exec_type"] == "live"})
