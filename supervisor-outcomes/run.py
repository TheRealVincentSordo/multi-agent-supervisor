#!/usr/bin/env python3
"""
Run the Supervisor with Outcomes Grading workflow.

Usage:
    # DeepSeek V4 Pro (default)
    export DEEPSEEK_API_KEY="sk-..."
    python run.py "Research the latest trends and produce a summary"

    # Anthropic
    python run.py --provider anthropic "Analyze our Q2 metrics"

    # OpenAI
    python run.py --provider openai "Summarize these documents"

    # Custom rubric
    python run.py --rubric rubric.txt "Write a technical proposal"

    # Different models per role
    python run.py \
      --supervisor-model deepseek-chat \
      --subagent-model deepseek-chat \
      --grader-model claude-opus-4-20260416 \
      --provider anthropic \
      "Write a board-level strategic memo"
"""

import argparse
import os
import sys
from pathlib import Path

from rich.console import Console

from config import SupervisorConfig, PROVIDER_ENV_KEY, DEFAULT_RUBRIC
from supervisor import SupervisorOutcomes

console = Console()


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Supervisor with Outcomes Grading — "
            "Supervisor → Sub-agents → Synthesis → Grade → Revise loop"
        )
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
        "--supervisor-model",
        default="",
        help="Model for the Supervisor agent (decomposition + synthesis)",
    )
    parser.add_argument(
        "--subagent-model",
        default="",
        help="Model for specialist sub-agents (can be cheaper/faster)",
    )
    parser.add_argument(
        "--grader-model",
        default="",
        help="Model for the Grading agent (separate from working agent)",
    )
    parser.add_argument(
        "--max-subagents",
        type=int,
        default=4,
        help="Max parallel sub-agents (default: 4)",
    )
    parser.add_argument(
        "--max-revisions",
        type=int,
        default=3,
        help="Max revision passes after failed grading (default: 3)",
    )
    parser.add_argument(
        "--rubric",
        type=str,
        default="",
        help="Path to a plain-text file containing the grading rubric",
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

    # --- Load rubric ----------------------------------------------------------
    rubric = DEFAULT_RUBRIC
    if args.rubric:
        rubric_path = Path(args.rubric)
        if not rubric_path.exists():
            console.print(f"[red]Rubric file not found: {args.rubric}[/]")
            sys.exit(1)
        rubric = rubric_path.read_text().strip()
        if not rubric:
            console.print("[red]Rubric file is empty — using default rubric.[/]")
            rubric = DEFAULT_RUBRIC

    config = SupervisorConfig(
        provider=args.provider,
        supervisor_model=args.supervisor_model,
        subagent_model=args.subagent_model,
        grader_model=args.grader_model,
        base_url=args.base_url or None,
        api_key=api_key,
        max_subagents=args.max_subagents,
        max_revisions=args.max_revisions,
        rubric=rubric,
        verbose=not args.quiet,
        task=task_text,
        output_dir=args.output_dir,
    )

    # --- Run ------------------------------------------------------------------
    supervisor = SupervisorOutcomes(config)
    result = supervisor.run(task_text)

    console.print(f"\n[bold]Workflow Summary[/]")
    console.print(f"  Provider:      {result['provider']}")
    console.print(f"  Complexity:    {result.get('complexity', 'N/A')}")
    console.print(f"  Sub-agents:    {result.get('subagent_count', 0)}")
    console.print(f"  Revisions:     {result.get('revisions', 0)}")
    console.print(f"  Final score:   {result.get('final_score', 0):.2f}")
    console.print(f"  Passed:        {'✅' if result.get('passed') else '🔄'}")
    console.print(f"  Time:          {result['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
