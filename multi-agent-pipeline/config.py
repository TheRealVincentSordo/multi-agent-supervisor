"""Configuration for the Adaptive Multi-Agent Pipeline workflow."""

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
    "deepseek": "deepseek-chat",  # DeepSeek V4 Pro (latest)
}

# Map provider -> base URL (None = official API)
PROVIDER_BASE_URL: dict[str, Optional[str]] = {
    "anthropic": None,
    "openai": None,
    "deepseek": "https://api.deepseek.com",
}

# Research domains for parallel fan-out
DEFAULT_RESEARCH_DOMAINS = ["academic", "industry", "news", "technical", "market"]

# Complexity keywords for fast-path routing
COMPLEXITY_KEYWORDS = [
    "analyze", "report", "research", "compare", "evaluate",
    "synthesize", "comprehensive", "detailed", "multi", "pipeline",
    "audit", "investigate", "strategy", "roadmap", "proposal",
]

# Fast-path routing map: keyword -> agent role
KEYWORD_ROUTING: dict[str, str] = {
    "code": "code_worker",
    "data": "data_worker",
    "search": "search_worker",
    "write": "writing_worker",
    "design": "design_worker",
}


def resolve_api_key(provider: str, explicit_key: Optional[str] = None) -> str:
    """Return the API key for *provider*, checking explicit value then the
    correct env-var."""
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


@dataclass
class PipelineConfig:
    """Top-level configuration for the adaptive multi-agent pipeline."""

    # Provider + model for each agent role
    provider: str = "deepseek"

    router_model: str = ""      # Intent Router (default: deepseek-chat)
    worker_model: str = ""      # Research Workers (default: deepseek-chat)
    supervisor_model: str = ""  # Supervisor (default: deepseek-chat)
    synthesis_model: str = ""   # Synthesis Agent (default: deepseek-chat)

    # API key (if None, read from the provider-specific env var)
    api_key: Optional[str] = None

    # Custom base URL for OpenAI-compatible providers
    base_url: Optional[str] = None

    # Max iterations for the supervisor-critic loop
    max_iterations: int = 3

    # Max parallel workers
    max_workers: int = 5

    # Research domains for fan-out
    domains: list[str] = field(default_factory=lambda: DEFAULT_RESEARCH_DOMAINS)

    # Whether to stream output to stdout
    verbose: bool = True

    # Task instruction
    task: str = ""

    # Output directory for artifacts
    output_dir: str = "./output"

    # Complexity threshold — tasks scoring below this go straight to synthesis
    complexity_threshold: float = 0.3

    def __post_init__(self):
        """Fill in default model names after provider is known."""
        defaults = PROVIDER_DEFAULT_MODEL
        fallback = defaults.get(self.provider, "deepseek-chat")
        if not self.router_model:
            self.router_model = fallback
        if not self.worker_model:
            self.worker_model = fallback
        if not self.supervisor_model:
            self.supervisor_model = fallback
        if not self.synthesis_model:
            self.synthesis_model = fallback
