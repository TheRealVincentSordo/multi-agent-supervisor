"""
Multi-Agent Supervisor Workflow
================================

A three-agent loop:
  1. Planner  — decomposes a high-level goal into a structured task graph.
  2. Executor — completes each task using MCP-connected tools.
  3. Critic  — validates output against defined criteria and loops back.

Based on the pattern validated in Anthropic's "Building Effective Agents"
guide and the 2026 SDK comparison by TensAI (Stackademic).
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown

from config import SupervisorConfig

logger = logging.getLogger("supervisor")
console = Console()


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class TaskNode:
    """A single unit of work produced by the Planner."""

    id: str
    description: str
    inputs: list[str] = field(default_factory=list)
    success_criteria: str = ""
    status: str = "pending"  # pending | in_progress | done | failed
    output: str = ""
    artifacts: list[str] = field(default_factory=list)


@dataclass
class Plan:
    """The structured task graph produced by the Planner."""

    goal: str
    tasks: list[TaskNode] = field(default_factory=list)
    context: str = ""


@dataclass
class Critique:
    """Feedback from the Critic on a completed set of tasks."""

    passed: bool
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    score: float = 0.0  # 0.0 – 1.0


# ---------------------------------------------------------------------------
# Agent base — thin wrapper around the Anthropic API
# ---------------------------------------------------------------------------

class Agent:
    """Minimal LLM agent that calls the Anthropic API."""

    def __init__(self, model: str, system_prompt: str, api_key: str):
        self.model = model
        self.system_prompt = system_prompt
        self.api_key = api_key

    def run(self, messages: list[dict], max_tokens: int = 16_384) -> str:
        """Send messages and return the text response."""
        from anthropic import Anthropic

        client = Anthropic(api_key=self.api_key)
        response = client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=self.system_prompt,
            messages=messages,
        )
        return response.content[0].text


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

PLANNER_SYSTEM = """\
You are a **Planner** agent. Your job is to take a high-level goal from a user
and break it down into a numbered list of discrete, actionable sub-tasks.

For each sub-task you MUST specify:
  - id: a short unique identifier (e.g. "T1", "T2")
  - description: what needs to be done
  - inputs: what data or artifacts this task needs (list of task IDs or
    external sources)
  - success_criteria: how to tell when this task is done

Output your plan as valid JSON **only** — no extra text, no markdown fences:

{
  "context": "Any background context the Executor should know.",
  "tasks": [
    {
      "id": "T1",
      "description": "…",
      "inputs": [],
      "success_criteria": "…"
    }
  ]
}
"""

EXECUTOR_SYSTEM = """\
You are an **Executor** agent. Your job is to complete the sub-tasks defined in
a plan, one at a time, using the tools available to you through MCP.

For each task you are given:
  - The full plan context
  - The specific task description and success criteria
  - Any outputs from previous tasks (marked by their IDs)

Produce the requested output. Be thorough — a Critic will review your work
and may send it back for revision. When you finish, respond with JSON:

{
  "task_id": "T1",
  "output": "the completed work or result",
  "artifacts": ["list of files or resources created"]
}
"""

CRITIC_SYSTEM = """\
You are a **Critic** agent. Your job is to review the output produced by the
Executor against the original success criteria and provide honest, specific
feedback.

Evaluate whether:
  1. All success criteria for each task are met.
  2. The output is accurate, coherent, and complete.
  3. There are any errors, gaps, or hallucinations.
  4. Anything should be revised before the work is final.

Be brutally honest — do NOT soften criticism. If the work is good, say so.
If it needs changes, explain exactly what and why.

Respond with valid JSON **only**:

{
  "passed": true,
  "score": 0.95,
  "issues": [],
  "suggestions": ["optional improvements"]
}

