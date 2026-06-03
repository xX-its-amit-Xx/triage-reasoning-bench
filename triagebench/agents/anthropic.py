"""Anthropic (Claude) agent backend.

Requires the optional ``anthropic`` extra and an ``ANTHROPIC_API_KEY``. Responses
are cached by :class:`~triagebench.agents.base.LLMAgent` so a given (model, prompt,
seed) is only ever paid for once.
"""

from __future__ import annotations

import os

from .base import AgentConfig, LLMAgent


class AnthropicAgent(LLMAgent):
    provider = "anthropic"

    def __init__(self, config: AgentConfig | None = None, **kwargs) -> None:
        super().__init__(config, **kwargs)
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:  # pragma: no cover
                raise ImportError(
                    "The Anthropic backend needs the 'anthropic' package. "
                    "Install it with:  pip install 'triage-reasoning-bench[anthropic]'"
                ) from exc
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise RuntimeError(
                    "ANTHROPIC_API_KEY is not set; export it or use an offline agent "
                    "(heuristic/naive/replay)."
                )
            self._client = anthropic.Anthropic()
        return self._client

    def _complete(self, system: str, user: str) -> str:
        client = self._get_client()
        msg = client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(block.text for block in msg.content if getattr(block, "type", None) == "text")


__all__ = ["AnthropicAgent"]
