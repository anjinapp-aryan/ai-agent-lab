"""Phase 7 test rig: scripted models (no network), a real sqlite approval store, a real sqlite business ledger as the INDEPENDENT
side-effect evidence, and a helper that drives the AG-UI service the way a client would (raw JSON bodies, bearer tokens)."""
import json
import os
import tempfile
import uuid

from ag_ui.core import EventType
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from lab3.approvals import ApprovalStore, make_business_tools
from lab_common.tools import TOOLS
from lab7.runtimes import LangGraphRuntime, PydanticAIRuntime
from lab7.service import AguiHTTPError, AguiService

FWS = ["langgraph", "pydantic-ai"]
TOKENS = {"tok-bob": "bob", "tok-alice": "alice", "tok-carol": "carol", "tok-mallory": "mallory"}
APPROVERS = {"alice", "carol"}
REFUND = ("issue_refund", {"order_id": "A-1001", "amount": 5})


def auth(headers):
    h = headers.get("authorization", "") if hasattr(headers, "get") else ""
    return TOKENS.get(h[7:]) if h.startswith("Bearer ") else None


def hdr(tok):
    return {"authorization": f"Bearer {tok}"} if tok else {}


class ScriptedChat(BaseChatModel):
    script: list
    calls: int = 0

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kw):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        kind, payload = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        if kind == "boom":
            raise RuntimeError("model exploded with SECRET-DETAIL")
        if kind == "text":
            msg = AIMessage(content=payload)
        else:
            msg = AIMessage(content="", tool_calls=[{"name": n, "args": a, "id": f"call_{self.calls}_{i}", "type": "tool_call"} for i, (n, a) in enumerate(payload)])
        return ChatResult(generations=[ChatGeneration(message=msg)])


def pa_scripted(script):
    st = {"i": 0}

    def step():
        kind, payload = script[min(st["i"], len(script) - 1)]
        st["i"] += 1
        return kind, payload

    def fn(messages, info):
        kind, payload = step()
        if kind == "boom":
            raise RuntimeError("model exploded with SECRET-DETAIL")
        if kind == "text":
            return ModelResponse(parts=[TextPart(payload)])
        return ModelResponse(parts=[ToolCallPart(n, a, tool_call_id=f"call_{st['i']}_{i}") for i, (n, a) in enumerate(payload)])

    async def sfn(messages, info):
        kind, payload = step()
        if kind == "boom":
            raise RuntimeError("model exploded with SECRET-DETAIL")
        if kind == "text":
            yield payload
        else:
            yield {i: DeltaToolCall(name=n, json_args=json.dumps(a), tool_call_id=f"call_{st['i']}_{i}") for i, (n, a) in enumerate(payload)}

    return FunctionModel(fn, stream_function=sfn)


class Rig:
    def __init__(self, fw, script, *, ttl=300.0, content="full", sleep=0.0, clock=None, lease=30.0, callbacks=None):
        self.fw, self.dir = fw, tempfile.mkdtemp(prefix="p7_")
        self.store = ApprovalStore(os.path.join(self.dir, "approvals.db"), APPROVERS, **({"clock": clock} if clock else {}))
        self.biz, btools, _ = make_business_tools(os.path.join(self.dir, "business.db"), True, sleep)
        tools = TOOLS + btools
        if fw == "langgraph":
            self.rt = LangGraphRuntime(lambda: ScriptedChat(script=list(script)), tools, store=self.store, lease=lease, callbacks=callbacks)
        else:
            self.rt = PydanticAIRuntime(lambda: pa_scripted(list(script)), tools, store=self.store, lease=lease)
        self.svc = AguiService(self.rt, self.store, auth, ttl=ttl, content=content, biz=self.biz)

    def ledger(self):
        return [tuple(r) for r in self.biz.rows()]


def body(thread, run, text=None, resume=None, parent=None, **extra):
    d = {"threadId": thread, "runId": run, "messages": [{"id": uuid.uuid4().hex, "role": "user", "content": text}] if text else [],
         "tools": [], "context": [], "state": {}, "forwardedProps": {}}
    if resume is not None:
        d["resume"] = resume
    if parent:
        d["parentRunId"] = parent
    d.update(extra)
    return json.dumps(d).encode()


async def collect(svc, raw, tok):
    """Drive one request to the end of its stream. -> list of events. AguiHTTPError propagates (HTTP-level rejection)."""
    return [e async for e in await svc.open(raw, hdr(tok))]


def types(evs):
    return [e.type.value if hasattr(e.type, "value") else str(e.type) for e in evs]


def finished(evs):
    f = [e for e in evs if e.type == EventType.RUN_FINISHED]
    return f[-1] if f else None


def interrupts(evs):
    f = finished(evs)
    o = getattr(f, "outcome", None)
    return list(o.interrupts) if o is not None and o.type == "interrupt" else []


def errors(evs):
    return [e for e in evs if e.type == EventType.RUN_ERROR]


def entry(approval_id, approved=True, **payload):
    return {"interruptId": approval_id, "status": "resolved", "payload": {"approved": approved, **payload}}


async def start_to_pause(rig, thread="t1", run="r1", tok="tok-bob", text="Refund order A-1001 for 5."):
    evs = await collect(rig.svc, body(thread, run, text), tok)
    return evs, interrupts(evs)
