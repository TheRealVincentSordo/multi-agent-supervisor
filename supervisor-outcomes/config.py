"""Configuration for the Supervisor with Outcomes Grading workflow."""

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
    """Return the API key for *provider*, checking explicit value then env-var."""
    if explicit_key:
        return explicit_key
    env_var = PROVIDER_ENV_KEY.get(provider, "DEEPSEEK_API_KEY")
    key = os.environ.get(env_var)
    if not key:
        raise ValueError(
            f"No API key for provider '{provider}'. "
            f"Set the {env_var} environment variable or pass --api-key."
        )
    return key


# Default rubric for Outcomes grading
DEFAULT_RUBRIC = """\
## Quality Criteria

Score each criterion 0.0–1.0:

1. **Accuracy** — Are facts, data, and claims correct and verifiable?
2. **Completeness** — Does the output fully address every aspect of the goal?
3. **Clarity** — Is the output well-structured, readable, and free of ambiguity?
4. **Actionability** — Can the reader act on the conclusions or recommendations?
5. **Format** — Does the output follow the requested format and length?

## Pass Threshold

The overall score (average of all criteria) must be >= 0.7 to pass.

## Scoring Notes

- A score below 0.4 on ANY criterion must be flagged as a critical failure.
- If the output contains hallucinations, unsubstantiated claims, or
  contradictions, score accuracy at 0.0 and mark as critical.
- For creative tasks (writing, design, strategy), weigh clarity and
  actionability higher (1.5×) than accuracy and format."""


@dataclass
class SupervisorConfig:
    """Top-level configuration for the Supervisor with Outcomes workflow."""

    provider: str = "deepseek"

    # Model for each role — leave empty to use provider default
    supervisor_model: str = ""
    subagent_model: str = ""
    grader_model: str = ""

    api_key: Optional[str] = None
    base_url: Optional[str] = None

    # Max sub-agents to spawn
    max_subagents: int = 4

    # Max revision passes (retries after failed grading)
    max_revisions: int = 3

    # Grading rubric — plain text describing what "good" looks like
    rubric: str = DEFAULT_RUBRIC

    verbose: bool = True
    task: str = ""
    output_dir: str = "./output"

    def __post_init__(self):
        """Fill in default model names after provider is known."""
        defaults = PROVIDER_DEFAULT_MODEL
        fallback = defaults.get(self.provider, "deepseek-chat")
        if not self.supervisor_model:
            self.supervisor_model = fallback
        if not self.subagent_model:
            self.subagent_model = fallback
        if not self.grader_model:
            self.grader_model = fallback
