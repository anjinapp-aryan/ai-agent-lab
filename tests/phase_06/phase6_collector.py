"""Fake loopback OTLP/HTTP collector and a subprocess runner, shared by the Phase 6 tests. Raw request bytes are kept."""
import gzip
import http.server
import json
import os
import subprocess
import sys
import threading
import time

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHILD = os.path.join(os.path.dirname(__file__), "child_run.py")


class Collector:
    def __init__(self, status=200, delay=0.0, location=None):
        self.requests = []  # (path, headers dict, decompressed body)
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                outer.requests.append((self.path, dict(self.headers), body))
                time.sleep(delay)
                self.send_response(307 if location else status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def spans(self):
        out = []
        for _, _, body in self.requests:
            req = ExportTraceServiceRequest()
            req.ParseFromString(body)
            for rs in req.resource_spans:
                res = {a.key: a.value.string_value for a in rs.resource.attributes}
                for ss in rs.scope_spans:
                    for s in ss.spans:
                        attrs = {}
                        for a in s.attributes:
                            attrs[a.key] = a.value.string_value or a.value.int_value or a.value.bool_value or a.value.double_value
                        out.append({"name": s.name, "id": s.span_id.hex(), "parent": s.parent_span_id.hex(), "attrs": attrs,
                                    "events": [e.name for e in s.events], "status": s.status.code, "resource": res})
        return out

    def raw(self) -> bytes:
        return b"".join(b for _, _, b in self.requests) + b"".join(json.dumps(h).encode() for _, h, _ in self.requests)


def clean_env(**extra) -> dict:
    """Environment for a child: no provider/tracing variables inherited, no env files."""
    drop = ("MODEL_", "API_KEY", "BASE_URL", "OPENAI", "LANGFUSE", "LANGSMITH", "LANGCHAIN", "OTEL_", "LAB_TRACE", "TRACE_CONSOLE",
            "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env.update(LAB_NO_ENV_FILES="1", PYTHONIOENCODING="utf-8", PYDANTIC_AI_NO_BANNER="1", APP_ENV="local")
    env.update(extra)
    return env


def run_child(framework, scenario, env, timeout=120):
    t0 = time.perf_counter()
    p = subprocess.run([sys.executable, CHILD, framework, scenario], capture_output=True, text=True, encoding="utf-8",
                       env=env, timeout=timeout)
    p.elapsed = time.perf_counter() - t0
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("{")), "{}")
    p.outcome = json.loads(line)
    return p
