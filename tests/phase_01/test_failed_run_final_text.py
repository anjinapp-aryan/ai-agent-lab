"""A failed run keeps its partial trajectory, but text beside an unanswered tool call is not a final answer. Offline."""
import pytest
from langchain_core.messages import AIMessage
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

import lg_agent
import pa_agent
from conftest import ScriptedChatModel

PREAMBLE = "Let me check that first."


def boom() -> str:
    """Always fails."""
    raise RuntimeError("boom")


class Preamble(ScriptedChatModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        out = super()._generate(messages, stop, run_manager, **kwargs)
        message = out.generations[0].message
        assert isinstance(message, AIMessage)
        message.content = PREAMBLE
        return out


@pytest.mark.parametrize("fw", ["langgraph", "pydantic-ai"])
def test_text_attached_to_an_unanswered_tool_call_is_not_reported_as_the_final_answer(fw):
    if fw == "langgraph":
        r = lg_agent.run("q", Preamble(script=[("call", [("boom", {})])]), tools=[boom], handle_tool_errors=False)
    else:
        model = FunctionModel(lambda m, i: ModelResponse(parts=[TextPart(PREAMBLE), ToolCallPart("boom", {})]))
        r = pa_agent.run("q", model, tools=[boom])
    assert r.error == "RuntimeError: boom" and [(c.name, c.status) for c in r.tool_calls] == [("boom", "requested")]
    assert r.final_text == ""