Use `passed: false` if any task needs revision.
"""


# ---------------------------------------------------------------------------
# Supervisor orchestrator
# ---------------------------------------------------------------------------

class Supervisor:
    """Orchestrates the Planner → Executor → Critic loop."""

    def __init__(self, config: SupervisorConfig):
        self.config = config
        api_key = config.api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not set. Pass it in config or set the env var."
            )

        self.planner = Agent(
            model=config.planner_model,
            system_prompt=PLANNER_SYSTEM,
            api_key=api_key,
        )
        self.executor = Agent(
            model=config.executor_model,
            system_prompt=EXECUTOR_SYSTEM,
            api_key=api_key,
        )
        self.critic = Agent(
            model=config.critic_model,
            system_prompt=CRITIC_SYSTEM,
            api_key=api_key,
        )

        self.plan: Optional[Plan] = None
        self.iteration = 0
        self.history: list[dict] = []

    # ------------------------------------------------------------------
    # Step 1: Plan
    # ------------------------------------------------------------------

    def plan_task(self, goal: str) -> Plan:
        """Ask the Planner to decompose the goal into sub-tasks."""
        console.print(Panel(f"[bold blue] Planning[/]\n\n{goal}", title="Step 1"))

        raw = self.planner.run([
            {"role": "user", "content": f"Goal: {goal}\n\nBreak this down into sub-tasks."}
        ])

        # Parse JSON from the response (handle markdown fences)
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
            cleaned = cleaned.rsplit("```", 1)[0]
        data = json.loads(cleaned.strip())

        tasks = [TaskNode(**t) for t in data["tasks"]]
        plan = Plan(goal=goal, tasks=tasks, context=data.get("context", ""))
        self.plan = plan

        console.print(f"[dim]→ {len(tasks)} tasks created[/dim]")
        for t in tasks:
            console.print(f"  [cyan]{t.id}[/]: {t.description}")

        return plan

    # ------------------------------------------------------------------
    # Step 2: Execute
    # ------------------------------------------------------------------

    def execute_tasks(self, plan: Plan) -> list[TaskNode]:
        """Run the Executor over each task sequentially."""
        console.print(Panel("[bold yellow] Executing[/]", title="Step 2"))

        for task in plan.tasks:
            if task.status == "done":
                continue

            task.status = "in_progress"
            console.print(f"\n  [yellow]→ {task.id}[/]: {task.description}")

            # Build context from previous task outputs
            prev_outputs = []
            for inp_id in task.inputs:
                for t in plan.tasks:
                    if t.id == inp_id and t.output:
                        prev_outputs.append(f"--- {t.id} output ---\n{t.output}")

            context_block = f"PLAN CONTEXT:\n{plan.context}\n\n"
            if prev_outputs:
                context_block += "PREVIOUS OUTPUTS:\n" + "\n".join(prev_outputs) + "\n\n"
            context_block += f"CURRENT TASK:\nID: {task.id}\nDescription: {task.description}\n"
            context_block += f"Success Criteria: {task.success_criteria}"

            raw = self.executor.run([
                {"role": "user", "content": context_block},
            ])

            # Parse Executor JSON output
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
                cleaned = cleaned.rsplit("```", 1)[0]
            try:
                result = json.loads(cleaned.strip())
            except json.JSONDecodeError:
                # Fallback: treat the entire response as output
                result = {"task_id": task.id, "output": raw.strip(), "artifacts": []}

            task.output = result.get("output", raw.strip())
            task.artifacts = result.get("artifacts", [])
            task.status = "done"

            # Show preview
            preview = task.output[:300].replace("\n", " ")
            console.print(f"  [dim]✓ {task.id} done: {preview}…[/dim]")

        return plan.tasks

    # ------------------------------------------------------------------
    # Step 3: Critique
    # ------------------------------------------------------------------

    def critique_results(self, plan: Plan) -> Critique:
        """Ask the Critic to evaluate all completed tasks."""
        console.print(Panel("[bold magenta] Critiquing[/]", title="Step 3"))

        # Summarize all task outputs for the Critic
        summary_lines = [f"Goal: {plan.goal}\n"]
        for t in plan.tasks:
            summary_lines.append(
                f"--- {t.id} ({t.status}) ---\n"
                f"Description: {t.description}\n"
                f"Success criteria: {t.success_criteria}\n"
                f"Output:\n{t.output[:1500]}\n"
            )

        raw = self.critic.run([
            {"role": "user",
             "content": "Review the following work against the success criteria:\n\n"
                        + "\n".join(summary_lines)}
        ])

        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
            cleaned = cleaned.rsplit("```", 1)[0]
        data = json.loads(cleaned.strip())

        critique = Critique(
            passed=data.get("passed", False),
            issues=data.get("issues", []),
            suggestions=data.get("suggestions", []),
            score=data.get("score", 0.0),
        )

        # Display results
        status_icon = "✅" if critique.passed else "🔄"
        console.print(f"  {status_icon} Score: {critique.score:.2f}")
        for issue in critique.issues:
            console.print(f"  [red]⚠ {issue}[/red]")
        for sug in critique.suggestions:
            console.print(f"  [dim]💡 {sug}[/dim]")

        return critique

    # ------------------------------------------------------------------
    # Full run
    # ------------------------------------------------------------------

    def run(self, goal: str) -> dict[str, Any]:
        """Execute the full Planner → Executor → Critic loop."""
        console.rule(f"[bold green]Supervisor Run[/]: {goal[:60]}…")
        start = time.time()

        # 1. Plan
        plan = self.plan_task(goal)

        for iteration in range(1, self.config.max_iterations + 1):
            self.iteration = iteration
            console.print(f"\n[bold]─── Iteration {iteration}/{self.config.max_iterations} ───[/]")

            # 2. Execute
            self.execute_tasks(plan)

            # 3. Critique
            critique = self.critique_results(plan)

            # Log to history
            self.history.append({
                "iteration": iteration,
                "critique": {
                    "passed": critique.passed,
                    "score": critique.score,
                    "issues": critique.issues,
                    "suggestions": critique.suggestions,
                },
                "task_count": len(plan.tasks),
            })

            if critique.passed:
                console.print("\n[bold green]✓ All criteria met — done![/]")
                break

            if iteration < self.config.max_iterations:
                console.print(f"\n[yellow]↻ Revising based on {len(critique.issues)} issue(s)…[/]")
                # Feed critique back into the context for the Executor
                revision_note = (
                    f"REVISION REQUEST (iteration {iteration}):\n"
                    + "\n".join(f"- {i}" for i in critique.issues)
                    + "\n\n"
                    + "\n".join(f"- Suggestion: {s}" for s in critique.suggestions)
                )
                plan.context = (plan.context or "") + "\n\n" + revision_note
                # Reset task statuses so Executor re-runs
                for t in plan.tasks:
                    t.status = "pending"
            else:
                console.print(f"\n[yellow]Max iterations ({self.config.max_iterations}) reached.[/]")

        elapsed = time.time() - start
        summary = {
            "goal": goal,
            "iterations": self.iteration,
            "tasks_completed": sum(1 for t in plan.tasks if t.status == "done"),
            "total_tasks": len(plan.tasks),
            "elapsed_seconds": round(elapsed, 2),
            "history": self.history,
            "final_score": critique.score,
            "passed": critique.passed,
        }

        # Save output
        output_dir = Path(self.config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = output_dir / f"run_{timestamp}.json"
        report_path.write_text(json.dumps(summary, indent=2))
        console.print(f"\n[dim]Report saved to {report_path}[/dim]")

        console.rule("[bold green]Done[/]")
        return summary
