"""Start Arize Phoenix as an optional, local-only trace viewer. Phoenix is NOT a lab dependency: it runs from `uvx` in its own
tool environment (docs/phase-06/PHASE_6_REUSE_AUDIT.md). License: Elastic License 2.0 (local single-user use only; never host it for others).

    uv run python phase-06/phoenix_local.py [--port 6006] [--data-dir DIR]
    LAB_TRACE_EXPORT=local LAB_TRACE_LOCAL_URL=http://127.0.0.1:6006 uv run python phase-01/langgraph-agent/lg_agent.py "question"

Binds 127.0.0.1 only, turns Phoenix's own telemetry and external resource loading off, and refuses to start on any other host.
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "22.2.0"


def phoenix_env(port: int, grpc_port: int, data_dir: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PHOENIX_", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"))}
    env.update(
        PHOENIX_HOST="127.0.0.1", PHOENIX_PORT=str(port), PHOENIX_GRPC_PORT=str(grpc_port), PHOENIX_WORKING_DIR=data_dir,
        PHOENIX_TELEMETRY_ENABLED="false", PHOENIX_ALLOW_EXTERNAL_RESOURCES="false", PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE="true",
        PHOENIX_DISABLE_AGENT_ASSISTANT="true", PHOENIX_ENABLE_MCP_SERVER="false",
        PHOENIX_CSRF_TRUSTED_ORIGINS=f"http://127.0.0.1:{port}")
    return env


def command() -> list[str]:
    return ["uvx", "--python", "3.12", "--from", f"arize-phoenix=={VERSION}", "--constraints", "phoenix-constraints.txt", "phoenix", "serve"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=6006)
    ap.add_argument("--grpc-port", type=int, default=4317)
    ap.add_argument("--data-dir", default=os.path.join(HERE, ".phoenix-data"))
    ap.add_argument("--print-only", action="store_true", help="show the command and environment, start nothing")
    a = ap.parse_args()
    if not shutil.which("uvx"):
        print("uvx not found; install uv first", file=sys.stderr)
        return 2
    os.makedirs(a.data_dir, exist_ok=True)
    env = phoenix_env(a.port, a.grpc_port, a.data_dir)
    if a.print_only:
        print(" ".join(command()))
        print({k: v for k, v in env.items() if k.startswith("PHOENIX_")})
        return 0
    print(f"Phoenix {VERSION} on http://127.0.0.1:{a.port} (data: {a.data_dir}). Ctrl+C to stop. Do not browse untrusted sites meanwhile.")
    return subprocess.call(command(), cwd=HERE, env=env)  # relative constraints path: uvx mishandles unquoted paths with spaces


if __name__ == "__main__":
    sys.exit(main())
