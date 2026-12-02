"""Reflection agent: draft an answer, critique it, revise, and stop when the critic approves.

Two Pydantic AI agents on the same model: a writer (text output) and a critic
(structured `Critique` output). The loop is plain Python with a hard round cap.

    uv run python custom/agent/reflection_agent.py "Explain tool calling to a new developer in 3 sentences."
"""
from dataclasses import dataclass, field

import custom_common
from pydantic import BaseModel, Field
from pydantic_ai import Agent

MAX_ROUNDS = 3


class Critique(BaseModel):
    approved: bool = Field(description="True if the draft fully and correctly answers the task.")
    issues: list[str] = Field(default_factory=list, description="Concrete problems to fix; empty if approved.")


@dataclass
class ReflectionResult:
    answer: str
    rounds: int
    approved: bool
    critiques: list[Critique] = field(default_factory=list)

    def __str__(self) -> str:
        status = "approved" if self.approved else f"not approved after {self.rounds} rounds"
        return f"{self.answer}\n\n[{status}; rounds={self.rounds}]"


def build(model=None) -> tuple[Agent, Agent]:
    model = model or custom_common.pydantic_ai_model()
    writer = Agent(model, instructions="You write clear, correct, concise answers. When given issues, fix all of them.")
    critic = Agent(
        model,
        output_type=Critique,
        instructions="You are a strict reviewer. Check the draft against the task for correctness, completeness "
        "and clarity. Approve only if nothing important needs fixing.",
    )
    return writer, critic


def run(task: str, model=None, max_rounds: int = MAX_ROUNDS) -> ReflectionResult:
    writer, critic = build(model)
    draft = str(writer.run_sync(task).output)
    critiques: list[Critique] = []
    for rounds in range(1, max_rounds + 1):
        review = critic.run_sync(f"Task:\n{task}\n\nDraft:\n{draft}").output
        critiques.append(review)
        if review.approved:
            return ReflectionResult(draft, rounds, True, critiques)
        if rounds == max_rounds:
            break
        fixes = "\n".join(f"- {i}" for i in review.issues) or "- Improve the draft."
        draft = str(writer.run_sync(f"Task:\n{task}\n\nYour draft:\n{draft}\n\nFix these issues:\n{fixes}").output)
    return ReflectionResult(draft, max_rounds, False, critiques)


if __name__ == "__main__":
    custom_common.cli_main(run, "Explain tool calling to a new developer in 3 sentences.")
