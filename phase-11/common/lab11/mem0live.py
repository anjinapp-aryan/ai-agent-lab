"""Starts the Phase 11 Mem0 bridge (isolated venv) through the unchanged Phase 10 `BridgeBackend` client."""
import os

import local_models
from lab10 import backends

from . import ROOT

SCRIPT = os.path.join(ROOT, "phase-11", "ext", "mem0_live_bridge.py")


def backend(embed, data_dir, llm=None, temperature=0.0, seed=None):
    m = local_models.EMBED[embed]
    env = {"LAB11_EMBED_URL": local_models.base_url(embed), "LAB11_EMBED_MODEL": m["model"], "LAB11_EMBED_DIMS": str(m["dims"]), "LAB11_LLM_TEMPERATURE": str(temperature)}
    if llm:
        env.update(LAB11_LLM_URL=local_models.base_url(llm), LAB11_LLM_MODEL=local_models.CHAT[llm]["model"])
    if seed is not None:
        env["LAB11_LLM_SEED"] = str(seed)
    return backends.BridgeBackend(f"mem0+{embed}", backends.MEM0_PY, SCRIPT, data_dir, env)


available = backends.mem0_available
