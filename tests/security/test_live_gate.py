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
