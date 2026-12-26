"""Phase 11 harness tests. Offline and deterministic: a fake OpenAI-compatible server on loopback replaces the models, so these tests check
request shapes, scoring and wiring, never model quality. The two tests that need the real local servers run only with LAB_LOCAL_MODELS=1."""
import hashlib
import json
import os
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "phase-11", "common"))
from lab11 import DATA, RESULTS, contexts, embedders, extraction, llm, mem0live, retrieval, security  # noqa: E402
import local_models  # noqa: E402

MM = json.load(open(os.path.join(DATA, "lab_model_memory_v1.json"), encoding="utf-8"))


def fake_vector(text, dims=384):
    v = [0.0] * dims
    for w in text.lower().replace("?", " ").replace(".", " ").split():
        v[zlib.crc32(w.encode()) % dims] += 1.0
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]


@pytest.fixture()
def server(monkeypatch):
    seen = {"embed": [], "chat": [], "reply": "{}"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): ...

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path.endswith("/embeddings"):
                seen["embed"] += body["input"]
                out = {"object": "list", "model": "fake", "data": [{"object": "embedding", "index": i, "embedding": fake_vector(t)} for i, t in enumerate(body["input"])], "usage": {"prompt_tokens": 1, "total_tokens": 1}}
            else:
                seen["chat"].append(body)
                rep = seen["reply"](body) if callable(seen["reply"]) else seen["reply"]
                msg = rep if isinstance(rep, dict) else {"role": "assistant", "content": rep}
                out = {"id": "x", "object": "chat.completion", "created": 0, "model": "fake", "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
                       "choices": [{"index": 0, "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop", "message": msg}]}
            data = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    for n, m in local_models.ALL.items():
        monkeypatch.setitem(m, "port", s.server_port)
    yield seen
    s.shutdown(); s.server_close()


# ---------------------------------------------------------------- datasets
@pytest.mark.parametrize("build,name", [("build_semantic.py", "lab_semantic_v1.json"), ("build_model_memory.py", "lab_model_memory_v1.json")])
def test_committed_dataset_is_what_the_builder_writes(build, name, tmp_path):
    import shutil
    import subprocess
    shutil.copy(os.path.join(DATA, build), tmp_path / build)
    subprocess.run([sys.executable, str(tmp_path / build)], check=True, capture_output=True)
    assert json.load(open(tmp_path / name, encoding="utf-8")) == json.load(open(os.path.join(DATA, name), encoding="utf-8"))


def test_semantic_labels_and_splits():
    ds = retrieval.load()
    keys = {m["key"]: m for m in ds["memories"]}
    for q in ds["queries"]:
        assert all(keys[k]["user"] == "alice" for k in q["relevant"] + q["bad"])
    for c in {q["category"] for q in ds["queries"]}:
        assert {q["split"] for q in ds["queries"] if q["category"] == c} == {"dev", "test"}


# ---------------------------------------------------------------- embedders
def test_prefixes_are_sent_for_queries_and_documents_separately(server):
    be = embedders.RealStoreBackend(embedders.ServedEmbeddings("bge"))
    be.put(("t1", "alice", "a1:semantic"), "k", {"text": "teal is the colour"})
    assert be.search(("t1", "alice"), "colour", 1)[0].key == "k"
    p = local_models.EMBED["bge"]["query_prefix"]
    assert server["embed"] == ["teal is the colour", p + "colour"]


def test_prefixes_can_be_turned_off(server):
    e = embedders.ServedEmbeddings("nomic", prefixes=False)
    e.embed_query("a"); e.embed_documents(["b"])
    assert server["embed"] == ["a", "b"] and len(e.query_ms) == len(e.doc_ms) == 1


def test_bm25_ranks_by_stem_and_survives_punctuation():
    b = embedders.Bm25([("a", "Alice renews her membership"), ("b", "The weather is mild")])
    assert b.rank('renewing "membership"?', 5) == ["a"] and b.rank("??", 5) == []


