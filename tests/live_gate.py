"""Live (real provider) tests run only with `--run-live`. Loaded by `addopts = "-p live_gate"` in pyproject.toml.

Without the flag: live tests are skipped, env files are not loaded (this process and every child that inherits its environment)
and provider / tracing variables are removed, so an unmarked test cannot reach a provider or Langfuse either.
Not a conftest.py on purpose: `tests/conftest.py` would take the module name that `import conftest` expects from phase_01.
"""
import os

import pytest

SCRUBBED = ("MODEL_PROVIDER", "MODEL_NAME", "API_KEY", "BASE_URL", "OPENAI_API_KEY",
            "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_OTEL_HOST", "LANGSMITH_API_KEY", "LANGCHAIN_API_KEY",
            "LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT", "LANGSMITH_RUNS_ENDPOINTS", "TRACE_CONSOLE",
            "LAB_TRACE_EXPORT", "LAB_TRACE_LOCAL_URL", "LAB_TRACE_ALLOW_EXTERNAL", "LAB_TRACE_CAPTURE_CONTENT", "LAB_TRACE_PROJECT",
            "OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_EXPORTER_OTLP_HEADERS",
            "OTEL_EXPORTER_OTLP_TRACES_HEADERS", "OTEL_TRACES_EXPORTER", "OTEL_RESOURCE_ATTRIBUTES")


def pytest_addoption(parser):
    parser.addoption("--run-live", action="store_true", default=False,
                     help="run tests marked `live` against the real model provider (uses API quota)")


@pytest.hookimpl(tryfirst=True)
def pytest_load_initial_conftests(early_config):  # before any conftest or test module can call load_env()
    if early_config.known_args_namespace.run_live:
        return
    os.environ["LAB_NO_ENV_FILES"] = "1"
    for name in SCRUBBED:
        os.environ.pop(name, None)
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
        os.environ[name] = "false"
    os.environ["LAB_TRACE_EXPORT"] = "off"  # defence in depth: a test that forgets to scrub still cannot export


@pytest.hookimpl(tryfirst=True)  # runs before the skipif markers, so the reason shown is the real one
def pytest_runtest_setup(item):
    if item.get_closest_marker("live") and not item.config.getoption("run_live"):
        pytest.skip("live test: pass --run-live to run it (uses API quota)")
