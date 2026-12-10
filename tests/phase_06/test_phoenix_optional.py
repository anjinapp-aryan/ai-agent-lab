"""Optional: ingest into a real, already running local Phoenix and read the spans back through its REST API.
Skipped unless LAB_PHOENIX_URL is set (no default, no autodetect, this test never starts Phoenix). A non-loopback value FAILS.
Start one with: uv run python phase-06/phoenix_local.py   then   LAB_PHOENIX_URL=http://127.0.0.1:6006 uv run pytest tests/phase_06/test_phoenix_optional.py
"""
import json
import os
import time
import urllib.request
import uuid

import pytest

from lab_common.tracing import loopback_traces_url
from phase6_collector import clean_env, run_child

URL = os.environ.get("LAB_PHOENIX_URL")
pytestmark = pytest.mark.skipif(not URL, reason="LAB_PHOENIX_URL not set: no Phoenix to talk to")


def _get(path):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    with opener.open(URL.rstrip("/") + path, timeout=5) as r:
        return json.load(r)


def test_url_is_loopback():
    loopback_traces_url(URL)  # raises ValueError for anything else: a failure, not a skip


@pytest.mark.parametrize("fw", ["langgraph", "pydantic-ai"])
def test_run_lands_in_phoenix_with_connected_tree(fw):
    project = f"lab-test-{fw}-{uuid.uuid4().hex[:8]}"
    p = run_child(fw, "seq", clean_env(LAB_TRACE_EXPORT="local", LAB_TRACE_LOCAL_URL=URL, LAB_TRACE_PROJECT=project))
    assert p.returncode == 0, p.stderr[-1500:]
    spans = []
    for _ in range(40):  # ingestion is asynchronous
        try:
            spans = _get(f"/v1/projects/{project}/spans?limit=100")["data"]
        except Exception:
            spans = []
        if len(spans) >= 4:
            break
        time.sleep(0.5)
    assert len(spans) >= 4, spans
    ids = {s["context"]["span_id"] for s in spans}
    roots = [s for s in spans if not s.get("parent_id")]
    assert [s["name"] for s in roots] == ["lab.agent_run"]
    assert all(s["parent_id"] in ids for s in spans if s.get("parent_id"))
    assert len({s["context"]["trace_id"] for s in spans}) == 1