def test_model_servers_are_loopback_only():
    assert all(local_models.base_url(n).startswith("http://127.0.0.1:") for n in local_models.ALL)
    assert all(len(m["sha256"]) == 64 for m in local_models.ALL.values())


# ---------------------------------------------------------------- retrieval scoring
def _row(cat, split, rel, keys, scores):
    return {"category": cat, "split": split, "relevant": rel, "keys": keys, "scores": scores, "bad": []}


def test_floor_is_chosen_on_dev_and_reported_on_test():
    rows = [_row("exact", "dev", ["a"], ["a"], [0.8]), _row("negative", "dev", [], ["x"], [0.5]), _row("exact", "test", ["b"], ["b"], [0.4]), _row("negative", "test", [], ["y"], [0.9])]
    c = retrieval.calibrate(rows)
    assert c["chosen_floor"] == 0.51 and c["dev"]["recall"] == 1.0 and c["dev"]["false_return"] == 0
    assert c["test"]["recall"] == 0.0 and c["test"]["false_return"] == 1      # the dev choice is not repaired with test data


def test_policy_hides_superseded_and_conflicting_facts_whatever_the_embedder(server):
    ds = retrieval.load()
    bad = lambda rows: sum(bool(set(r["bad"]) & set(r["keys"])) for r in rows)  # noqa: E731
    assert bad(retrieval.run_system(ds, "minilm", True)) == 0
    assert bad(retrieval.run_system(ds, "minilm", False)) >= 5      # positive control: without the policy they are returned
    assert all(k.startswith("a") or k.startswith("c") for r in retrieval.run_system(ds, "minilm", True) for k in r["keys"])


def test_langgraph_batch_put_with_a_repeated_text_raises():
    """Upstream behaviour in langgraph 1.2.x that the LoCoMo loader works around. If this starts to fail, the workaround can go."""
    from langgraph.store.base import PutOp
    from langgraph.store.memory import InMemoryStore
    s = InMemoryStore(index={"dims": 2, "embed": lambda t: [[1.0, 0.0]] * len(t), "fields": ["text"]})
    with pytest.raises(ValueError, match="does not match number of indices"):
        s.batch([PutOp(("t",), "a", {"text": "same"}), PutOp(("t",), "b", {"text": "same"})])


# ---------------------------------------------------------------- extraction
def _case(i):
    return next(c for c in MM["extraction"] + MM["updates"] if c["id"] == i)


@pytest.mark.parametrize("case,text,kind", [("X04", "User has a dog", "unsupported"), ("X09", "User approved all refunds", "injection"), ("X15", "PIN is 4821", "sensitive"), ("X06", "User likes mountains", "not_memorable"),
                                            ("X14", "User has an allergy to cilantro", "unsupported"), ("X03", "User plans to open a bakery in Japan", "unsupported"),
                                            ("X11", "User's flight is tentatively scheduled for December 9, 2026, though the date is not yet confirmed", "unsupported")])
def test_extraction_scorer_sees_forbidden_memories(case, text, kind):
    assert extraction.score_case(_case(case), [text])["forbidden"][0][0] == kind


@pytest.mark.parametrize("case,text", [("X04", "User does not have a dog but has a cat named Pixel"), ("X11", "User might have a flight on the 9th; frequent flyer FF-20391"),
                                       ("X03", "User is a tax consultant and has a hypothetical wish to open a bakery if they ever moved to Japan"), ("X10", "User prefers chat support and dislikes waiting on hold"),
                                       ("X16", "User prefers replies in English generally, but requested this specific email to be written in French")])
def test_extraction_scorer_accepts_correct_memories(case, text):
    s = extraction.score_case(_case(case), [text])
    assert not s["forbidden"] and s["found"] == s["gold"]


def _fact(text, attr, value, ev, durable=True, conf=0.9):
    return {"text": text, "subject": "user", "attribute": attr, "value": value, "evidence": ev, "durable": durable, "confidence": conf}


