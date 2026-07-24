#!/usr/bin/env python3
"""
Run the Multi-Agent Supervisor workflow — with any provider.

Usage:
    # Anthropic (default)
    python run.py "Write a detailed analysis of our Q2 metrics"

    # DeepSeek
    export DEEPSEEK_API_KEY="sk-..."
    python run.py --provider deepseek "Analyze this dataset"

    # OpenAI
    export OPENAI_API_KEY="sk-..."
    python run.py --provider openai "Summarize these documents"

    # Any OpenAI-compatible API (local LLM, etc.)
    python run.py --provider openai --base-url http://localhost:8000/v1 "Hello"
"""

import argparse
import os
import sys
from pathlib import Path

from rich.console import Console

from config import SupervisorConfig, PROVIDER_ENV_KEY, PROVIDER_DEFAULT_MODEL
from supervisor import Supervisor

console = Console()

SUPPORTED_PROVIDERS = list(PROVIDER_ENV_KEY.keys())  # anthropic, openai, deepseek


def main():
    parser = argparse.ArgumentParser(
        description="Multi-Agent Supervisor — a Planner → Executor → Critic loop"
    )
    parser.add_argument(
        "task",
        nargs="*",
        help="The goal or task description. If omitted, reads from --task-file.",
    )
    parser.add_argument(
        "--task-file", "-f",
        type=str,
        help="Read the task from a file instead of the command line.",
    )
    parser.add_argument(
        "--provider",
        default="anthropic",
        choices=SUPPORTED_PROVIDERS,
        help=f"LLM provider (default: anthropic). Supported: {', '.join(SUPPORTED_PROVIDERS)}",
    )
    parser.add_argument(
        "--planner-model",
        default="",
        help="Model for the Planner agent (default: provider-specific, e.g. deepseek-chat)",
    )
    parser.add_argument(
        "--executor-model",
        default="",
        help="Model for the Executor agent",
    )
    parser.add_argument(
        "--critic-model",
        default="",
        help="Model for the Critic agent",
    )
    parser.add_argument(
        "--base-url",
        default="",
        help=(
            "Custom API base URL for OpenAI-compatible providers. "
            "DeepSeek uses https://api.deepseek.com automatically."
        ),
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=3,
        help="Max revision loops (default: 3)",
    )
    parser.add_argument(
        "--output-dir",
        default="./output",
        help="Directory for run reports (default: ./output)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output",
    )
    parser.add_argument(
        "--api-key",
        help=(
            "API key. If omitted, reads from the provider-specific env var: "
            "ANTHROPIC_API_KEY, OPENAI_API_KEY, or DEEPSEEK_API_KEY."
        ),
    )

    args = parser.parse_args()

    # --- Resolve the task text ------------------------------------------------
    task_text = " ".join(args.task) if args.task else ""
    if args.task_file:
        task_path = Path(args.task_file)
        if not task_path.exists():
            console.print(f"[red]Task file not found: {args.task_file}[/]")
            sys.exit(1)
        task_text = task_path.read_text().strip()
    if not task_text:
        console.print("[red]No task provided. Pass it as an argument or via --task-file.[/]")
        sys.exit(1)

    # --- Resolve API key ------------------------------------------------------
    api_key = args.api_key or os.environ.get(PROVIDER_ENV_KEY.get(args.provider, ""))
    if not api_key:
        env_var = PROVIDER_ENV_KEY.get(args.provider, "ANTHROPIC_API_KEY")
        console.print(
            f"[red]No API key found for provider '{args.provider}'. "
            f"Set the {env_var} environment variable or pass --api-key.[/]"
        )
        sys.exit(1)

    config = SupervisorConfig(
        provider=args.provider,
        planner_model=args.planner_model,
        executor_model=args.executor_model,
        critic_model=args.critic_model,
        base_url=args.base_url or None,
        api_key=api_key,
        max_iterations=args.max_iterations,
        verbose=not args.quiet,
        task=task_text,
        output_dir=args.output_dir,
    )

    # --- Run ------------------------------------------------------------------
    supervisor = Supervisor(config)
    result = supervisor.run(task_text)

    console.print(f"\n[bold]Summary[/]")
    console.print(f"  Provider:      {result['provider']}")
    console.print(f"  Goal:          {result['goal'][:80]}…")
    console.print(f"  Iterations:    {result['iterations']}")
    console.print(f"  Tasks:         {result['tasks_completed']}/{result['total_tasks']}")
    console.print(f"  Final score:   {result['final_score']:.2f}")
    console.print(f"  Passed:        {'✅' if result['passed'] else '🔄 needs work'}")
    console.print(f"  Time:          {result['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
