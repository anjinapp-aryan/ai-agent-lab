"""Phase 11 Objective D: Mem0 deletion and purge assurance (offline, deterministic).

Runs phase-11/ext/mem0_purge_probe.py in the isolated venv (.sim/venv-mem0) in offline mode: hashed embedder, scripted stub LLM, every
network connect blocked. Each assertion records documented UPSTREAM behaviour of mem0ai 2.2.1 / qdrant-client 1.21.0; a failure after a
version bump means the finding in docs/phase-11/MEM0_DELETION_AND_PURGE_AUDIT.md needs re-checking, not that the lab is broken.
The live (real model) results are in phase-11/results/mem0_purge.json and are not reproduced here.
"""
import json
import os
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PY = os.path.join(ROOT, ".sim", "venv-mem0", "Scripts", "python.exe")
PROBE = os.path.join(ROOT, "phase-11", "ext", "mem0_purge_probe.py")

pytestmark = pytest.mark.skipif(not os.path.exists(PY), reason=".sim/venv-mem0 is absent: Mem0 runs only in that isolated venv")

# hypothesis mismatches already recorded and explained in the audit doc; any other mismatch is a new surprise
KNOWN_MISMATCHES = {"D2.old_raw_in_qdrant_sqlite", "D4.raw_in_history_db_after", "D8.b_rows_then_vacuum.any_raw_text"}


@pytest.fixture(scope="module")
def res(tmp_path_factory):
    out = tmp_path_factory.mktemp("purge") / "r.json"
    p = subprocess.run([PY, "-X", "utf8", PROBE, "run", "--mode", "offline", "--out", str(out)], capture_output=True, text=True,
                       encoding="utf-8", timeout=180)
    assert p.returncode == 0, p.stdout[-800:] + p.stderr[-800:]
    return json.loads(out.read_text(encoding="utf-8"))


def F(res, sc):
    return res["scenarios"][sc]["facts"]


def test_offline_no_network_no_errors_and_only_known_mismatches(res):
    assert res["errors"] == {}
    assert res["net_attempts"] == []
    assert {m["key"] for m in res["mismatches"]} <= KNOWN_MISMATCHES
    assert res["fingerprint"]["mem0ai"] == "2.2.1" and len(res["fingerprint"]["script_sha256"]) == 64


def test_positive_controls_before_delete(res):
    f = F(res, "D1")
    for k in ("control_vector_row_live", "control_history_row_live", "control_raw_in_qdrant_sqlite", "control_raw_in_history_db",
              "control_vector_bytes_found", "control_search_finds"):
        assert f[k] is True, k
    assert F(res, "D5")["control_messages_row_live"] is True and F(res, "D6")["control_entity_row_live"] is True


def test_delete_is_logical_only_history_returns_text_through_public_api(res):
    f = F(res, "D1")
    assert f["same_get_none"] and f["same_search_clean"] and f["same_get_all_clean"]
    assert f["restart_get_none"] and f["restart_search_clean"] and f["restart_get_all_clean"]
    assert f["same_history_returns_text"] and f["restart_history_returns_text"]
    assert f["same_retry_delete_raises"] and f["restart_retry_delete_raises"]
    assert f["vector_live_rows_after"] is False and f["history_live_rows_after"] is True
    assert f["raw_in_history_db_after"] and f["raw_in_qdrant_sqlite_after"] and f["vector_bytes_remain_after"]
    assert f["utf16_found_after"] is False and f["keeper_intact"] is True
    assert f["highest"] == "logical deletion"


def test_update_keeps_old_value_in_history(res):
    f = F(res, "D2")
    assert f["control_old_in_history_row"] and f["old_in_history_after_delete"] and f["new_in_history_after_delete"]
    assert f["old_in_vector_live_row"] is False and f["highest"] == "logical deletion"


def test_delete_all_and_cross_user_isolation(res):
    f = F(res, "D3")
    assert f["a_all_gone_from_api_except_history"] and f["a_vector_live_rows_after"] == 0
    assert f["b_get_all_intact"] and f["b_raw_in_vector_live"] and f["b_search_for_a_text_leaks_a"] is False
    assert f["a_history_returns_text"] and f["a_raw_in_history_db_after"] and f["a_raw_in_qdrant_sqlite_after"]
    assert f["get_by_id_is_unscoped"] is True


def test_reset_leaves_bytes_in_qdrant_file(res):
    f = F(res, "D4")
    assert f["control_raw_before"] and f["get_all_clean_after_reset"] and f["post_reset_add_works"]
    assert f["raw_in_qdrant_after"] is True and f["highest"] == "retrieval-level deletion"


def test_messages_table_survives_delete_and_reaches_next_prompt(res):
    f = F(res, "D5")
    assert f["memory_extracted"] and f["messages_row_after_delete"] and f["messages_row_after_delete_all"]
    assert f["messages_row_after_restart_and_delete"] and f["next_prompt_contains_deleted_text"] is True
    assert f["messages_evicted_after_12_more_adds"] is True and f["raw_in_history_db_after_eviction"] is True


def test_entity_cleanup_skipped_after_restart_stub_extractor(res):
    f = F(res, "D6")
    assert res["scenarios"]["D6"]["stub"].startswith("regex")
    assert f["same_process_entity_rows_after_delete"] is False
    assert f["restart_entity_rows_after_delete"] is True and f["restart_vector_rows_after_delete"] == 0


def test_backup_restore_resurrects(res):
    f = F(res, "D7")
    assert f["gone_after_delete"] and f["resurrected_after_restore"] and f["search_finds_after_restore"]


def test_unsupported_procedures_on_copies(res):
    f = F(res, "D8")
    assert f["a_vacuum.history_raw_deleted_text"] is True and f["a_vacuum.qdrant_raw_deleted_text"] is False
    assert f["a_vacuum.vector_bytes_remain"] is False and f["a_vacuum.old_update_value_remains"] is True
    assert f["b_rows_then_vacuum.deleted_or_old_raw"] is False and f["b_rows_then_vacuum.history_of_deleted_empty"] is True
    assert f["b_rows_then_vacuum.engine_opens"] and f["b_rows_then_vacuum.kept_memory_still_live"]
    assert f["c_rmtree.files_remaining"] == 0 and f["c_rmtree.live_memories_lost"] is True
    assert res["scenarios"]["D8"]["UNSUPPORTED"] is True
