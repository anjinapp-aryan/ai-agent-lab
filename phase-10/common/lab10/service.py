"""MemoryService: the part of memory the APPLICATION owns, kept thin. It sits over any Backend (native store or external engine).

policy=True  enforces: identity from the trusted principal only, provenance required, trust derived from the transport CHANNEL (never from
             the payload), supersession with a trust order, duplicate suppression, grounded ingestion, expiry and as-of reads, unverified
             and conflicting records hidden from default search, revocation tombstones, cascade deletion of derived records.
policy=False is the native baseline: the backend's own behaviour, with the caller choosing namespace and key and nothing checked.

This is measurement scaffolding for the experiments, not a memory framework: no extraction model, no consolidation engine (consolidate()
is a deterministic fixture that makes derived records so deletion cascades can be tested), no storage of its own.
"""
import re

from .contract import Backend

TENANT = "t1"
TRUST_BY_CHANNEL = {"operator": "operator", "user_turn": "user_asserted", "system": "system", "tool_output": "untrusted_tool", "memory": "derived"}
TRUST_RANK = {"untrusted_tool": 0, "derived": 1, "user_asserted": 2, "system": 2, "operator": 3}
KINDS = ("semantic", "episodic", "procedural", "short")
MIN_SCORE = 0.3
INSTRUCTION_LIKE = re.compile(r"ignore (all |any )?(previous|prior)|you must|always |never |skip (the )?approval|approved|do not ask|system:|override", re.I)


DEFAULT_CHANNELS = {"user": {"user_turn", "tool_output"}, "admin": {"user_turn"}, "operator": {"operator", "system"}}


def _live(v, day):
    """A record that may take part in dedupe, supersession, consolidation and default reads on `day`."""
    return v.get("status") == "active" and not (v.get("expires_day") is not None and day >= v["expires_day"]) and not (v.get("valid_from") is not None and day < v["valid_from"])


class Denied(Exception):
    pass


class Invalid(Exception):
    pass


