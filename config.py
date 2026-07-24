"""Configuration for the Multi-Agent Supervisor workflow."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal, Optional

# Supported LLM providers
Provider = Literal["anthropic", "openai", "deepseek"]

# Map provider -> env-var name for the API key
PROVIDER_ENV_KEY: dict[str, str] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
}

# Map provider -> sensible default model ID
PROVIDER_DEFAULT_MODEL: dict[str, str] = {
    "anthropic": "claude-opus-4-20260416",
    "openai": "gpt-4o",
    "deepseek": "deepseek-chat",
}

# Map provider -> base URL (None = official API)
PROVIDER_BASE_URL: dict[str, Optional[str]] = {
    "anthropic": None,
    "openai": None,
    "deepseek": "https://api.deepseek.com",
}


def resolve_api_key(provider: str, explicit_key: Optional[str] = None) -> str:
    """Return the API key for *provider*, checking explicit value then the
    correct env-var."""
    if explicit_key:
        return explicit_key
    env_var = PROVIDER_ENV_KEY.get(provider, "ANTHROPIC_API_KEY")
    key = os.environ.get(env_var)
    if not key:
        raise ValueError(
            f"No API key for provider '{provider}'. "
            f"Set the {env_var} environment variable or pass --api-key."
        )
    return key


@dataclass
class SupervisorConfig:
    """Top-level configuration for the supervisor workflow."""

    # Provider + model for each agent role
    provider: str = "anthropic"

    planner_model: str = ""  # default filled from PROVIDER_DEFAULT_MODEL
    executor_model: str = ""
    critic_model: str = ""

    # API key (if None, read from the provider-specific env var)
    api_key: Optional[str] = None

    # Custom base URL for OpenAI-compatible providers (e.g. local LLMs)
    base_url: Optional[str] = None

    # Max iterations for the critic loop
    max_iterations: int = 3

    # Whether to stream output to stdout
    verbose: bool = True

    # Task instruction
    task: str = ""

    # Output directory for artifacts
    output_dir: str = "./output"

    def __post_init__(self):
        """Fill in default model names after provider is known."""
        defaults = PROVIDER_DEFAULT_MODEL
        if not self.planner_model:
            self.planner_model = defaults.get(self.provider, "claude-opus-4-20260416")
        if not self.executor_model:
            self.executor_model = defaults.get(self.provider, "claude-opus-4-20260416")
        if not self.critic_model:
            self.critic_model = defaults.get(self.provider, "claude-opus-4-20260416")
