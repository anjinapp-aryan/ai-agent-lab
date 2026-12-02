"""ReAct agent: reason, act (call a tool), observe the result, repeat until the model answers.

Reuses LangGraph's prebuilt `create_react_agent` instead of hand-writing the loop
(the hand-written version is `phase-01/langgraph-agent/lg_agent.py`).

    uv run python custom/agent/react_agent.py "How many words are in 'to be or not to be', times 7?"
"""
import custom_common
from custom_tools import TOOLS
from langgraph.prebuilt import create_react_agent

PROMPT = (
    "You are a careful assistant. Think step by step. Use the tools for every calculation, "
    "word count or time lookup; never compute those yourself. When done, give a short final answer."
)
# LangGraph's default recursion_limit is 10007, so always set one: 2 super-steps per tool round + 1.
MAX_TOOL_ROUNDS = 6
RECURSION_LIMIT = 2 * MAX_TOOL_ROUNDS + 2


def build(model=None):
    return create_react_agent(model or custom_common.langchain_model(), TOOLS, prompt=PROMPT)


def run(question: str, model=None) -> str:
    out = build(model).invoke({"messages": [("user", question)]}, {"recursion_limit": RECURSION_LIMIT})
    return out["messages"][-1].content


if __name__ == "__main__":
    custom_common.cli_main(run, "How many words are in 'to be or not to be', multiplied by 7?")
