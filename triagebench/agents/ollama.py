"""Ollama (local LLM) agent backend.

Ollama exposes an OpenAI-compatible endpoint, so this backend reuses the ``openai``
client pointed at the local server — **no API key required**. This makes it the
natural keyless *fallback* for running TriageBench against a real model when no
Anthropic/OpenAI key is available.

Usage::

    # start the server and pull a model first:
    #   ollama serve &
    #   ollama pull llama3.2:1b
    from triagebench.agents import get_agent
    agent = get_agent("ollama:llama3.2:1b")

The server location defaults to ``http://localhost:11434`` and can be overridden
with the ``OLLAMA_HOST`` environment variable.
"""

from __future__ import annotations

import os

from .openai import OpenAIAgent


class OllamaAgent(OpenAIAgent):
    """Talks to a local Ollama server via its OpenAI-compatible API."""

    provider = "ollama"

    def _get_client(self):
        if self._client is None:
            try:
                import openai
            except ImportError as exc:  # pragma: no cover
                raise ImportError(
                    "The Ollama backend reuses the 'openai' client. Install it with:\n"
                    "  pip install 'triage-reasoning-bench[openai]'"
                ) from exc
            host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
            base_url = host if host.endswith("/v1") else host + "/v1"
            # api_key is required by the SDK but ignored by Ollama.
            self._client = openai.OpenAI(base_url=base_url, api_key="ollama")
        return self._client


__all__ = ["OllamaAgent"]
