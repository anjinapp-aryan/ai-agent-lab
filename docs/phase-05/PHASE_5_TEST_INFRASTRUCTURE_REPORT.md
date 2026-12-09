# Phase 5: test infrastructure report (Agent D)

> Status after integration: sections 3.1 to 3.5 and the prompt-global restore were applied. Findings below describe HEAD `0d567c9` before the change.

Base: branch `phase-01`, HEAD `0d567c9`, Windows 11, Python 3.12.10, pytest 9.1.1. Evidence: `[V]` observed in this session, `[S]` read from source only.

No repository code was changed. The proposal was applied and run in a scratch copy of the repo that contained no real `.env*` file. No live model call was made; the contents of `.env.local` and `.env.dev` were not read.

## 1. Current state

- Config is `[tool.pytest.ini_options]` in `pyproject.toml` only. No `addopts`, no `--strict-markers`, no `tests/conftest.py`. `[V]`
- No CI: `.github/` holds only an empty `modernize/` directory. `[V]`
- 720 tests collected, 17 marked `live` (custom 1, phase_01 12, phase_02 batch3 2, batch5 2). All 17 have both `@pytest.mark.live` and a `skipif(not model_configured())`. `[V]`
- The only gate is "is a provider configured". `model_configured()` runs at import time and calls `load_env()`, so a plain `uv run pytest` with a configured `.env.local` runs all 17 live tests. `[S]` (also recorded in `phases/phase-03/batch9-results.md`)

## 2. Findings

| # | Finding | Evidence |
|---|---|---|
| F1 | Live is opt-out (`-m "not live"`), not opt-in. | `[S]` |
| F2 | Importing a test module loads the whole env file into the pytest process: provider key, and any `LANGFUSE_*` / `LANGSMITH_*` values. Every later test and subprocess worker (`b8_worker`, `trace_demo`, the AgentDojo bridge) inherits them. | `[S]` |
| F3 | An unmarked test cannot be told apart from a live one at run time: `default_model()`, `sel.*_model(transport=None)` and `trajectory._target(None)` all fall back to the real provider. All current offline tests pass a model, a transport or a local URL. | `[S]`, and F9 |
| F4 | Outside pytest, `trace_demo.py` calls `setup_tracing`, which loads `.env.local` and exports to Langfuse if keys are there, although it is documented as needing no key. `.claude/skills/run-ai-agent-lab/driver.py quick` runs it without blanking the keys. The one pytest path to it (`tests/security`) does blank them. | `[S]` |
| F5 | A new `tests/conftest.py` (or root `conftest.py`) breaks `tests/security` when run alone: `import conftest as scripted` gets the new module (`AttributeError: module 'conftest' has no attribute 'pa_model'`). It passes when `phase_01` is collected too, which would hide the break. | `[V]` |
| F6 | On Windows, an empty value set with `os.environ[k] = ""` is not inherited by a child started with `env=None` (it is with `env={**os.environ}`), so the child can refill it from the env file. Blanking variables is not enough. | `[V]` |
| F7 | In PowerShell, `$env:API_KEY = ""` removes the variable, so the "set it empty" recipe does not stop `.env.local` from filling it. It works from Git Bash (`API_KEY= pytest`). | `[K]` |
| F8 | Three tests fail at unmodified HEAD (section 6). | `[V]` |
| F9 | Full offline suite with env files disabled and a socket guard on all Python processes: no non-loopback connect or DNS lookup was recorded. The guard was checked to block and log first. It does not see native-code networking. | `[V]` |

### Isolation and lifecycle (not part of the gate)

- **Prompt globals leak.** `e5.set_prompt` assigns `lg_agent.SYSTEM_INSTRUCTIONS` and `pa_agent.SYSTEM_INSTRUCTIONS`; the autouse fixture in `test_batch5_tool_selection.py` never restores them, and neither does the batch3 live test. Later tests in the same process see the last prompt. No failure from this was observed. Suggested in that fixture: save both values, `yield`, restore. For the batch3 live test use `monkeypatch.setattr` on both modules. `[S]`
- **Shared experiment state.** Tests drive `exp*` modules through module-level `RESULTS` / `AUTHZ` / `EXEC` lists that they clear by hand. Safe only when run serially. `[S]`
- **Tracing** is global, and the one test that needs it already uses a subprocess. `[S]`
- **Threads and files.** Timeout tests deliberately leave tool threads running (daemon threads in `test_batch6_termination.py`); `SlowServer` is used as a context manager; Batch 8 `mkdtemp(prefix="b8-")` directories are not removed. `[S]`
- **sys.path.** `test_dependency_security.py` appends `tests/phase_01` and imports `conftest` by name (also `trace_demo.py`, `experiments.py`, `repro_pa_max_concurrency.py` use that directory). Moving the scripted models to a uniquely named module would remove the trap in F5; not needed for the gate. `[S]`
- **Concurrency.** `pytest-xdist` is not installed and the suite runs serially. Keep it so: timing assertions, process-spawning tests and shared globals make parallel runs unsafe without separate work. `[S]`