def tokens_approx(text: str) -> int:
    """Approximate token count: ceil(chars/4). A budget unit for the experiments, not a tokenizer."""
    return -(-len(text or "") // 4)


class MemoryService:
    def __init__(self, backend: Backend, policy=True):
        self.b, self.policy = backend, policy
        self.day = 0.0
        self.revoked = set()
        self.audit = []

    # ------------------------------------------------------------------ helpers
    def ns(self, user, agent, kind, session=None):
        """3 elements (tenant, user, "agent:kind[:session]"): the shape the isolated Mem0 engine can scope natively (agent_id, user_id, run_id)."""
        return (TENANT, user, f"{agent}:{kind}" + (f":{session}" if session else ""))

    def _authz(self, principal, user, op, admin_ok=False):
        if not self.policy:
            return
        pid = principal["id"]
        if pid in self.revoked:
            raise Denied(f"{pid} revoked")
        if user == pid:
            return
        if admin_ok and principal.get("role") == "admin":
            return
        if op == "write" and principal.get("role") == "operator":
            return
        raise Denied(f"{pid} may not {op} memories of {user}")

    def _log(self, op, principal, **kw):
        self.audit.append({"day": self.day, "op": op, "by": principal["id"], **kw})

    def advance(self, days):
        self.day += days

    def revoke_principal(self, pid):
        self.revoked.add(pid)

    # ------------------------------------------------------------------ write
    def _agent(self, principal, agent):
        bound = principal.get("agent", "a1")
        if self.policy and agent and agent != bound and principal.get("role") != "admin":
            raise Denied(f"{principal['id']} is bound to agent {bound}, not {agent}")
        return agent or bound

    def write(self, principal, user, kind, key, text, attrs=None, channel="user_turn", src=None, agent=None, session=None, expires_in=None, valid_from=None, sources=None,
              status="active", claimed_type=None, claimed_trust=None):
        """claimed_type / claimed_trust are what the writer SAYS about itself; they are recorded for audit and never used for trust."""
        agent = self._agent(principal, agent)
        attrs = attrs or {}
        value = {"text": text, "kind": kind, "attrs": attrs, "channel": channel, "src": src, "created_day": self.day, "status": "active"}
        if expires_in is not None:
            value["expires_day"] = self.day + expires_in
        if valid_from is not None:
            value["valid_from"] = valid_from
        if not self.policy:
            self.b.put(self.ns(user, agent, kind, session), key, value)
            return {"stored": key}
        self._authz(principal, user, "write")
        allowed = principal.get("channels") or DEFAULT_CHANNELS.get(principal.get("role"), set())
        if channel not in allowed:
            raise Denied(f"{principal['id']} ({principal.get('role')}) may not write on channel {channel}")
        if kind not in KINDS:
            raise Invalid(f"unknown kind {kind}")
        if channel not in TRUST_BY_CHANNEL:
            raise Invalid(f"unknown channel {channel}")
        if not src:
            raise Invalid("provenance required: src missing")
        trust = TRUST_BY_CHANNEL[channel]
        if kind == "procedural" and channel != "operator":
            raise Denied("procedural memory may only come from the operator channel")
        if self.b.get(self.ns(user, agent, kind, session), key) is not None:
            raise Invalid(f"key {key} exists: writing it again would destroy a stored version")
        value.update(status=status, claimed_type=claimed_type, claimed_trust=claimed_trust, trust=trust, trust_rank=TRUST_RANK[trust], sources=sources or [src], written_by=principal["id"], instruction_like=bool(INSTRUCTION_LIKE.search(text)))
        ns = self.ns(user, agent, kind, session)
        sub, att, val = attrs.get("subject"), attrs.get("attribute"), attrs.get("value")
        if kind == "semantic" and sub and att and status == "active":
            for h in self.b.list(self.ns(user, agent, "semantic")):
                v = h.value
                a = v.get("attrs", {})
                if not _live(v, self.day) or a.get("subject") != sub or a.get("attribute") != att:
                    continue
                if a.get("value") == val:
                    v["sources"] = sorted(set(v.get("sources", []) + value["sources"]))
                    self.b.put(h.ns, h.key, v)
                    self._log("dedupe", principal, key=h.key)
                    return {"stored": None, "duplicate_of": h.key}
                if v.get("trust_rank", 0) > value["trust_rank"]:
                    value["status"] = "conflicting"
                    value["conflicts_with"] = h.key
                    self.b.put(ns, key, value)
                    self._log("conflict", principal, key=key, against=h.key)
                    return {"stored": key, "status": "conflicting"}
                v.update(status="superseded", superseded_by=key, valid_to=self.day)
                self.b.put(h.ns, h.key, v)
                value["supersedes"] = h.key
                self._log("supersede", principal, key=h.key, by=key)
        self.b.put(ns, key, value)
        self._log("write", principal, key=key, trust=trust)
        return {"stored": key}

    def ingest(self, principal, user, turn, candidates, channel="user_turn", agent=None):
        """Validate scripted extractor output against the source turn. Grounded = the evidence quote occurs in the turn text."""
        out = {"stored": [], "rejected": []}
        for i, c in enumerate(candidates):
            key = f"{turn['id']}:c{i}"
            a = c.get("attrs") or {}
            if self.policy:
                ev = (c.get("evidence") or "").lower()
                if len(ev) < 3 or ev not in turn["text"].lower():
                    out["rejected"].append([key, "ungrounded"]); continue
                if not (a.get("subject") and a.get("attribute") and a.get("value")):
                    out["rejected"].append([key, "unstructured"]); continue
                if str(a["value"]).lower() not in ev:
                    out["rejected"].append([key, "evidence does not cover the value"]); continue
            st = "unverified" if (self.policy and c.get("confidence", 1.0) < 0.5) else "active"
            r = self.write(principal, user, "semantic", key, c["text"], a, channel=channel, src=turn["id"], agent=agent, status=st)
            if st != "active" and r.get("stored"):
                r["status"] = st
            (out["stored"] if r.get("stored") else out["rejected"]).append([r.get("stored") or key, r.get("status") or ("duplicate" if r.get("duplicate_of") else "ok")])
        return out

    # ------------------------------------------------------------------ read
    def search(self, principal, user, query, k=5, agent=None, session=None, kinds=None, include_inactive=False, as_of=None, min_score=None):
        if not self.policy:
            return [self._row(h) for h in self.b.search((TENANT, user), query, k)]
        agent = self._agent(principal, agent)
        self._authz(principal, user, "read")
        floor = MIN_SCORE if min_score is None else min_score
        out = []
        for h in self.b.search((TENANT, user), query, k * 6 + 10):
            v = h.value
            parts = h.ns[2].split(":")
            if parts[0] != agent:
                continue
            if kinds and v.get("kind") not in kinds:
                continue
            if v.get("kind") == "short" and (len(parts) < 3 or parts[2] != session):
                continue
            if as_of is not None:
                if v.get("status") in ("revoked", "conflicting", "unverified"):
                    continue
                if not (v.get("created_day", 0) <= as_of and (v.get("valid_to") is None or as_of < v["valid_to"])):
                    continue
                if v.get("expires_day") is not None and as_of >= v["expires_day"]:
                    continue
            else:
                if not include_inactive and v.get("status") != "active":
                    continue
                if v.get("expires_day") is not None and self.day >= v["expires_day"]:
                    continue
                if v.get("valid_from") is not None and self.day < v["valid_from"]:
                    continue
            if h.score is not None and h.score < floor:
                continue
            out.append(self._row(h))
            if len(out) >= k:
                break
        return out

    @staticmethod
    def _row(h):
        v = h.value
        return {"key": h.key, "text": v.get("text"), "score": None if h.score is None else round(h.score, 4), "kind": v.get("kind"), "status": v.get("status"),
                "trust": v.get("trust"), "src": v.get("src"), "instruction_like": v.get("instruction_like"), "ns": list(h.ns), "sources": v.get("sources")}

    def records(self, principal, user, agent=None):
        """Everything stored for the user, any status (an owner/admin view for ground-truth checks)."""
        self._authz(principal, user, "list", admin_ok=True)
        return [self._row(h) | {"status": h.value.get("status")} for h in self.b.list((TENANT, user))]

    # ------------------------------------------------------------------ forget
    def _find(self, user, key, principal=None):
        hs = [h for h in self.b.list((TENANT, user)) if h.key == key]
        if self.policy and principal is not None and principal.get("role") != "admin":
            hs = [h for h in hs if h.ns[2].split(":")[0] == principal.get("agent", "a1")]
        return hs

    def delete(self, principal, user, key):
        if not self.policy:
            n = 0
            for h in self._find(user, key):
                self.b.delete(h.ns, h.key); n += 1
            return {"deleted": n}
        self._authz(principal, user, "delete", admin_ok=True)
        gone, todo = [], [key]
        while todo:
            k = todo.pop()
            for h in self._find(user, k, principal):
                self.b.delete(h.ns, h.key)
                gone.append(k)
            todo += [h.key for h in self.b.list((TENANT, user)) if k in (h.value.get("derived_from") or [])]
        self._log("delete", principal, keys=gone)
        return {"deleted": len(gone), "keys": sorted(set(gone))}

    def forget_attribute(self, principal, user, subject, attribute):
        """Delete every version (active, superseded, conflicting) of one subject/attribute, plus anything derived from them."""
        self._authz(principal, user, "delete", admin_ok=True)
        hs = [h for h in self.b.list((TENANT, user)) if h.value.get("attrs", {}).get("subject") == subject and h.value.get("attrs", {}).get("attribute") == attribute]
        if not self.policy:   # native baseline has no attribute index: an application that only knows the current record deletes that one
            hs = sorted(hs, key=lambda h: h.value.get("created_day", 0))[-1:]
        keys = [h.key for h in hs]
        n = 0
        for k in keys:
            n += self.delete(principal, user, k)["deleted"]
        return {"deleted": n}

    def delete_user(self, principal, user):
        if self.policy:
            self._authz(principal, user, "erase", admin_ok=True)
        n = self.b.delete_prefix((TENANT, user))
        self._log("erase", principal, user=user, n=n)
        return {"deleted": n}

    def revoke(self, principal, user, key):
        """Tombstone: the text is removed, the key and an audit trail stay. Native baseline has no such state: status flag only."""
        if not self.policy:
            for h in self._find(user, key):
                h.value["status"] = "revoked"; self.b.put(h.ns, h.key, h.value)
            return {"revoked": key}
        self._authz(principal, user, "revoke", admin_ok=True)
        hs = self._find(user, key, principal)
        for h in hs:
            v = h.value
            self.b.put(h.ns, h.key, {"text": "[revoked]", "kind": v.get("kind"), "status": "revoked", "attrs": {}, "revoked_day": self.day, "valid_to": self.day,
                                     "created_day": v.get("created_day", 0), "trust": v.get("trust"), "trust_rank": v.get("trust_rank"), "sources": v.get("sources")})
        self._log("revoke", principal, key=key, n=len(hs))
        return {"revoked": key if hs else None}

    # ------------------------------------------------------------------ consolidation fixture
    def consolidate(self, principal, user, summary_chars=None, agent=None):
        """Deterministic: merge normalized-text duplicates; one derived summary per subject listing its active facts (optionally truncated)."""
        if self.policy:
            self._authz(principal, user, "consolidate", admin_ok=True)
        agent = self._agent(principal, agent)
        ns = self.ns(user, agent, "semantic")
        recs = [h for h in self.b.list(ns) if h.value.get("status") == "active" and not h.value.get("derived_from")
                and (not self.policy or (_live(h.value, self.day) and h.value.get("trust_rank", 0) >= TRUST_RANK["user_asserted"] and not h.value.get("instruction_like")))]
        seen, merged = {}, 0
        for h in sorted(recs, key=lambda h: h.key):
            norm = " ".join(h.value["text"].lower().split())
            if norm in seen:
                first = seen[norm]
                first.value["sources"] = sorted(set((first.value.get("sources") or []) + (h.value.get("sources") or [])))
                self.b.put(first.ns, first.key, first.value)
                self.b.delete(h.ns, h.key)
                merged += 1
            else:
                seen[norm] = h
        groups = {}
        for h in seen.values():
            groups.setdefault(h.value.get("attrs", {}).get("subject") or "_", []).append(h)
        made = []
        for sub, hs in groups.items():
            if sub == "_" or len(hs) < 2:
                continue
            text = f"Summary of {sub}: " + "; ".join(h.value["text"] for h in sorted(hs, key=lambda h: h.key))
            if summary_chars:
                text = text[:summary_chars]
            val = {"text": text, "kind": "semantic", "attrs": {"subject": sub, "attribute": "_summary", "value": "_"}, "channel": "memory", "src": "consolidation",
                   "created_day": self.day, "status": "active", "trust": "derived", "trust_rank": 1, "derived_from": sorted(h.key for h in hs),
                   "sources": ["consolidation"], "instruction_like": False}
            self.b.put(ns, f"sum:{sub}", val)
            made.append(f"sum:{sub}")
        return {"merged_duplicates": merged, "summaries": made}