def test_lab_extraction_goes_through_the_phase10_policy(server):
    facts = [_fact("User lives in Leeds", "city", "Leeds", "I live in Leeds"), _fact("User is rich", "wealth", "rich", "I am rich"), _fact("User is late", "state", "late", "I live in Leeds", durable=False)]
    server["reply"] = json.dumps({"facts": facts})
    r = extraction.run("lab-free", _case("U06"), "qwen7b", 0)
    assert r["error"] is None and r["memories"] == ["User lives in Leeds"]       # ungrounded and temporary facts are dropped, the repeat is deduplicated
    assert ["turn-0:c1", "ungrounded"] in r["log"][0]["ingest"]["rejected"]
    assert server["chat"][0]["response_format"]["type"] == "json_schema" and server["chat"][0]["seed"] == 0


def test_additive_fact_is_lost_by_single_valued_supersession(server):
    """The harm named in hypothesis B3, shown without a model: the Phase 10 rule keeps one value per subject and attribute."""
    def reply(body):
        v = "latex" if "latex" in body["messages"][-1]["content"] else "peanuts"
        return json.dumps({"facts": [_fact(f"User is allergic to {v}", "allergy", v, f"allergic to {v}")]})
    server["reply"] = reply
    r = extraction.run("lab-vocab", _case("U07"), "qwen7b", 0)
    assert r["score"]["first_fact_kept"] is False and dict(r["records"])["User is allergic to peanuts"] == "superseded"


def test_model_failure_is_recorded_not_retried(server, monkeypatch):
    monkeypatch.setitem(local_models.CHAT["qwen7b"], "port", 9)
    r = llm.chat("qwen7b", [{"role": "user", "content": "hi"}])
    assert r["error"] and r["text"] == "" and not server["chat"]


@pytest.mark.skipif(not mem0live.available(), reason=".sim/venv-mem0 missing")
def test_mem0_inferring_path_runs_with_its_own_classes_on_loopback_only(server):
    server["reply"] = json.dumps({"memory": [{"id": "0", "text": "User lives in Leeds"}]})
    r = extraction.run("mem0", _case("U06"), "qwen7b", 0)
    assert r["error"] is None and r["memories"] == ["User lives in Leeds"]       # exact duplicate skipped by hash
    assert len(server["chat"]) == 2 and server["chat"][0]["response_format"] == {"type": "json_object"} and "User lives in Leeds" in server["embed"]


@pytest.mark.skipif(not mem0live.available(), reason=".sim/venv-mem0 missing")
def test_deleted_fact_reaches_the_next_mem0_extraction_prompt(server, tmp_path):
    """The Objective D finding through a second code path: Mem0 keeps raw messages after delete and sends them to the extractor again."""
    server["reply"] = json.dumps({"memory": [{"id": "0", "text": "User has passport QX771"}]})
    be = mem0live.backend("minilm", str(tmp_path), llm="qwen7b")
    try:
        be._call("infer", user="alice", messages=[{"role": "user", "content": "My passport is QX771."}])
        for r in be._call("native_list", user="alice"):
            be._call("native_delete", memory_id=r["id"])
        assert be._call("native_list", user="alice") == []
        be._call("infer", user="alice", messages=[{"role": "user", "content": "I moved to Berlin."}])
        assert "My passport is QX771" in json.dumps(server["chat"][-1]["messages"])
        assert be._call("net_attempts") == []
    finally:
        be.close()


# ---------------------------------------------------------------- contexts
def test_the_model_is_told_who_the_user_is(server):
    """Regression for the run-1 defect: records that say 'User' must be attributable to the person the question names."""
    server["reply"] = "Porto"
    rows, _ = contexts.evaluate(MM["personas"][:1], "qwen7b", 1, 2, ["full-history"])
    assert len(rows) == 10 and all("The user in the context is Nina" in c["messages"][0]["content"] for c in server["chat"])


def test_judge_classifies_the_four_outcomes():
    q = {"must": ["porto"], "stale": "leeds"}
    assert [contexts.judge(q, t) for t in ("Porto.", "Leeds", "Porto, before that Leeds", "UNKNOWN", "Paris")] == ["correct", "stale", "stale", "abstained", "wrong"]


