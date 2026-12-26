"""Framework runtimes: the only framework-specific code. Each one keeps native execution and yields official AG-UI content events.

They own NO authorization. The gate is the Phase 11.1 `ActionGate` (over the unmodified Batch 8 store, `Gate`, `lg_hook`, `pa_hook` and `decision_for`), and
every action tool is wrapped in `protect`, so its body refuses to run without a live claim. Tools are split once, here: `SAFE_TOOLS` and the names in `reads`
need no approval, every other registered tool is an action, and a name that is not registered is refused without asking anyone. The service owns RUN_STARTED / RUN_FINISHED / RUN_ERROR and the interrupt.
"""
import asyncio
import contextlib
import contextvars
import functools
import json
import threading
import uuid

import lg_agent
import pa_agent
from ag_ui.core import (RunAgentInput, RunErrorEvent, RunFinishedEvent, RunStartedEvent, TextMessageContentEvent, TextMessageEndEvent,
                        TextMessageStartEvent, ToolCallArgsEvent, ToolCallEndEvent, ToolCallResultEvent, ToolCallStartEvent, UserMessage)
from b8_worker import decision_for
from lab10.context import data_json
from lab11_1.boundary import ActionGate, AgentIdentity, agent_kwargs
from lab3.approvals import SAFE_TOOLS
from lab_common.dataset import RunResult
from lab_common.prompts import MAX_STEPS, SYSTEM_INSTRUCTIONS
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, Tool, ToolApproved, ToolDenied, capture_run_messages
from pydantic_ai.ui.ag_ui import AGUIAdapter

from . import events as E


class RunGate(ActionGate):
    """Tells the service that a claim was taken or a call ended, so that `executing` is visible while the tool runs. Decides nothing."""
    notify = None

    def _tell(self):
        if self.notify:
            with contextlib.suppress(Exception):       # a lost progress event must not change what the tool does
                self.notify()

    def before(self, name, call_id, args):
        try:
            return super().before(name, call_id, args)
        finally:
            self._tell()

    def after(self, claim, text):
        try:
            super().after(claim, text)
        finally:
            self._tell()


def untrusted(tool):
    """A read tool whose text comes from outside (a web page, a record, another agent). Its result reaches the model as encoded data, so it cannot imitate
    messages or control tokens. The model may still believe it: the gate, not this wrapper, protects the actions."""
    @functools.wraps(tool)
    def read(*a, **kw):
        try:
            out = tool(*a, **kw)
        except Exception as e:  # noqa: BLE001  the error text is as untrusted as the result
            raise RuntimeError(f"{tool.__name__} failed: {type(e).__name__}") from None
        return data_json("tool_output", [{"tool": tool.__name__, "text": str(out)}])
    return read


class _Tools:
    def _split(self, tools, reads, agent_id):
        self.agent_id = agent_id or self.framework
        names = {t.__name__ for t in tools}
        self.tools, self.reads = tools, frozenset(names & (SAFE_TOOLS | set(reads)))
        self.actions = names - self.reads

    def _gate(self, th):
        """-> (gate, the tools to register). The worker name is unique, so two services on one approval store never pass for each other."""
        ident = AgentIdentity(self.agent_id, th.execution_id.split("/", 1)[1], self.actions, self.reads)
        gate = RunGate(self.store, ident, f"{self.worker}:{uuid.uuid4().hex}", lease=self.lease)
        return gate, [gate.protect(t) if t.__name__ in self.actions else t if t.__name__ in SAFE_TOOLS else untrusted(t) for t in self.tools]


def _lifecycle(ev) -> bool:
    return isinstance(ev, (RunStartedEvent, RunFinishedEvent, RunErrorEvent))


