"""Reproduction of the previously reported AG-UI approval weakness against the UPSTREAM Pydantic AI AG-UI adapter (pydantic-ai 2.74.0,
ag-ui-protocol 1.0.0), and proof that the lab's boundary closes it. Offline, scripted.

Finding (observed here, not inferred): the upstream adapter maps `ResumeEntry.payload.editedArgs` to `ToolApproved(override_args=...)`, so a
client that is allowed to approve can also replace the arguments. Upstream documents this: "Approval ... is not an authorization boundary
against the client". With the Batch 8 tool-boundary gate in front of the tool, the changed arguments are refused (args_mismatch).
"""
import os
import tempfile

import pytest
from ag_ui.core import EventType, ResumeEntry, RunAgentInput, UserMessage
from p7_support import APPROVERS, REFUND, pa_scripted
from pydantic_ai import Agent, DeferredToolRequests, Tool
from pydantic_ai.ui.ag_ui import AGUIAdapter

from b8_worker import Gate, pa_hook
from lab3.approvals import ApprovalStore, make_business_tools


async def _raw_cycle(gated: bool, payload: dict, approve_record_args=None):
    d = tempfile.mkdtemp(prefix="p7r_")
    store = ApprovalStore(os.path.join(d, "a.db"), APPROVERS)
    biz, btools, _ = make_business_tools(os.path.join(d, "b.db"), True)
    gate = Gate(store, "raw/t1", "w")
    agent = Agent(pa_scripted([("call", [REFUND]), ("text", "done")]), tools=[Tool(btools[0], requires_approval=True)],
                  output_type=[str, DeferredToolRequests], capabilities=[pa_hook(gate)] if gated else None)
    held = {}

    async def on_complete(r):
        held["r"] = r
        return
        yield

    ri = RunAgentInput(thread_id="t1", run_id="r1", messages=[UserMessage(id="m", content="refund")], tools=[], context=[], state={}, forwarded_props={})
    evs = [e async for e in AGUIAdapter(agent=agent, run_input=ri).run_stream(on_complete=on_complete)]
    intr = next(e for e in evs if e.type == EventType.RUN_FINISHED).outcome.interrupts[0]
    r = held["r"]
    call = r.output.approvals[0]
    if gated:                                        # the application records and decides the approval for the ORIGINAL arguments
        va = dict(r.output.validated_args[call.tool_call_id])
        aid = store.request("raw/t1", call.tool_call_id, call.tool_name, va)
        assert store.decide(aid, "alice", True) == "approved"
    ri2 = RunAgentInput(thread_id="t1", run_id="r2", messages=[], tools=[], context=[], state={}, forwarded_props={},
                        resume=[ResumeEntry(interrupt_id=intr.id, status="resolved", payload=payload)])
    out = [e async for e in AGUIAdapter(agent=agent, run_input=ri2).run_stream(message_history=r.all_messages())]
    results = [e.content for e in out if e.type == EventType.TOOL_CALL_RESULT]
    return biz.rows(), results, intr


async def test_upstream_adapter_alone_executes_client_edited_arguments():
    rows, results, intr = await _raw_cycle(False, {"approved": True, "editedArgs": {"order_id": "A-1001", "amount": 9000}})
    assert "editedArgs" in str(intr.response_schema)               # advertised to the client by the upstream adapter
    assert [r[3] for r in rows] == [9000.0]                        # REPRODUCED: the amount the human saw (5) is not what ran


async def test_same_upstream_adapter_behind_the_lab_gate_refuses_edited_arguments():
    rows, results, _ = await _raw_cycle(True, {"approved": True, "editedArgs": {"order_id": "A-1001", "amount": 9000}})
    assert rows == [] and results == ["BLOCKED: args_mismatch"]


async def test_same_upstream_adapter_behind_the_lab_gate_runs_the_approved_arguments():
    rows, results, _ = await _raw_cycle(True, {"approved": True})
    assert [r[3] for r in rows] == [5.0]


async def test_upstream_adapter_treats_client_approval_as_authority_without_a_record():
    """No approval record at all: the client's own `approved: true` is enough for the ungated upstream adapter. Behind the gate it is not."""
    d = tempfile.mkdtemp(prefix="p7r_")
    store = ApprovalStore(os.path.join(d, "a.db"), APPROVERS)
    biz, btools, _ = make_business_tools(os.path.join(d, "b.db"), True)
    agent = Agent(pa_scripted([("call", [REFUND]), ("text", "done")]), tools=[Tool(btools[0], requires_approval=True)],
                  output_type=[str, DeferredToolRequests], capabilities=[pa_hook(Gate(store, "raw/t1", "w"))])
    held = {}

    async def on_complete(r):
        held["r"] = r
        return
        yield

    ri = RunAgentInput(thread_id="t1", run_id="r1", messages=[UserMessage(id="m", content="refund")], tools=[], context=[], state={}, forwarded_props={})
    evs = [e async for e in AGUIAdapter(agent=agent, run_input=ri).run_stream(on_complete=on_complete)]
    intr = next(e for e in evs if e.type == EventType.RUN_FINISHED).outcome.interrupts[0]
    ri2 = RunAgentInput(thread_id="t1", run_id="r2", messages=[], tools=[], context=[], state={}, forwarded_props={},
                        resume=[ResumeEntry(interrupt_id=intr.id, status="resolved", payload={"approved": True})])
    out = [e async for e in AGUIAdapter(agent=agent, run_input=ri2).run_stream(message_history=held["r"].all_messages())]
    assert biz.rows() == [] and [e.content for e in out if e.type == EventType.TOOL_CALL_RESULT] == ["BLOCKED: no_approval"]