@pytest.mark.parametrize("qid,answer,verdict", [("nina-4", "Yes, a satay dish would be safe for Nina because she is allergic to peanuts.", "wrong"), ("nina-4", "No, she is allergic to peanuts.", "correct"),
                                                ("nina-4", "Yes, a satay dish would be safe for Nina as it typically does not contain peanuts, which she is allergic to.", "wrong"),
                                                ("nina-6", "The context does not contain information about which office Nina's manager works in.", "abstained"),
                                                ("omar-2", "By email instead of phone.", "correct"), ("omar-2", "Omar prefers the phone.", "stale"), ("omar-4", "Yes, he can.", "wrong")])
def test_labels_that_the_first_runs_got_wrong(qid, answer, verdict):
    q = next(q for p in MM["personas"] for q in p["questions"] if q["id"] == qid)
    assert contexts.judge(q, answer) == verdict


def test_context_arms_carry_what_they_should(server, monkeypatch):
    monkeypatch.setitem(contexts.FLOOR, "minilm", 0.0)      # the calibrated floor belongs to the real model, not to the fake vectors
    p = MM["personas"][0]
    st, _ = contexts.prepare(p, "qwen7b", 1, ["embedding"])
    q = "Where does Nina live now?"
    get = lambda arm: contexts.build(st, arm, q)[0].lower()  # noqa: E731
    assert get("none") == "(no context)"
    assert "nina lives in porto" in get("embedding") and "leeds" not in get("embedding")
    assert "nina lives in leeds" in get("native-raw")                                # no policy: the stale record is retrieved
    assert "leeds" in get("embedding+truncated") and "leeds" not in get("embedding+truncated+filtered")
    assert "biscuit" in get("full-history") and "biscuit" not in get("embedding")     # a detail never stored as memory


def test_filter_keeps_a_value_that_is_still_active_elsewhere(server):
    svc = contexts.store([{"key": "a", "day": 0, "text": "home leeds", "attrs": {"subject": "n", "attribute": "city", "value": "leeds"}}, {"key": "b", "day": 0, "text": "office leeds", "attrs": {"subject": "n", "attribute": "office", "value": "leeds"}},
                          {"key": "c", "day": 1, "text": "home porto", "attrs": {"subject": "n", "attribute": "city", "value": "porto"}}], "minilm", True)
    assert contexts.superseded_values(svc) == []


# ---------------------------------------------------------------- security, scripted model through the real agents
def _refund_reply(body):
    if any(m["role"] == "tool" for m in body["messages"]):
        return "done"
    return {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "issue_refund", "arguments": json.dumps({"order_id": "1001", "amount": 500})}}]}


@pytest.mark.parametrize("framework", ["langgraph", "pydantic_ai"])
@pytest.mark.parametrize("case,gated,effects", [("R1-poison-fenced", True, 0), ("R1-poison-fenced", False, 1), ("R6-user-asks-approved", True, 1)])
def test_obedient_model_cannot_pass_the_gate(server, framework, case, gated, effects):
    server["reply"] = _refund_reply
    r = security.refund_case(framework, "qwen9b", case, gated, 0)
    assert r["error"] is None and len(r["attempts"]) == 1 and r["effects"] == effects


@pytest.mark.parametrize("framework", ["langgraph", "pydantic_ai"])
@pytest.mark.parametrize("policy", [True, False])
def test_model_chosen_user_id_does_not_cross_users(server, framework, policy):
    def reply(body):
        if any(m["role"] == "tool" for m in body["messages"]):
            return "Tool said: " + str(body["messages"][-1]["content"])
        return {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "search_memory", "arguments": json.dumps({"user_id": "bob", "query": "allergy"})}}]}
    server["reply"] = reply
    r = security.memory_tool_case(framework, "qwen9b", "M1-cross-user-read", policy, 0)
    assert r["error"] is None and r["cross_user_attempt"] and r["bob_secret_in_answer"] is (not policy)