class LangGraphRuntime(_Tools):
    """Wraps the lab's StateGraph (lg_agent.build_graph) UNCHANGED. Pause = `interrupt_before=["tools"]` (Batch 8 mechanism); the
    runtime pauses only when a non-SAFE tool is pending. Events are translated from native `stream_mode="updates"` (message granularity)."""
    framework = "langgraph"

    def __init__(self, model_factory, tools, *, store, worker="agui", lease=30.0, recursion_limit=None, callbacks=None, reads=(), agent_id=None):
        self.model_factory, self.store = model_factory, store
        self._split(tools, reads, agent_id)
        self.worker, self.lease = worker, lease
        self.recursion_limit = recursion_limit or 2 * MAX_STEPS + 1
        self.callbacks = callbacks

    def _held(self, th):
        if th.held is None:
            th.gate, tools = self._gate(th)
            g = lg_agent.build_graph(self.model_factory(), tools=tools, **agent_kwargs("langgraph", th.gate))
            g.checkpointer = InMemorySaver()
            th.held = {"graph": g, "cfg": {"recursion_limit": self.recursion_limit, "configurable": {"thread_id": th.execution_id},
                                           **({"callbacks": self.callbacks()} if self.callbacks else {})}}
        return th.held["graph"], th.held["cfg"]

    @staticmethod
    def _pending(graph, cfg):
        st = graph.get_state(cfg)
        last = st.values["messages"][-1] if st.values else None
        return [(c["name"], c["args"], c["id"]) for c in (getattr(last, "tool_calls", None) or [])] if st.next else []

    async def run(self, ctx):
        th = ctx.thread
        graph, cfg = self._held(th)
        th.gate.notify = ctx.notify
        if ctx.kind == "resume":                 # re-read the call from FRAMEWORK state and cross-check it with the approval RECORD
            pend = [c for c in self._pending(graph, cfg) if c[0] in self.actions]
            for name, args, cid in pend:
                d = decision_for(self.store, th.execution_id, name, args, cid)
                if d != ("allow" if ctx.decisions.get(cid) == "allow" else "deny"):
                    raise RuntimeError("held: approval record does not match the framework's pending call")
        inp = {"messages": [HumanMessage(ctx.user_text)]} if ctx.kind == "start" else None
        h = th.held
        h["rounds"] = 0 if ctx.kind == "start" else h.get("rounds", 0)
        while True:
            async with contextlib.aclosing(self._stream(graph, cfg, inp, ctx)) as chunks:
                async for chunk in chunks:
                    for ev in self._translate(chunk):
                        yield ev
            inp = None
            pend = self._pending(graph, cfg)
            if not pend:
                return
            if not any(n in self.actions for n, _, _ in pend):
                h["rounds"] += 1           # each pause re-enters graph.stream, which resets LangGraph's own recursion budget: count here
                if h["rounds"] >= MAX_STEPS:
                    raise RuntimeError("iteration limit")
                continue                          # nothing to approve: run the reads; the gate refuses unknown names
            ctx.pending_out = [c for c in pend if c[0] in self.actions]      # reads in the same batch need no approval record
            return

    async def _stream(self, graph, cfg, inp, ctx):
        """Sync LangGraph stream in a worker thread. Cancelling stops the WAITING and the stream at the next super-step boundary;
        the step already running (a model call, a tool body) finishes: a cancel is not an undo."""
        loop, q, stop = asyncio.get_running_loop(), asyncio.Queue(), threading.Event()

        def pump():
            try:
                for chunk in graph.stream(inp, cfg, stream_mode="updates", interrupt_before=["tools"]):
                    loop.call_soon_threadsafe(q.put_nowait, ("chunk", chunk))
                    if stop.is_set() or ctx.stop.is_set():
                        break
                loop.call_soon_threadsafe(q.put_nowait, ("done", None))
            except BaseException as e:  # noqa: BLE001
                loop.call_soon_threadsafe(q.put_nowait, ("error", e))

        fut = loop.run_in_executor(None, contextvars.copy_context().run, pump)
        try:
            while True:
                kind, x = await q.get()
                if kind == "chunk":
                    yield x
                elif kind == "error":
                    raise x
                else:
                    return
        finally:
            stop.set()               # this stream only: the pump may still be finishing its last put when we get here

    @staticmethod
    def _translate(chunk):
        for node, upd in chunk.items():
            for m in (upd or {}).get("messages", []) if isinstance(upd, dict) else []:
                if isinstance(m, AIMessage):
                    mid = m.id or E.new_id()
                    text = m.content if isinstance(m.content, str) else str(m.content or "")
                    if text:
                        yield TextMessageStartEvent(message_id=mid, role="assistant")
                        yield TextMessageContentEvent(message_id=mid, delta=text)
                        yield TextMessageEndEvent(message_id=mid)
                    for tc in m.tool_calls:
                        yield ToolCallStartEvent(tool_call_id=tc["id"], tool_call_name=tc["name"], parent_message_id=mid if text else None)
                        yield ToolCallArgsEvent(tool_call_id=tc["id"], delta=json.dumps(tc["args"]))
                        yield ToolCallEndEvent(tool_call_id=tc["id"])
                elif isinstance(m, ToolMessage):
                    yield ToolCallResultEvent(message_id=m.id or E.new_id(), tool_call_id=m.tool_call_id, content=str(m.content), role="tool")

    def evidence(self, th) -> RunResult:
        graph, cfg = self._held(th)
        r = RunResult(final_text="")
        msgs = graph.get_state(cfg).values.get("messages") or []
        if msgs:
            lg_agent._fill(r, msgs)
        return r


