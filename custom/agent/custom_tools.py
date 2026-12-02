"""Small, side-effect-free tools for the custom agents.

Plain typed functions: LangGraph and Pydantic AI both wrap them natively, and the docstring
is the tool description. The calculator tools are reused from `lab_common.tools`.
"""
from datetime import datetime, timezone

import custom_common  # noqa: F401  (puts lab_common on sys.path)
from lab_common.tools import TOOLS as CALCULATOR_TOOLS


def word_count(text: str) -> int:
    """Count the words in a piece of text."""
    return len(text.split())


def utc_now() -> str:
    """Return the current date and time in UTC, ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


TOOLS = [*CALCULATOR_TOOLS, word_count, utc_now]
