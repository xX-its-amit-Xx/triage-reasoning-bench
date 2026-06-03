"""Pluggable agent backends and a small registry.

Resolve an agent from a string spec via :func:`get_agent`:

==============================  ===========================================
spec                            backend
==============================  ===========================================
``heuristic``                   offline ground-truth reference agent
``naive``                       offline potency-only agent (weak reasoning)
``replay:<dir>``                replays recorded responses from ``<dir>``
``anthropic:claude-...``        Claude via the Anthropic API (needs key)
``openai:gpt-...``              GPT via the OpenAI API (needs key)
``ollama:llama3.2:1b``          a local model via Ollama (no key needed)
``claude-...`` / ``gpt-...``    provider inferred from the model name
``auto`` / ``auto:<ollama>``    Anthropic if keyed, else OpenAI if keyed, else Ollama
==============================  ===========================================
"""

from __future__ import annotations

import os

from .base import Agent, AgentConfig, LLMAgent, parse_decision, render_task_prompt
from .mock import HeuristicAgent, NaiveAgent, ReplayAgent

__all__ = [
    "Agent",
    "AgentConfig",
    "LLMAgent",
    "HeuristicAgent",
    "NaiveAgent",
    "ReplayAgent",
    "get_agent",
    "fallback_spec",
    "available_offline_agents",
    "parse_decision",
    "render_task_prompt",
]


def fallback_spec(ollama_model: str = "llama3.2:1b") -> str:
    """Pick the best available real-model backend, falling back to local Ollama.

    Anthropic (if ``ANTHROPIC_API_KEY``) → OpenAI (if ``OPENAI_API_KEY``) → Ollama.
    """
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic:claude-3-5-sonnet-latest"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai:gpt-4o-mini"
    return f"ollama:{ollama_model}"


def available_offline_agents() -> list[str]:
    return ["heuristic", "naive", "replay"]


def _infer_provider(model: str) -> str:
    m = model.lower()
    if m.startswith(("claude", "anthropic")):
        return "anthropic"
    if m.startswith(("gpt", "o1", "o3", "o4", "chatgpt")):
        return "openai"
    raise ValueError(
        f"cannot infer a provider from model {model!r}; "
        "use an explicit spec like 'anthropic:...' or 'openai:...'"
    )


def get_agent(spec: str, **config_kwargs) -> Agent:
    """Resolve an agent from a string spec (see module docstring)."""
    spec = spec.strip()
    provider, _, rest = spec.partition(":")
    provider_l = provider.lower()

    if provider_l == "heuristic" or spec == "heuristic":
        return HeuristicAgent()
    if provider_l == "naive" or spec == "naive":
        return NaiveAgent()
    if provider_l == "replay":
        fixtures = rest or config_kwargs.get("fixtures_dir")
        if not fixtures:
            raise ValueError("replay agent needs a fixtures dir: 'replay:<dir>'")
        return ReplayAgent(fixtures, model_name=config_kwargs.get("model_name", f"replay:{fixtures}"))

    if provider_l == "auto":
        # Fall back across providers; `rest` (if given) is the Ollama model.
        return get_agent(fallback_spec(rest) if rest else fallback_spec(), **config_kwargs)

    if provider_l == "anthropic":
        from .anthropic import AnthropicAgent

        return AnthropicAgent(config=AgentConfig(model=rest, **config_kwargs))
    if provider_l == "openai":
        from .openai import OpenAIAgent

        return OpenAIAgent(config=AgentConfig(model=rest, **config_kwargs))
    if provider_l == "ollama":
        from .ollama import OllamaAgent

        if not rest:
            raise ValueError("ollama agent needs a model: 'ollama:<model>'")
        return OllamaAgent(config=AgentConfig(model=rest, **config_kwargs))

    # No explicit provider — infer from the bare model name.
    inferred = _infer_provider(spec)
    if inferred == "anthropic":
        from .anthropic import AnthropicAgent

        return AnthropicAgent(config=AgentConfig(model=spec, **config_kwargs))
    from .openai import OpenAIAgent

    return OpenAIAgent(config=AgentConfig(model=spec, **config_kwargs))
