"""Shared setup for the custom sample agents.

The LLM comes from the lab's provider config (`lab_common.config.load_model_config`):
MODEL_PROVIDER, MODEL_NAME, API_KEY and optional BASE_URL, read from `.env.<APP_ENV>`.
No new provider layer: both frameworks reach the model through its OpenAI-compatible endpoint.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_COMMON = os.path.join(_HERE, "..", "..", "phase-01", "common")
if _COMMON not in sys.path:  # direct script runs; pytest uses pyproject `pythonpath`
    sys.path.insert(0, _COMMON)

from lab_common.config import ConfigError, load_model_config  # noqa: E402

DATA_DIR = os.path.join(_HERE, "data")  # git-ignored runtime files (the learning agent's lessons)


def pydantic_ai_model():
    """Pydantic AI chat model for the configured provider."""
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    cfg = load_model_config()
    return OpenAIChatModel(cfg.model_name, provider=OpenAIProvider(base_url=cfg.base_url, api_key=cfg.api_key))


def langchain_model(temperature: float = 0):
    """LangChain chat model (used by the LangGraph agents) for the configured provider."""
    from langchain_openai import ChatOpenAI

    cfg = load_model_config()
    return ChatOpenAI(model=cfg.model_name, api_key=cfg.api_key, base_url=cfg.base_url, temperature=temperature)


def cli_main(run, default_question: str) -> None:
    """Small CLI wrapper: question from argv, clear message when no provider is configured."""
    question = " ".join(sys.argv[1:]) or default_question
    try:
        print(run(question))
    except ConfigError as e:
        sys.exit(f"No LLM provider configured: {e}")
