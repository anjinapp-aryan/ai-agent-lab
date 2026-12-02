"""Plan-and-execute agent: a planner splits the task into steps, a ReAct executor runs each step,
and a final call writes the answer from the step results.

Composes the other samples: the planner is a Pydantic AI agent with structured `Plan` output,
the executor is `react_agent` (LangGraph prebuilt ReAct with tools).

    uv run python custom/agent/plan_execute_agent.py "Count the words in 'the quick brown fox', square it, and tell me the UTC time."
"""
from dataclasses import dataclass, field

import custom_common
import react_agent
from pydantic import BaseModel, Field
from pydantic_ai import Agent

MAX_STEPS = 5


class Plan(BaseModel):
    steps: list[str] = Field(description="Ordered, self-contained steps. Each step must be doable on its own.")


@dataclass
class PlanResult:
    answer: str
    steps: list[tuple[str, str]] = field(default_factory=list)  # (step, result)

    def __str__(self) -> str:
        done = "\n".join(f"{i}. {s}\n   -> {r}" for i, (s, r) in enumerate(self.steps, 1))
        return f"Plan:\n{done}\n\nAnswer: {self.answer}"


def run(task: str, planner_model=None, executor_model=None) -> PlanResult:
    planner_model = planner_model or custom_common.pydantic_ai_model()
    planner = Agent(
        planner_model,
        output_type=Plan,
        instructions=f"Break the task into at most {MAX_STEPS} short steps. Available tools: arithmetic "
        "(add, subtract, multiply, divide), word_count, utc_now. Do not solve the steps.",
    )
    plan = planner.run_sync(task).output
    results: list[tuple[str, str]] = []
    for step in plan.steps[:MAX_STEPS]:
        context = "\n".join(f"- {s}: {r}" for s, r in results) or "(none yet)"
        result = react_agent.run(f"Earlier results:\n{context}\n\nDo this step: {step}", model=executor_model)
        results.append((step, result))
    summary = "\n".join(f"- {s}: {r}" for s, r in results)
    writer = Agent(planner_model, instructions="Answer the task using only the step results given. Be brief.")
    answer = str(writer.run_sync(f"Task: {task}\n\nStep results:\n{summary}").output)
    return PlanResult(answer, results)


if __name__ == "__main__":
    custom_common.cli_main(run, "Count the words in 'the quick brown fox', square that number, and tell me the UTC time.")
