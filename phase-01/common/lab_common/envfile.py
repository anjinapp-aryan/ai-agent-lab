"""Select and load the environment file for the current APP_ENV (local | dev | prod).

Order (first definition wins, real process env always wins over files; telemetry-policy names are never read from files):
  1. .env.<APP_ENV>   e.g. .env.local, .env.dev, .env.prod   (git-ignored; copy from *.example)
  2. .env             optional shared base values (git-ignored)
APP_ENV comes from the process environment; default is "local".
"""
import os
from pathlib import Path

from dotenv import dotenv_values

VALID_ENVS = ("local", "dev", "prod")
REPO_ROOT = Path(__file__).resolve().parents[3]

# Telemetry policy is a real-process-environment decision. An env file (possibly copied from elsewhere) must not be able to
# turn export on, point it elsewhere, or enable a third-party tracer. These names are ignored when read from files.
FILE_BLOCKED_PREFIXES = ("LAB_TRACE_", "LANGSMITH_", "LANGCHAIN_", "OTEL_", "OPENINFERENCE_", "PHOENIX_")
LANGSMITH_OFF = ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING")


def _load_file(path: Path) -> None:
    if not path.is_file():
        return
    for name, value in dotenv_values(path).items():
        if value is None or name.startswith(FILE_BLOCKED_PREFIXES):
            continue
        os.environ.setdefault(name, value)  # real process env wins


def current_env() -> str:
    env = os.environ.get("APP_ENV", "local").strip().lower()
    if env not in VALID_ENVS:
        raise RuntimeError(f"APP_ENV={env!r} invalid; use one of {VALID_ENVS}")
    return env


def load_env() -> str:
    """Load env files for APP_ENV; returns the environment name."""
    env = current_env()
    if os.environ.get("LAB_NO_ENV_FILES") != "1":  # set by tests/live_gate.py for offline test runs
        _load_file(REPO_ROOT / f".env.{env}")
        _load_file(REPO_ROOT / ".env")
    for name in LANGSMITH_OFF:  # LangSmith uploads LangGraph prompts when any of these is true, with or without a key
        os.environ[name] = "false"
    os.environ["APP_ENV"] = env
    return env
