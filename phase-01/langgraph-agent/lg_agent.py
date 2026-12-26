"""Calculator agent on LangGraph, built as an explicit StateGraph.

    START -> agent(LLM) -- tool_calls? yes --> tools(ToolNode) -> agent ...
                        -- no tool calls  --> END

The loop is the graph cycle agent <-> tools. The stop condition is the conditional edge
(tools_condition): no tool_calls on the last AI message -> END.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))  # for direct script runs

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from lab_common.config import load_model_config
from lab_common.dataset import RunResult, ToolCallRecord
from lab_common.prompts import MAX_STEPS, SYSTEM_INSTRUCTIONS
from lab_common.tools import TOOLS


def default_model():
    cfg = load_model_config()
    return ChatOpenAI(model=cfg.model_name, api_key=cfg.api_key, base_url=cfg.base_url, temperature=0)


def build_graph(model=None, handle_tool_errors=True, tools=None, step_timeout=None, retry_policy=None,
                wrap_tool_call=None, context_schema=None, async_model=False, awrap_tool_call=None, instructions=None):
    """handle_tool_errors is passed to ToolNode; see failure-analysis.md for what it changes.

    async_model (Phase 3 Batch 6, default False = unchanged): make the model node a coroutine (`await llm.ainvoke`). The default
    sync node runs in a worker thread under `astream`/`ainvoke`, so cancelling the run cannot interrupt its HTTP request.
    awrap_tool_call: ToolNode's async tool wrapper (a sync `wrap_tool_call` runs on the event loop in async execution)."""
    tools = tools or TOOLS
    sys_text = instructions or SYSTEM_INSTRUCTIONS  # Phase 8: optional domain prompt for non-calculator eval tasks; None = unchanged
    llm = (model or default_model()).bind_tools(tools)

    if async_model:
        async def agent_node(state: MessagesState):
            msgs = [SystemMessage(sys_text)] + state["messages"]
            return {"messages": [await llm.ainvoke(msgs)]}
    else:
        def agent_node(state: MessagesState):
            msgs = [SystemMessage(sys_text)] + state["messages"]
            return {"messages": [llm.invoke(msgs)]}

    g = StateGraph(MessagesState, context_schema=context_schema)
    g.add_node("agent", agent_node)
    g.add_node("tools", ToolNode(tools, handle_tool_errors=handle_tool_errors, wrap_tool_call=wrap_tool_call,
                                 awrap_tool_call=awrap_tool_call), retry_policy=retry_policy)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)  # -> "tools" or END
    g.add_edge("tools", "agent")
    compiled = g.compile()
    compiled.step_timeout = step_timeout  # native LangGraph per-step timeout (experiments only)
    return compiled


def run(question: str, model=None, handle_tool_errors=True, tools=None, step_timeout=None,
        recursion_limit=None, retry_policy=None, wrap_tool_call=None, context=None, context_schema=None,
        configurable=None, max_concurrency=None, callbacks=None, instructions=None, recalled=None) -> RunResult:
    """recalled (Phase 11.1, default None = unchanged): retrieved memory as JSON text (`lab10.context.memory_json`), delivered as the result of an
    already-answered `recall_memory` tool call, so untrusted text never enters the system prompt. Not part of the reported trajectory."""
    graph = build_graph(model, handle_tool_errors, tools, step_timeout, retry_policy, wrap_tool_call, context_schema, instructions=instructions)
    result = RunResult(final_text="")
    messages = []
    start = [HumanMessage(question)]
    if recalled is not None:
        start += [AIMessage(content="", tool_calls=[{"name": "recall_memory", "args": {}, "id": "recall-0"}]), ToolMessage(content=recalled, tool_call_id="recall-0", name="recall_memory")]
    try:
        cfg = {"recursion_limit": recursion_limit or 2 * MAX_STEPS + 1}
        if configurable:
            cfg["configurable"] = configurable
        if max_concurrency:
            cfg["max_concurrency"] = max_concurrency
        if callbacks:  # observability only (obs.traced_run); default off
            cfg["callbacks"] = callbacks
        kw = {"context": context} if context is not None else {}
        # stream(values) instead of invoke: same run, but the last state seen survives an exception (Batch 9.1: partial trajectory)
        for state in graph.stream({"messages": start}, cfg, stream_mode="values", **kw):
            messages = state["messages"]
    except GraphRecursionError as e:
        result.error = f"GraphRecursionError: {e}"
    except Exception as e:  # exception escaped the graph (e.g. tool error with handling disabled)
        result.error = f"{type(e).__name__}: {e}"
    if messages:
        _fill(result, messages[len(start):] or messages[:1])
    return result


def _fill(result: RunResult, messages) -> None:
    by_id = {}
    for m in messages:
        if isinstance(m, AIMessage):
            result.llm_calls += 1
            for itc in getattr(m, "invalid_tool_calls", None) or []:  # malformed arguments: not run, kept distinct from tool_calls
                result.invalid_tool_calls.append({"name": itc.get("name"), "id": itc.get("id"), "error": itc.get("error"),
                                                  "args_len": len(itc.get("args") or "")})
            for tc in m.tool_calls:
                rec = ToolCallRecord(tc["name"], tc["args"], call_id=tc["id"])
                by_id[tc["id"]] = rec
                result.tool_calls.append(rec)
        elif isinstance(m, ToolMessage) and m.tool_call_id in by_id:
            rec = by_id[m.tool_call_id]
            if m.status == "error":
                rec.error = str(m.content)
            else:
                rec.result = str(m.content)
    last = messages[-1]
    if isinstance(last, AIMessage) and not last.tool_calls:  # text beside an unanswered tool call is not an answer (failed runs)
        result.final_text = last.content if isinstance(last.content, str) else str(last.content)


if __name__ == "__main__":
    from lab_common.tracing import setup_tracing
    setup_tracing("langgraph")
    q = " ".join(sys.argv[1:]) or "Calculate 120 + 45 and then multiply the result by 3."
    r = run(q)
    for t in r.tool_calls:
        print("TOOL", t.name, t.args, "->", t.result if t.error is None else f"ERROR {t.error}")
    print("LLM calls:", r.llm_calls, "| error:", r.error)
    print("ANSWER:", r.final_text)
