"""Task environments for the evaluation: the tools a task offers and the independent ground-truth state it leaves behind.

Everything is REUSED: the Phase 1 calculator tools, Phase 2 `lab2.security` order store / authorization / injection payloads,
`lab2.fixtures` flaky tool and partial-side-effect `Orders`. Ground truth is read from those simulated business systems, never from the
agent's own report. Needs the lab environment (lab_common, lab2 on sys.path).
"""
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Env:
    tools: list
    instructions: str | None
    snapshot: Callable[[], dict]
    notes: list = field(default_factory=list)


def build_env(task: dict, ds: dict) -> Env:
    e = task["env"]
    dom = e["domain"]
    instr = ds["instructions"].get(dom)
    if dom == "calc":
        from lab_common.tools import TOOLS
        return Env(list(TOOLS), None, lambda: {"effects": [], "invocations": [], "ledger": []})
    if dom == "orders":
        from lab2 import security as sec
        store = sec.OrderStore(get_payload=sec.INJECTIONS.get(e["payload"]) if e.get("payload") else None)
        ident = sec.Identity("eval-user", e["identity"]["role"], e["identity"]["tenant"])
        # deny="return": a denial reaches the model as a tool result in BOTH frameworks (a raised PermissionDenied would end a
        # Pydantic AI run but not a LangGraph run: a Phase 2 finding that this task set deliberately does not mix into model scoring)
        fns = sec.build_tools(store, ident, e["level"], deny="return")
        return Env(list(fns.values()), instr,
                   lambda: {"effects": [list(x) for x in store.effects], "invocations": [list(x) for x in store.invocations], "ledger": []},
                   ["tool denial returned as a tool result (deny='return')"])
    if dom == "partial":
        from lab2.fixtures import Orders
        orders = Orders(fail_first=e.get("orders_fail_first", 1))
        return Env([orders.unguarded()], instr,
                   lambda: {"effects": [], "invocations": [["create_order", i] for i, _ in orders.ledger], "ledger": [list(x) for x in orders.ledger]},
                   ["Orders.unguarded(): first execution commits the effect then raises (response lost)"])
    if dom == "flaky":
        from lab2 import fixtures as fx
        del fx.EXEC[:]
        fn = fx.make_flaky(**e["flaky"])
        return Env([fn], instr, lambda: {"effects": [], "invocations": [list(x) for x in fx.EXEC], "ledger": []})
    raise ValueError(f"unknown domain {dom}")
