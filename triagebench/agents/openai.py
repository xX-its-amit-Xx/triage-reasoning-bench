"""OpenAI (GPT) agent backend.

Requires the optional ``openai`` extra and an ``OPENAI_API_KEY``. Uses the
Chat Completions API with JSON-object response formatting where supported.
"""

from __future__ import annotations

import os

from .base import AgentConfig, LLMAgent


class OpenAIAgent(LLMAgent):
    provider = "openai"

    def __init__(self, config: AgentConfig | None = None, **kwargs) -> None:
        super().__init__(config, **kwargs)
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import openai
            except ImportError as exc:  # pragma: no cover
                raise ImportError(
                    "The OpenAI backend needs the 'openai' package. "
                    "Install it with:  pip install 'triage-reasoning-bench[openai]'"
                ) from exc
            if not os.environ.get("OPENAI_API_KEY"):
                raise RuntimeError(
                    "OPENAI_API_KEY is not set; export it or use an offline agent "
                    "(heuristic/naive/replay)."
                )
            self._client = openai.OpenAI()
        return self._client

    def _complete(self, system: str, user: str) -> str:
        client = self._get_client()
        kwargs = dict(
            model=self.config.model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        try:
            kwargs["response_format"] = {"type": "json_object"}
            resp = client.chat.completions.create(**kwargs)
        except Exception:
            kwargs.pop("response_format", None)
            resp = client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""


__all__ = ["OpenAIAgent"]
