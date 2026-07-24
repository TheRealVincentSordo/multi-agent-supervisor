#!/usr/bin/env python3
"""
Run the Multi-Agent Supervisor workflow.

Usage:
    python run.py "Write a detailed analysis of our Q2 metrics and suggest improvements"
    python run.py --task "research.txt" "Generate a summary of the latest LLM papers"

Examples:
    python run.py "Write a customer-facing release notes summary from these git logs"
    python run.py "Analyze the data/ folder and produce a markdown report"
"""

import argparse
import os
import sys
from pathlib import Path

from rich.console import Console

from config import SupervisorConfig
from supervisor import Supervisor

console = Console()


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
        "--task-file",
        "-f",
        type=str,
        help="Read the task from a file instead of the command line.",
    )
    parser.add_argument(
        "--planner-model",
        default="claude-opus-4-20260416",
        help="Model for the Planner agent (default: claude-opus-4-20260416)",
    )
    parser.add_argument(
        "--executor-model",
        default="claude-opus-4-20260416",
        help="Model for the Executor agent",
    )
    parser.add_argument(
        "--critic-model",
        default="claude-opus-4-20260416",
        help="Model for the Critic agent",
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
        help="Anthropic API key (default: $ANTHROPIC_API_KEY)",
    )

    args = parser.parse_args()

    # Resolve the task text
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

    # Load API key
    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        console.print(
            "[red]ANTHROPIC_API_KEY not set. Set the env var or pass --api-key.[/]"
        )
        sys.exit(1)

    config = SupervisorConfig(
        planner_model=args.planner_model,
        executor_model=args.executor_model,
        critic_model=args.critic_model,
        api_key=api_key,
        max_iterations=args.max_iterations,
        verbose=not args.quiet,
        task=task_text,
        output_dir=args.output_dir,
    )

    supervisor = Supervisor(config)
    result = supervisor.run(task_text)

    # Final summary
    console.print(f"\n[bold]Summary[/]")
    console.print(f"  Goal:          {result['goal'][:80]}…")
    console.print(f"  Iterations:    {result['iterations']}")
    console.print(f"  Tasks:         {result['tasks_completed']}/{result['total_tasks']}")
    console.print(f"  Final score:   {result['final_score']:.2f}")
    console.print(f"  Passed:        {'✅' if result['passed'] else '🔄 needs work'}")
    console.print(f"  Time:          {result['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