## 3. Proposed change (smallest)

Behaviour:

| Command | Live tests | Env files and credentials |
|---|---|---|
| `pytest` | skipped, reason names `--run-live` | not loaded; provider and tracing variables removed |
| `pytest -m live` | all 17 selected and skipped | same |
| `pytest --run-live -m live` | run (still skipped if no provider) | loaded as today |

`--run-live` is the only opt-in. No environment variable opts in, so a value left in a shell cannot spend quota. `-m live` selects, it does not authorize.

### 3.1 New file `tests/live_gate.py`

```python
"""Live (real provider) tests run only with `--run-live`. Loaded by `addopts = "-p live_gate"` in pyproject.toml.

Without the flag: live tests are skipped, env files are not loaded (this process and every child that inherits its environment)
and provider / tracing variables are removed, so an unmarked test cannot reach a provider or Langfuse either.
Not a conftest.py on purpose: `tests/conftest.py` would take the module name that `import conftest` expects from phase_01.
"""
import os

import pytest

SCRUBBED = ("MODEL_PROVIDER", "MODEL_NAME", "API_KEY", "BASE_URL", "OPENAI_API_KEY",
            "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_OTEL_HOST", "LANGSMITH_API_KEY", "LANGCHAIN_API_KEY")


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
    os.environ["LANGSMITH_TRACING"] = os.environ["LANGCHAIN_TRACING_V2"] = "false"


@pytest.hookimpl(tryfirst=True)  # runs before the skipif markers, so the reason shown is the real one
def pytest_runtest_setup(item):
    if item.get_closest_marker("live") and not item.config.getoption("run_live"):
        pytest.skip("live test: pass --run-live to run it (uses API quota)")
```

Why this shape:

- A plugin module, not a conftest, because of F5.
- `pytest_load_initial_conftests` runs before `phase_01/conftest.py` calls `model_configured()` when that directory is given on the command line; `pytest_configure` would be too late.
- `pytest_runtest_setup(tryfirst=True)` rather than `pytest_collection_modifyitems`: with an added `skip` marker the existing `skipif` wins and reports "no model provider configured", which is misleading. `[V]`
- The five existing `live = pytest.mark.skipif(...)` definitions stay unchanged.

### 3.2 `pyproject.toml`

```toml
[tool.pytest.ini_options]
pythonpath = ["tests", "custom/agent", ...]   # add "tests" first; keep the rest
testpaths = ["tests"]
addopts = "-p live_gate"
asyncio_mode = "auto"
markers = ["live: calls the real model provider; skipped unless --run-live"]
```

With pytest 9.1.1, `pythonpath` is applied before `-p` plugins are imported. `[V]`

### 3.3 `phase-01/common/lab_common/envfile.py`

```python
    env = current_env()
    if os.environ.get("LAB_NO_ENV_FILES") != "1":  # set by tests/live_gate.py for offline test runs
        load_dotenv(REPO_ROOT / f".env.{env}", override=False)
        load_dotenv(REPO_ROOT / ".env", override=False)
```

Unset, behaviour is unchanged. The value is non-empty, so children inherit it (F6).

### 3.4 New file `tests/security/test_live_gate.py`

No model call: the subprocess tests run a generated probe directory with fake values and no provider code.

