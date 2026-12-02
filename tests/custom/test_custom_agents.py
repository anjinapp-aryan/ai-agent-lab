"""Offline tests for the custom sample agents (scripted models: framework mechanics only, no model behavior)."""
import uuid

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

import learning_agent
import plan_execute_agent
import react_agent
import reflection_agent
from lab_common.config import model_configured


class ScriptedChatModel(BaseChatModel):
    script: list
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        kind, payload = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        if kind == "text":
            msg = AIMessage(content=payload)
        else:
            msg = AIMessage(content="", tool_calls=[
                {"name": n, "args": a, "id": uuid.uuid4().hex[:8], "type": "tool_call"} for n, a in payload])
        return ChatResult(generations=[ChatGeneration(message=msg)])


def pa_model(script, seen=None):
    """Steps: ("text", str), ("call", [(tool, args)]), ("output", dict) for structured output."""
    state = {"i": 0}

    def fn(messages, info):
        if seen is not None:
            seen.append(messages)
        kind, payload = script[min(state["i"], len(script) - 1)]
        state["i"] += 1
        if kind == "text":
            return ModelResponse(parts=[TextPart(payload)])
        if kind == "output":
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])
        return ModelResponse(parts=[ToolCallPart(n, a) for n, a in payload])

    return FunctionModel(fn)


def test_react_agent_runs_tools_then_answers():
    model = ScriptedChatModel(script=[
        ("call", [("word_count", {"text": "to be or not to be"})]),
        ("call", [("multiply", {"a": 6, "b": 7})]),
        ("text", "42"),
    ])
    graph = react_agent.build(model)
    out = graph.invoke({"messages": [("user", "q")]}, {"recursion_limit": react_agent.RECURSION_LIMIT})
    tool_results = [m.content for m in out["messages"] if m.type == "tool"]
    assert tool_results == ["6", "42.0"]
    assert out["messages"][-1].content == "42"


def test_react_agent_step_cap_stops_endless_tool_loop():
    # Observed (langgraph-prebuilt 1.1.1): the prebuilt agent tracks remaining_steps and ends with a
    # canned reply instead of raising GraphRecursionError; the last model call's tool calls are dropped.
    model = ScriptedChatModel(script=[("call", [("utc_now", {})])])  # never answers
    out = react_agent.build(model).invoke({"messages": [("user", "q")]}, {"recursion_limit": react_agent.RECURSION_LIMIT})
    assert sum(m.type == "tool" for m in out["messages"]) == react_agent.MAX_TOOL_ROUNDS
    assert out["messages"][-1].content == "Sorry, need more steps to process this request."


def test_learning_agent_saves_lesson_and_uses_it_next_run(tmp_path):
    lessons = learning_agent.Lessons(str(tmp_path / "lessons.json"))
    learning_agent.run("Answer in one sentence from now on.", pa_model([
        ("call", [("remember_lesson", {"lesson": "Answer in one sentence."})]),
        ("text", "Noted."),
    ]), lessons)
    assert lessons.load() == ["Answer in one sentence."]

    seen = []
    learning_agent.run("What is an agent?", pa_model([("text", "A loop.")], seen), lessons)
    first_request = seen[0][-1]
    assert "Answer in one sentence." in first_request.instructions


def test_learning_agent_dedupes_and_caps_lessons(tmp_path):
    lessons = learning_agent.Lessons(str(tmp_path / "lessons.json"))
    for i in range(learning_agent.MAX_LESSONS + 5):
        lessons.add(f"rule {i}")
    lessons.add("rule 30")
    stored = lessons.load()
    assert len(stored) == learning_agent.MAX_LESSONS
    assert stored[-1] == "rule 30" and stored.count("rule 30") == 1
    lessons.clear()
    assert lessons.load() == []


def test_reflection_agent_revises_until_approved():
    script = [
        ("text", "draft 1"),
        ("output", {"approved": False, "issues": ["too vague"]}),
        ("text", "draft 2"),
        ("output", {"approved": True, "issues": []}),
    ]
    result = reflection_agent.run("task", model=pa_model(script))
    assert (result.answer, result.rounds, result.approved) == ("draft 2", 2, True)


def test_reflection_agent_stops_at_round_cap():
    script = [("text", "draft"), ("output", {"approved": False, "issues": ["x"]}), ("text", "draft"),
              ("output", {"approved": False, "issues": ["x"]})]
    result = reflection_agent.run("task", model=pa_model(script), max_rounds=2)
    assert (result.rounds, result.approved, len(result.critiques)) == (2, False, 2)


def test_plan_execute_runs_each_step_with_react_executor():
    planner = pa_model([("output", {"steps": ["count words", "square it"]}), ("text", "Answer: 16")])
    executor = ScriptedChatModel(script=[
        ("call", [("word_count", {"text": "the quick brown fox"})]), ("text", "4"),
        ("call", [("multiply", {"a": 4, "b": 4})]), ("text", "16"),
    ])
    result = plan_execute_agent.run("task", planner_model=planner, executor_model=executor)
    assert result.steps == [("count words", "4"), ("square it", "16")]
    assert result.answer == "Answer: 16"


live = pytest.mark.skipif(not model_configured(), reason="no model provider configured in .env")


@pytest.mark.live
@live
def test_live_react_agent_uses_tools():
    assert "42" in react_agent.run("Multiply 6 by 7 using the tools.")
