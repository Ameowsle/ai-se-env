"""Single entry point to the LLM: DeepSeek via OpenRouter for the OpenAI Agents SDK."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agents import OpenAIChatCompletionsModel, set_tracing_disabled
from openai import AsyncOpenAI

from .config import get_settings


def get_model() -> OpenAIChatCompletionsModel:
    """New client per call: each agent run uses its own event loop (asyncio.run)."""
    settings = get_settings()
    if not settings.api_key:
        raise RuntimeError("OPENROUTER_API_KEY is missing in .env")
    # Tracing would upload to OpenAI and needs an OpenAI key.
    set_tracing_disabled(True)
    client = AsyncOpenAI(base_url=settings.base_url, api_key=settings.api_key)
    return OpenAIChatCompletionsModel(model=settings.model, openai_client=client)


@asynccontextmanager
async def model_session() -> AsyncIterator[OpenAIChatCompletionsModel]:
    """A model whose HTTP client lives exactly as long as one agent run. The orchestrator runs every agent in its
    own event loop (asyncio.run); a client that outlives its loop fails on the next call with
    "RuntimeError: Event loop is closed", e.g. in the automatic correction that reuses the agent."""
    model = get_model()
    try:
        yield model
    finally:
        await model._client.close()