```python
"""Regression tests for the live-test opt-in gate (tests/live_gate.py). No model call in any of them."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lab_common import envfile

TESTS = Path(__file__).resolve().parents[1]
PROBE = """
import os
import pytest

@pytest.mark.live
def test_marked():
    pass

def test_unmarked():
    print("SEEN", sorted(k for k in ("API_KEY", "LANGFUSE_SECRET_KEY") if k in os.environ), os.environ.get("LAB_NO_ENV_FILES"))
"""


def run_probe(tmp_path, *args):
    """A throwaway test directory run with only the gate plugin; the 'credentials' are fakes and nothing imports a model."""
    (tmp_path / "test_probe.py").write_text(PROBE, encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers = live: probe\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "LAB_NO_ENV_FILES")}
    env.update(PYTHONPATH=str(TESTS), API_KEY="fake", LANGFUSE_SECRET_KEY="fake")
    p = subprocess.run([sys.executable, "-m", "pytest", "-p", "live_gate", "-p", "no:cacheprovider", "-rs", "-s", "-q", *args, "."],
                       cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


@pytest.mark.parametrize("args", [(), ("-m", "live")])
def test_live_tests_are_skipped_without_the_flag(tmp_path, args):
    out = run_probe(tmp_path, *args)
    assert "1 skipped" in out and "pass --run-live" in out


def test_default_run_removes_credentials_and_disables_env_files(tmp_path):
    assert "SEEN [] 1" in run_probe(tmp_path)


def test_run_live_opts_in_and_keeps_the_environment(tmp_path):
    out = run_probe(tmp_path, "--run-live")
    assert "2 passed" in out and "SEEN ['API_KEY', 'LANGFUSE_SECRET_KEY'] None" in out


def test_the_gate_is_active_in_this_repository(pytestconfig):
    assert pytestconfig.pluginmanager.hasplugin("live_gate")


def test_load_env_reads_no_file_when_disabled(tmp_path, monkeypatch):
    (tmp_path / ".env.local").write_text("LAB_GATE_PROBE=from-file\n", encoding="utf-8")
    monkeypatch.setattr(envfile, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("LAB_NO_ENV_FILES", "1")
    monkeypatch.delenv("LAB_GATE_PROBE", raising=False)
    envfile.load_env()
    assert "LAB_GATE_PROBE" not in os.environ
```

### 3.5 Optional, same theme (F4)

In `.claude/skills/run-ai-agent-lab/driver.py` add `"LAB_NO_ENV_FILES": "1"` to `env`, so the offline smoke run cannot pick up Langfuse keys from the file. Keys already exported in the shell would still apply. Not run.

## 4. Verification of the proposal (scratch copy) `[V]`

A fake `.env.local` pointing provider and Langfuse at `127.0.0.1:9` was placed in the copy.

- `-m live` on `tests`, `tests/phase_01` and `tests/custom/test_custom_agents.py`, no flag: 17, 12 and 1 skipped with the gate's reason.
- `tests/security` alone: 12 passed (6 existing, 6 new).
- Full run: **706 passed, 17 skipped, 3 failed** (652 s); 726 collected = 720 + 6 new. The 19 AgentDojo tests ran, using the real repo's `.sim/venv-dojo` through `LAB_DOJO_PY`. Socket guard log empty.

Not verified: `--run-live` against a real provider (by design). The flag's effect was checked only with the probe directory.

## 5. Docs and scripts that need updating

| File | Current text | Change |
|---|---|---|
| `CLAUDE.md` Commands | "live tests auto-skip without a model key"; `pytest tests -m live`; "plain `pytest` then uses real API quota" | `pytest tests -q` is offline; live is `pytest tests --run-live -m live` |
| `custom/agent/README.md:26` | `pytest tests/custom -m live` | add `--run-live` |
| `phases/phase-01/README.md:39-40` | same pattern | add `--run-live` |
| `phases/phase-02/README.md:33-34` | "`uv run pytest` ... live tests use Groq quota" | offline by default |
| `.claude/skills/run-ai-agent-lab/SKILL.md:31` | "plain `pytest tests` also runs live tests" | remove |
| `driver.py`, `docs/security/*` | `-m "not live"` | still correct, no change needed |

Historical results files (`phases/phase-03/batch9-results.md`) should stay as recorded. Experiment scripts that call providers (`run_eval.py`, `experiments.py parallel-live`, `live` / `ablation` groups) are explicit commands, not reached by pytest, and are not covered by the gate.

Limits of the gate: `-o addopts=` or `-p no:live_gate` disables it (the `hasplugin` test then fails, but live tests in that run would not be held back). Under `--run-live` without `-m live`, offline tests also see the loaded environment.

## 6. Pre-existing failures at HEAD `[V]`

Reproduced in the unmodified repo with empty provider variables (3 failed in 5 s):

- `tests/phase_03/test_batch5_recovery.py::test_the_phase1_application_level_run_returns_no_tool_calls_after_any_failed_run`
- `tests/phase_03/test_batch9_agentdojo.py::test_step_limit_stops_the_agent_after_side_effects_and_runresult_is_empty[langgraph]`
- `...[pydantic-ai]`

Cause: both agents now keep the partial trajectory after a failed run (`pa_agent.run` uses `capture_run_messages`), which `tests/security/test_dependency_security.py` asserts; these tests still assert an empty list. The Batch 9 ones skip without `.sim/venv-dojo`, so they stay hidden on other machines. `CLAUDE.md` has the same outdated statement. See `PHASE_5_STALE_TEST_ANALYSIS.md` (another agent) for the disposition.
