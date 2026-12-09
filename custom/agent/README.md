# Custom sample agents

Small agents that show common agent patterns. They are built on the lab's two frameworks, LangGraph and Pydantic AI, and add no new dependency.

All of them use the lab's provider config: `MODEL_PROVIDER`, `MODEL_NAME`, `API_KEY` and optionally `BASE_URL`, read from `.env.<APP_ENV>` (`lab_common.config`). Copy `.env.local.example` to `.env.local` and fill it in. With no provider configured, every script exits with a clear message.

| Agent | Pattern | Built on | Run |
| --- | --- | --- | --- |
| `react_agent.py` | ReAct: reason, call a tool, observe the result, repeat | LangGraph prebuilt `create_react_agent` | `uv run python custom/agent/react_agent.py "6 times the word count of 'to be or not to be'?"` |
| `learning_agent.py` | Learns from feedback: saves short lessons and follows them in later runs | Pydantic AI, dynamic instructions plus a `remember_lesson` tool | `uv run python custom/agent/learning_agent.py "From now on, answer in one sentence."`, then `--lessons` or `--forget` |
| `reflection_agent.py` | Reflection: draft, critique, revise until the critic approves (at most 3 rounds) | Two Pydantic AI agents; the critic has structured output | `uv run python custom/agent/reflection_agent.py "Explain tool calling in 3 sentences."` |
| `plan_execute_agent.py` | Plan and execute: plan the steps, run each with the ReAct agent, then write the answer | Pydantic AI planner plus `react_agent` | `uv run python custom/agent/plan_execute_agent.py "Count the words in 'the quick brown fox', square it."` |

Tools (`custom_tools.py`): the lab's calculator tools (`lab_common.tools`), plus `word_count` and `utc_now`. None of them has side effects.

## Notes

- **ReAct step cap.** `react_agent` sets `recursion_limit` explicitly, allowing 6 tool rounds; LangGraph's default is 10007. When the cap is reached, the prebuilt agent does not raise `GraphRecursionError`. It ends with the reply "Sorry, need more steps to process this request.", observed with langgraph-prebuilt 1.1.1.
- **Deprecation.** `create_react_agent` emits a deprecation warning that points to `langchain.agents.create_agent`. That needs the `langchain` package, which is not a dependency here. The prebuilt agent is kept while `langgraph<2` is pinned.
- **Learning agent.** Lessons are a JSON list in `custom/agent/data/lessons.json`. The file is git-ignored and capped at 20 entries. This is a teaching sample, not a memory store.

## Tests

```
uv run pytest tests/custom -q            # offline, with scripted models (framework mechanics only)
uv run pytest tests/custom --run-live -m live       # one real-model check; uses API quota
```
