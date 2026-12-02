"""Learning agent: improves across runs by keeping short lessons from user feedback.

- Before each run, saved lessons are added to the instructions (Pydantic AI dynamic instructions).
- The model can save a new lesson with the `remember_lesson` tool when the user corrects it
  or states a preference.
- Lessons are a plain JSON list in `custom/agent/data/lessons.json` (git-ignored). This is a
  learning sample, not a memory store: no embeddings, no search, capped at MAX_LESSONS.

    uv run python custom/agent/learning_agent.py "From now on, answer in one sentence."
    uv run python custom/agent/learning_agent.py "What is a ReAct agent?"
    uv run python custom/agent/learning_agent.py --lessons     # list what it has learned
    uv run python custom/agent/learning_agent.py --forget      # delete all lessons
"""
import json
import os
import sys

import custom_common
from pydantic_ai import Agent, RunContext, UsageLimits

DEFAULT_LESSONS_FILE = os.path.join(custom_common.DATA_DIR, "lessons.json")
MAX_LESSONS = 20

BASE_INSTRUCTIONS = (
    "You are a helpful assistant that learns from feedback. "
    "When the user corrects you or states a lasting preference, call remember_lesson once with a short, "
    "general rule (one sentence). Do not save one-off facts or anything secret. Follow every saved lesson."
)


class Lessons:
    def __init__(self, path: str = DEFAULT_LESSONS_FILE):
        self.path = path

    def load(self) -> list[str]:
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return []

    def add(self, lesson: str) -> list[str]:
        lessons = [x for x in self.load() if x != lesson] + [lesson]
        lessons = lessons[-MAX_LESSONS:]
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(lessons, f, indent=2)
        return lessons

    def clear(self) -> None:
        if os.path.exists(self.path):
            os.remove(self.path)


def build(model=None) -> Agent:
    agent = Agent(model or custom_common.pydantic_ai_model(), deps_type=Lessons, instructions=BASE_INSTRUCTIONS)

    @agent.instructions
    def saved_lessons(ctx: RunContext[Lessons]) -> str:
        lessons = ctx.deps.load()
        return "Lessons learned so far:\n" + "\n".join(f"- {x}" for x in lessons) if lessons else ""

    @agent.tool
    def remember_lesson(ctx: RunContext[Lessons], lesson: str) -> str:
        """Save a short, general rule learned from the user's feedback, for future conversations."""
        lesson = " ".join(lesson.split())[:300]
        if not lesson:
            return "Empty lesson; nothing saved."
        ctx.deps.add(lesson)
        return f"Saved lesson: {lesson}"

    return agent


def run(question: str, model=None, lessons: Lessons | None = None) -> str:
    out = build(model).run_sync(question, deps=lessons or Lessons(), usage_limits=UsageLimits(request_limit=6))
    return str(out.output)


if __name__ == "__main__":
    if sys.argv[1:] == ["--lessons"]:
        print("\n".join(Lessons().load()) or "(no lessons yet)")
    elif sys.argv[1:] == ["--forget"]:
        Lessons().clear()
        print("Lessons deleted.")
    else:
        custom_common.cli_main(run, "From now on, answer in one short sentence. What is an AI agent?")
