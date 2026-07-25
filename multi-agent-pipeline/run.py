#!/usr/bin/env python3
"""
Run the Adaptive Multi-Agent Pipeline workflow.

Usage:
    # DeepSeek V4 Pro (default)
    export DEEPSEEK_API_KEY="sk-..."
    python run.py "Research the latest AI workflow trends and produce a report"

    # Anthropic
    python run.py --provider anthropic "Analyze our Q2 metrics"

    # OpenAI
    python run.py --provider openai "Summarize these documents"

    # Custom domains
    python run.py --domains academic,industry,financial "Research AI regulation"
"""

import argparse
import os
import sys
from pathlib import Path

from rich.console import Console

from config import PipelineConfig, PROVIDER_ENV_KEY
from pipeline import AdaptivePipeline

console = Console()


def main():
    parser = argparse.ArgumentParser(
        description="Adaptive Multi-Agent Pipeline — Router → Workers → Supervisor → Synthesis"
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
        default="deepseek",
        choices=["deepseek", "anthropic", "openai"],
        help="LLM provider (default: deepseek for DeepSeek V4 Pro)",
    )
    parser.add_argument(
        "--router-model",
        default="",
        help="Model for the Intent Router",
    )
    parser.add_argument(
        "--worker-model",
        default="",
        help="Model for the Research Workers",
    )
    parser.add_argument(
        "--supervisor-model",
        default="",
        help="Model for the Supervisor",
    )
    parser.add_argument(
        "--synthesis-model",
        default="",
        help="Model for the Synthesis Agent",
    )
    parser.add_argument(
        "--domains",
        default="",
        help="Comma-separated research domains (default: academic,industry,news,technical,market)",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=5,
        help="Max parallel workers (default: 5)",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=3,
        help="Max supervisor revision loops (default: 3)",
    )
    parser.add_argument(
        "--base-url",
        default="",
        help="Custom API base URL for OpenAI-compatible providers",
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
            "DEEPSEEK_API_KEY, ANTHROPIC_API_KEY, or OPENAI_API_KEY."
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
        env_var = PROVIDER_ENV_KEY.get(args.provider, "DEEPSEEK_API_KEY")
        console.print(
            f"[red]No API key found for provider '{args.provider}'. "
            f"Set the {env_var} environment variable or pass --api-key.[/]"
        )
        sys.exit(1)

    # --- Parse domains --------------------------------------------------------
    domains = None
    if args.domains:
        domains = [d.strip() for d in args.domains.split(",") if d.strip()]

    config_kwargs = dict(
        provider=args.provider,
        router_model=args.router_model,
        worker_model=args.worker_model,
        supervisor_model=args.supervisor_model,
        synthesis_model=args.synthesis_model,
        base_url=args.base_url or None,
        api_key=api_key,
        max_iterations=args.max_iterations,
        max_workers=args.max_workers,
        verbose=not args.quiet,
        task=task_text,
        output_dir=args.output_dir,
    )
    if domains:
        config_kwargs["domains"] = domains

    config = PipelineConfig(**config_kwargs)

    # --- Run ------------------------------------------------------------------
    pipeline = AdaptivePipeline(config)
    result = pipeline.run(task_text)

    console.print(f"\n[bold]Pipeline Summary[/]")
    console.print(f"  Provider:      {result['provider']}")
    console.print(f"  Route:         {result.get('route', 'full')}")
    console.print(f"  Complexity:    {result.get('complexity', 'N/A')}")
    console.print(f"  Iterations:    {result.get('iterations', 0)}")
    console.print(f"  Final score:   {result.get('final_score', 0):.2f}")
    console.print(f"  Passed:        {'✅' if result.get('passed') else '🔄'}")
    console.print(f"  Time:          {result['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
