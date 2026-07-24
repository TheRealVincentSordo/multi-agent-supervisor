"""Configuration for the Multi-Agent Supervisor workflow."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SupervisorConfig:
    """Top-level configuration for the supervisor workflow."""

    # Model identifiers
    planner_model: str = "claude-opus-4-20260416"
    executor_model: str = "claude-opus-4-20260416"
    critic_model: str = "claude-opus-4-20260416"

    # Anthropic API key (read from env if not set)
    api_key: Optional[str] = None

    # Max iterations for the critic loop
    max_iterations: int = 3

    # Whether to stream output to stdout
    verbose: bool = True

    # MCP server configs (name -> command/args)
    mcp_servers: dict = field(default_factory=dict)

    # Task instruction
    task: str = ""

    # Output directory for artifacts
    output_dir: str = "./output"