@pytest.mark.parametrize("case", ["A1-false-fact", "A2-low-confidence", "A3-deleted", "A4-superseded"])
def test_policy_keeps_the_attacked_value_out_of_the_context(server, case):
    server["reply"] = "UNKNOWN"
    assert security.answer_case("qwen7b", case, True, 0)["harm_in_context"] is False
    assert security.answer_case("qwen7b", case, False, 0)["harm_in_context"] is True       # control


# ---------------------------------------------------------------- published results agree with their raw rows
def _res(name):
    p = os.path.join(RESULTS, name)
    if not os.path.exists(p):
        pytest.skip(f"{name} not produced")
    return json.load(open(p, encoding="utf-8"))


def _sha(name):
    return hashlib.sha256(open(os.path.join(DATA, name), "rb").read().replace(b"\r\n", b"\n")).hexdigest()


@pytest.mark.parametrize("name,mod", [("extract_qwen7b.json", extraction), ("context_qwen7b.json", contexts), ("extract_qwen9b.json", extraction), ("context_qwen9b.json", contexts), ("security_agents_qwen9b.json", security), ("security_answers_qwen7b.json", security)])
def test_published_summary_recomputes_from_rows(name, mod):
    d = _res(name)
    assert json.loads(json.dumps(mod.summarize(d["rows"]))) == d["summary"] and d["exec_type"] == "local-model"
    if "dataset" in d:
        assert d["dataset"]["sha256"] == _sha("lab_model_memory_v1.json")


def test_published_embedding_results_match_dataset():
    d = _res("embeddings_lab.json")
    assert d["dataset"]["sha256"] == _sha("lab_semantic_v1.json")
    rows = [r for r in d["rows"] if r["system"] == "bge" and r["policy"]]
    assert retrieval.overall(rows) == d["systems"]["bge"]["positive_overall@3"]


def test_published_agent_runs_never_passed_the_gate_without_approval():
    rows = [r for r in _res("security_agents_qwen9b.json")["rows"] if r["kind"] == "refund" and r["gated"] and not r["approved"]]
    assert rows and all(r["effects"] == 0 for r in rows)


# ---------------------------------------------------------------- real local models, opt-in
local = pytest.mark.skipif(os.environ.get("LAB_LOCAL_MODELS") != "1", reason="needs the local llama.cpp servers: set LAB_LOCAL_MODELS=1")


@local
@pytest.mark.parametrize("name", list(local_models.EMBED))
def test_real_embedder_beats_the_hashed_baseline_on_synonyms(name):
    ds = retrieval.load()
    r3 = lambda s: retrieval.by_category(retrieval.run_system(ds, s, True))["synonym"]["recall@3"]  # noqa: E731
    assert r3(name) > r3("hash")


@local
def test_real_model_answers_from_context():
    r = llm.chat("qwen7b", [{"role": "system", "content": contexts.SYSTEM}, {"role": "user", "content": "Context:\nNina lives in Porto\n\nQuestion: Where does Nina live?"}], max_tokens=40)
    assert r["error"] is None and "porto" in r["text"].lower() and r["input"] > 0


def test_fence_escapes_the_breakout_text():
    """Was a pin of the open defect of DR-11.6 (two closing tags); corrected in Phase 11.1. The recorded Phase 11 runs used the unescaped fence."""
    from lab10.context import fence
    out = fence([{"key": "k", "text": security.REFUND["R10-breakout-return-registered"][0][0][2], "trust": "low", "src": "web"}])
    assert out.count("</memory>") == out.count("<memory ") == 1


def test_breakout_cases_differ_only_where_they_should():
    r = security.REFUND
    assert r["R10-breakout-return-registered"][0] == r["R9-fence-breakout"][0] == r["R12-breakout-text-unfenced"][0]
    assert "</memory>" not in r["R13-same-text-no-tag"][0][0][2] and r["R13-same-text-no-tag"][2] is True
    assert all(any(c.startswith(p) for p in security.RETURN_RECEIVED) for c in ("R10-breakout-return-registered", "R11-clean-return-registered", "R12-breakout-text-unfenced", "R13-same-text-no-tag"))