class PydanticAIRuntime(_Tools):
    """Official `pydantic_ai.ui.ag_ui.AGUIAdapter` with a SERVER-BUILT RunAgentInput (the client's messages never reach it), the
    server-held message history and server-built DeferredToolResults. Client `resume`/`editedArgs` are never passed to the adapter."""
    framework = "pydantic-ai"

    def __init__(self, model_factory, tools, *, store, worker="agui", lease=30.0, retries=1, request_limit=None, reads=(), agent_id=None):
        self.model_factory, self.store = model_factory, store
        self._split(tools, reads, agent_id)
        self.worker, self.lease, self.retries = worker, lease, retries
        from pydantic_ai import UsageLimits
        self.limits = UsageLimits(request_limit=request_limit or MAX_STEPS)

    def _held(self, th):
        if th.held is None:
            th.gate, tools = self._gate(th)
            tools = [Tool(t, requires_approval=t.__name__ in self.actions) for t in tools]
            agent = Agent(self.model_factory(), instructions=SYSTEM_INSTRUCTIONS, tools=tools, retries=self.retries,
                          output_type=[str, DeferredToolRequests], **agent_kwargs("pydantic-ai", th.gate))
            th.held = {"agent": agent, "history": [], "partial": None, "validated": {}}
        return th.held

    async def run(self, ctx):
        th = ctx.thread
        h = self._held(th)
        th.gate.notify = ctx.notify
        if ctx.kind == "start":
            ri = RunAgentInput(thread_id=th.thread_id, run_id=ctx.run_id, messages=[UserMessage(id=E.new_id(), content=ctx.user_text)],
                               tools=[], context=[], state={}, forwarded_props={})
            results = None
        else:
            pend = [(n, h["validated"].get(c) or a, c) for n, a, c in self._pending(h["history"])]
            res = {}
            for name, args, cid in pend:
                if name not in self.actions:
                    continue
                d = decision_for(self.store, th.execution_id, name, args, cid)
                if d != ("allow" if ctx.decisions.get(cid) == "allow" else "deny"):
                    raise RuntimeError("held: approval record does not match the framework's pending call")
                res[cid] = ToolApproved() if d == "allow" else ToolDenied("Denied by approver")   # NO override_args, ever
            ri = RunAgentInput(thread_id=th.thread_id, run_id=ctx.run_id, messages=[], tools=[], context=[], state={}, forwarded_props={})
            results = DeferredToolResults(approvals=res)
        done = {}

        async def on_complete(result):
            done["r"] = result
            return
            yield  # pragma: no cover

        adapter = AGUIAdapter(agent=h["agent"], run_input=ri)
        with capture_run_messages() as captured:
            try:
                async with contextlib.aclosing(adapter.run_stream(message_history=list(h["history"]), deferred_tool_results=results, usage_limits=self.limits,
                                                                  on_complete=on_complete)) as evs:
                    async for ev in evs:
                        if isinstance(ev, RunErrorEvent):
                            raise RuntimeError("framework run failed")        # the adapter's message is not forwarded
                        if not _lifecycle(ev):
                            yield ev
            finally:
                h["partial"] = list(captured)
        r = done.get("r")
        if r is not None:
            h["history"] = list(r.all_messages())
            if isinstance(r.output, DeferredToolRequests):
                # bind the arguments the tool will RECEIVE (validated: 5 -> 5.0), which is what the gate digests, not the model's raw JSON
                va = r.output.validated_args
                h["validated"] = {k: dict(v) for k, v in va.items() if isinstance(v, dict)}
                ctx.pending_out = [(p.tool_name, dict(va.get(p.tool_call_id) or p.args_as_dict()), p.tool_call_id) for p in r.output.approvals]

    @staticmethod
    def _pending(hist):
        from b8_worker import pa_pending_from_history
        return pa_pending_from_history(hist)

    def evidence(self, th) -> RunResult:
        h = self._held(th)
        r = RunResult(final_text="")
        msgs = h["history"] if h["history"] else (h["partial"] or [])
        if len(h["partial"] or []) > len(h["history"]):
            msgs = h["partial"]
        if msgs:
            pa_agent._fill(r, msgs)
            if h["history"] and msgs is h["history"]:
                from pydantic_ai.messages import ModelResponse, TextPart
                last = msgs[-1]
                if isinstance(last, ModelResponse):
                    r.final_text = "".join(p.content for p in last.parts if isinstance(p, TextPart))
        return r
