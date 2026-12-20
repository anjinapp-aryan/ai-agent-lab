"""Induce the suspected cause: the 180 s communicate() timeout in exp3_batch8.finish_proc firing during the `restart` fixture only."""
import subprocess, sys, pytest

class Induce:
    def pytest_collection_finish(self, session):
        import exp3_batch8 as e8
        orig = e8.finish_proc
        def short(p):
            try:
                out, err = p.communicate(timeout=0.3)          # stands in for a suspended host: wall clock jumps past the limit
            except subprocess.TimeoutExpired:
                p.kill(); p.communicate(); raise
            return orig_after(p, out, err)
        import json
        def orig_after(p, out, err):
            line = next((x for x in reversed(out.splitlines()) if x.startswith("RESULT:")), None)
            return {"rc": p.returncode, "result": json.loads(line[7:]) if line else None, "stderr_tail": ""}
        e8.finish_proc = short
sys.exit(pytest.main(["tests/phase_03/test_batch8_durable_approval.py", "-q", "-p", "no:cacheprovider", "-k", "restart_uses_three or nothing_is_resumable or checkpoint_files_are_pickles", "--junitxml=.sim/induce.xml"], plugins=[Induce()]))
