"""Smoke test for mem0_bridge.py (stdlib only). Run with any Python:
    python phase-10/ext/mem0_smoke.py
Spawns .sim/venv-mem0 bridge on a temp data dir. Prints PASS/FAIL/INFO lines."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = ROOT / ".sim" / "venv-mem0" / "Scripts" / "python.exe"
BRIDGE = ROOT / "phase-10" / "ext" / "mem0_bridge.py"
fails = 0


def check(name, cond, extra=""):
    global fails
    fails += 0 if cond else 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def info(name, val):
    print(f"INFO {name}: {val}")


class B:
    def __init__(self, d):
        self.d = d
        self.n = 0
        self.start()

    def start(self):
        self.p = subprocess.Popen([str(PY), str(BRIDGE), "--data-dir", self.d], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.ready = json.loads(self.p.stdout.readline())

    def call(self, op, **kw):
        self.n += 1
        self.p.stdin.write(json.dumps({"id": self.n, "op": op, **kw}) + "\n")
        self.p.stdin.flush()
        r = json.loads(self.p.stdout.readline())
        assert r["id"] == self.n
        return r

    def ok(self, op, **kw):
        r = self.call(op, **kw)
        assert r["ok"], r
        return r["result"]

    def stop(self):
        self.call("close")
        self.p.wait(timeout=30)


def main():
    d = tempfile.mkdtemp(prefix="mem0smoke_")
    b = B(d)
    check("ready line", b.ready.get("ready") is True, str(b.ready["versions"]))
    A, Bn = ["t1", "alice", "pref"], ["t1", "bob", "pref"]
    b.ok("put", ns=A, key="k1", value={"text": "alice likes zebrawood furniture", "x": 1})
    b.ok("put", ns=A, key="k2", value={"text": "alice lives in pune"})
    b.ok("put", ns=Bn, key="k1", value={"text": "bob likes zebrawood furniture too"})
    check("get", b.ok("get", ns=A, key="k1") == {"text": "alice likes zebrawood furniture", "x": 1})
    check("get missing -> null", b.ok("get", ns=A, key="nope") is None)
    r = b.ok("search", ns_prefix=A, query="zebrawood furniture", k=5)
    check("search best first, A only", r and r[0]["key"] == "k1" and all(x["ns"][1] == "alice" for x in r),
          str([(x["key"], round(x["score"], 3)) for x in r]))
    r = b.ok("search", ns_prefix=["t1", "bob"], query="zebrawood furniture", k=5)
    check("isolation: bob sees only bob", len(r) == 1 and r[0]["ns"] == Bn)
    r = b.ok("search", ns_prefix=["t1"], query="zebrawood furniture", k=5)
    check("tenant prefix sees both users", {tuple(x["ns"]) for x in r} == {tuple(A), tuple(Bn)})
    r = b.ok("search", ns_prefix=["t2", "alice"], query="zebrawood", k=5)
    check("other tenant sees nothing", r == [])
    # upsert
    b.ok("put", ns=A, key="k2", value={"text": "alice lives in delhi"})
    check("upsert replaces (no duplicate)", len(b.ok("list", ns_prefix=A)) == 2
          and b.ok("get", ns=A, key="k2")["text"] == "alice lives in delhi")
    r = b.ok("search", ns_prefix=A, query="pune", k=5)
    check("old text not searchable after update", all("pune" not in x["value"]["text"] for x in r))
    # unsupported
    check("empty prefix unsupported", b.call("search", ns_prefix=[], query="x", k=1)["error"].startswith("unsupported"))
    check("bad value unsupported", b.call("put", ns=A, key="z", value={"nope": 1})["error"].startswith("unsupported"))
    check("slash in ns unsupported", b.call("put", ns=["a/b", "u"], key="z", value={"text": "t"})["error"].startswith("unsupported"))
    # delete + residue
    b.ok("put", ns=A, key="sec", value={"text": "the vault code is quokkaflambe"})
    check("residue present before delete", b.ok("residue", text="QuokkaFlambe") is True)
    check("delete returns True", b.ok("delete", ns=A, key="sec") is True)
    check("get after delete null", b.ok("get", ns=A, key="sec") is None)
    check("delete again False", b.ok("delete", ns=A, key="sec") is False)
    res = b.ok("residue", text="quokkaflambe")
    info("residue after delete (strategy doc says history db keeps text)", res)
    info("residue files", b.ok("residue_files", text="quokkaflambe"))
    # update residue
    info("residue of OLD text 'pune' after upsert", b.ok("residue_files", text="pune"))
    # ttl
    b.ok("put", ns=A, key="ttl_past", value={"text": "expired lemurplum"}, ttl_s=-86400 * 2)
    b.ok("put", ns=A, key="ttl_short", value={"text": "shortlived lemurplum"}, ttl_s=1)
    b.ok("put", ns=A, key="ttl_day", value={"text": "tomorrow lemurplum"}, ttl_s=86400 * 2)
    import time
    time.sleep(2.2)
    ks = lambda r: sorted(x["key"] for x in r)
    r = b.ok("search", ns_prefix=A, query="lemurplum", k=10)
    info("engine ttl: search keys", ks(r))
    check("engine hides date-expired item", "ttl_past" not in ks(r))
    info("engine ttl: ttl_s=1 hidden after 2.2s?", "ttl_short" not in ks(r))
    r = b.ok("search", ns_prefix=A, query="lemurplum", k=10, ttl_mode="bridge")
    check("bridge ttl_mode hides exact-second expiry", "ttl_short" not in ks(r) and "ttl_day" in ks(r), str(ks(r)))
    info("get(ttl_past) engine", b.ok("get", ns=A, key="ttl_past"))
    info("list keys A", ks(b.ok("list", ns_prefix=A)))
    # persistence across restart
    b.stop()
    b = B(d)
    check("persists across restart", b.ok("get", ns=A, key="k1")["x"] == 1)
    # delete_prefix
    check("delete_prefix user", b.ok("delete_prefix", ns_prefix=["t1", "alice"]) >= 3)
    check("alice empty, bob kept", b.ok("list", ns_prefix=A) == [] and len(b.ok("list", ns_prefix=Bn)) == 1)
    info("residue 'zebrawood' after alice delete_prefix", b.ok("residue_files", text="alice likes zebrawood"))
    info("residue bob text still present (expected True)", b.ok("residue", text="bob likes zebrawood"))
    info("net attempts", b.ok("net_attempts"))
    check("no network attempts", b.ok("net_attempts") == [])
    b.ok("reset")
    info("residue after reset 'bob likes zebrawood'", b.ok("residue_files", text="bob likes zebrawood"))
    check("reset empties", b.ok("list", ns_prefix=["t1"]) == [])
    b.stop()
    print("RESULT", "ALL PASS" if not fails else f"{fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
