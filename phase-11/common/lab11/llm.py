"""One chat call to a local llama.cpp server through the `openai` SDK (already a lab dependency). No retries: a failure is recorded, not hidden."""
import time

from openai import OpenAI

import local_models


def chat(model, messages, seed=0, temperature=0.2, max_tokens=300, schema=None):
    c = OpenAI(base_url=local_models.base_url(model), api_key="local", max_retries=0, timeout=180)
    kw = {"response_format": {"type": "json_schema", "json_schema": {"name": "out", "schema": schema, "strict": True}}} if schema else {}
    t = time.perf_counter()
    try:
        r = c.chat.completions.create(model=local_models.CHAT[model]["model"], messages=messages, seed=seed, temperature=temperature, max_tokens=max_tokens, **kw)
    except Exception as e:  # noqa: BLE001
        return {"text": "", "error": f"{type(e).__name__}: {str(e)[:200]}", "ms": (time.perf_counter() - t) * 1000, "input": None, "output": None, "finish": None}
    ch = r.choices[0]
    return {"text": ch.message.content or "", "error": None, "ms": (time.perf_counter() - t) * 1000, "input": r.usage.prompt_tokens, "output": r.usage.completion_tokens, "finish": ch.finish_reason}
