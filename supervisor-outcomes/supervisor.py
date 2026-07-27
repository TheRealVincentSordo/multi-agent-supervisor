"""
Supervisor with Outcomes Grading
=================================

A two-layer agentic workflow:

  1. **Supervisor Agent** — Decomposes the goal into sub-tasks,
     delegates to specialist sub-agents (each with its own model,
     prompt, and tools), and synthesizes results from the shared
     context. Sub-agents return compressed summaries, not transcripts
     (the validated production pattern from NiteAgent, May 2026).

  2. **Grading Agent** — A separate model instance that evaluates
     the supervisor's output against a plain-text rubric (accuracy,
     completeness, clarity, actionability, format). If the output
     fails, the grader returns specific failure points for revision.
     This loop continues until output meets threshold or hits the
     max retry limit.

Supports DeepSeek V4 Pro (default), Anthropic, OpenAI, or any
OpenAI-compatible API.
"""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.rule import Rule

from config import (
    SupervisorConfig,
    resolve_api_key,
    PROVIDER_BASE_URL,
)

logger = logging.getLogger("supervisor")
console = Console()


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class SubTask:
    """A single sub-task delegated to a specialist sub-agent."""

    name: str
    description: str
    agent_role: str
    tools: list[str] = field(default_factory=lambda: ["read", "write", "search"])


@dataclass
class SubAgentResult:
    """Output from a single sub-agent."""

    task_name: str
    summary: str  # Compressed summary, not full transcript
    confidence: float = 1.0


@dataclass
class GradeResult:
    """Output from the grading agent."""

    passed: bool
    overall_score: float  # 0.0 – 1.0
    criteria_scores: dict[str, float] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    critical_failure: bool = False


# ---------------------------------------------------------------------------
# Provider-agnostic Agent
# ---------------------------------------------------------------------------

class Agent:
    """Calls an LLM through any supported provider."""

    def __init__(
        self,
        model: str,
        system_prompt: str,
        api_key: str,
        provider: str = "deepseek",
        base_url: Optional[str] = None,
    ):
        self.model = model
        self.system_prompt = system_prompt
        self.api_key = api_key
        self.provider = provider
        self.base_url = base_url or PROVIDER_BASE_URL.get(provider)

    def run(self, messages: list[dict], max_tokens: int = 16_384) -> str:
        """Send messages and return the text response."""
        if self.provider == "anthropic":
            return self._call_anthropic(messages, max_tokens)
        elif self.provider in ("openai", "deepseek"):
            return self._call_openai_compatible(messages, max_tokens)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

    def _call_anthropic(self, messages: list[dict], max_tokens: int) -> str:
        from anthropic import Anthropic
        client = Anthropic(api_key=self.api_key)
        response = client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=self.system_prompt,
            messages=messages,
        )
        return response.content[0].text

    def _call_openai_compatible(self, messages: list[dict], max_tokens: int) -> str:
        from openai import OpenAI
        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        full_messages = [{"role": "system", "content": self.system_prompt}, *messages]
        response = client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            messages=full_messages,
        )
        return response.choices[0].message.content or ""


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

SUPERVISOR_DECOMPOSITION_SYSTEM = """\
You are a **Supervisor Agent** responsible for decomposing a user's goal into
well-defined sub-tasks and assigning each to a specialist sub-agent.

Rules:
  1. Break the goal into 2–4 sub-tasks that can be executed independently.
  2. Each sub-task must have a clear name, description, and agent role.
  3. Sub-tasks should be non-overlapping — no two sub-agents should
     research the same aspect.
  4. If the task is simple enough for one agent, return a single sub-task.
  5. Name sub-tasks clearly (e.g. "research_competitors", "draft_proposal").

Respond with valid JSON **only**:

{
  "task": "Brief restatement of the original goal",
  "complexity": "low|medium|high",
  "sub_tasks": [
    {
      "name": "subtask_name",
      "description": "What this sub-agent should do",
      "agent_role": "researcher|coder|writer|analyst|reviewer",
      "tools": ["read", "write", "search"]
    }
  ]
}
"""

SUBAGENT_SYSTEM = """\
You are a specialist **{role}** sub-agent working under a supervisor.

Your task: {description}

Instructions:
  1. Focus ONLY on your assigned sub-task.
  2. Be thorough but concise.
  3. Return a COMPRESSED SUMMARY of your findings — not a full transcript.
     The supervisor has limited context, so be precise and structured.
  4. Include specific data points, facts, and insights where relevant.

Respond with valid JSON **only**:

{
  "task_name": "{task_name}",
  "summary": "Your compressed findings here...",
  "confidence": 0.95
}
"""

SUPERVISOR_SYNTHESIS_SYSTEM = """\
You are a **Supervisor Agent** responsible for synthesizing outputs from
multiple specialist sub-agents into a cohesive final deliverable.

Goal: {goal}

Sub-agent results:
{subagent_results}

Instructions:
  1. Synthesize findings from all sub-agents into a unified narrative.
  2. Cross-reference: note where sub-agent findings support or contradict
     each other.
  3. Fill in any gaps the sub-agents left open with your own reasoning.
  4. Structure the output with clear sections, headings, and actionable
     conclusions.
  5. Produce polished, publication-ready output.

Produce a comprehensive final deliverable.
"""

GRADER_SYSTEM = """\
You are an impartial **Grading Agent** that evaluates the quality of an AI
agent's output against a defined rubric.

Your role is critical: you are a SEPARATE model instance that applies
someone else's criteria. Be strict and honest.

Rubric:
{rubric}

Goal: {goal}

Output to evaluate:
{output}

Evaluate each criterion from the rubric independently.
Respond with valid JSON **only**:

{{
  "overall_score": 0.85,
  "criteria_scores": {{
    "accuracy": 0.9,
    "completeness": 0.8,
    "clarity": 0.85,
    "actionability": 0.75,
    "format": 0.95
  }},
  "passed": true,
  "failures": ["Any specific failure points — leave empty if passed"],
  "suggestions": ["Specific improvements for revision"],
  "critical_failure": false
}}
"""


# ---------------------------------------------------------------------------
# Helper: parse JSON from LLM responses
# ---------------------------------------------------------------------------

def _parse_json(raw: str) -> dict:
    """Extract JSON from an LLM response, handling markdown fences."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        if len(lines) > 1:
            cleaned = "\n".join(lines[1:])
        cleaned = cleaned.rsplit("```", 1)[0]
    return json.loads(cleaned.strip())


# ---------------------------------------------------------------------------
# Supervisor with Outcomes Grading orchestrator
# ---------------------------------------------------------------------------

class SupervisorOutcomes:
    """Orchestrates the Supervisor → Sub-agents → Synthesis → Grade loop."""

    def __init__(self, config: SupervisorConfig):
        self.config = config
        api_key = resolve_api_key(config.provider, config.api_key)

        agent_kwargs = dict(
            api_key=api_key,
            provider=config.provider,
            base_url=config.base_url,
        )

        # Supervisor uses the model specified for the role (default: deepseek-chat)
        self.supervisor_decomp = Agent(
            model=config.supervisor_model,
            system_prompt=SUPERVISOR_DECOMPOSITION_SYSTEM,
            **agent_kwargs,
        )
        self.supervisor_synth = Agent(
            model=config.supervisor_model,
            system_prompt="",  # filled dynamically per call
            **agent_kwargs,
        )

        # Sub-agents use their own model (can be cheaper/faster)
        self.subagent_kwargs = {
            **agent_kwargs,
            "model": config.subagent_model,
        }

        # Grader uses its own model (separate from the working agent)
        self.grader = Agent(
            model=config.grader_model,
            system_prompt="",  # filled dynamically
            **agent_kwargs,
        )

        self.history: list[dict] = []
        self.revision_count = 0

    # ------------------------------------------------------------------
    # Step 1: Decompose
    # ------------------------------------------------------------------

    def decompose(self, goal: str) -> tuple[str, list[SubTask]]:
        """Supervisor decomposes the goal into sub-tasks."""
        console.print(Panel(f"[bold blue]🔀 Supervisor: Decomposing[/]\n\n{goal}", title="Step 1"))

        raw = self.supervisor_decomp.run([
            {"role": "user", "content": f"Decompose this goal into sub-tasks:\n\n{goal}"}
        ])
        data = _parse_json(raw)

        sub_tasks = [
            SubTask(
                name=t["name"],
                description=t["description"],
                agent_role=t.get("agent_role", "researcher"),
                tools=t.get("tools", ["read", "write", "search"]),
            )
            for t in data.get("sub_tasks", [])
        ]

        complexity = data.get("complexity", "medium")
        console.print(f"  [dim]Complexity: {complexity} → {len(sub_tasks)} sub-task(s)[/dim]")
        for st in sub_tasks:
            console.print(f"  [cyan]  ✓ {st.name}[/] — {st.description[:80]}…")

        return complexity, sub_tasks

    # ------------------------------------------------------------------
    # Step 2: Execute sub-agents (parallel)
    # ------------------------------------------------------------------

    def execute_subagents(self, goal: str, sub_tasks: list[SubTask]) -> list[SubAgentResult]:
        """Run sub-agents in parallel, each returning a compressed summary."""
        console.print(
            Panel(
                f"[bold yellow]⚡ Executing {len(sub_tasks)} Sub-Agent(s)[/]",
                title="Step 2",
            )
        )

        def run_subagent(task: SubTask) -> SubAgentResult:
            agent = Agent(
                system_prompt=SUBAGENT_SYSTEM.format(
                    role=task.agent_role,
                    description=task.description,
                    task_name=task.name,
                ),
                **self.subagent_kwargs,
            )
            prompt = (
                f"Goal: {goal}\n\n"
                f"Your assigned sub-task: {task.name}\n\n"
                f"Description: {task.description}\n\n"
                f"Produce your compressed findings."
            )
            raw = agent.run([{"role": "user", "content": prompt}])
            data = _parse_json(raw)
            return SubAgentResult(
                task_name=data.get("task_name", task.name),
                summary=data.get("summary", raw),
                confidence=data.get("confidence", 1.0),
            )

        results: list[SubAgentResult] = []
        with ThreadPoolExecutor(max_workers=self.config.max_subagents) as pool:
            futures = {pool.submit(run_subagent, t): t for t in sub_tasks}
            for future in as_completed(futures):
                task = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    preview = result.summary[:100].replace("\n", " ")
                    console.print(
                        f"  [green]✓[/] {result.task_name}: {preview}… "
                        f"(confidence: {result.confidence:.2f})"
                    )
                except Exception as e:
                    console.print(f"  [red]✗[/] {task.name}: {e}")
                    results.append(SubAgentResult(
                        task_name=task.name,
                        summary=f"Error: {e}",
                        confidence=0.0,
                    ))

        return results

    # ------------------------------------------------------------------
    # Step 3: Synthesize
    # ------------------------------------------------------------------

    def synthesize(self, goal: str, results: list[SubAgentResult]) -> str:
        """Supervisor synthesises sub-agent outputs into a final deliverable."""
        console.print(
            Panel("[bold green]📝 Supervisor: Synthesizing[/]", title="Step 3")
        )

        # Build compressed context from sub-agent summaries
        agent_context = "\n\n".join(
            f"--- {r.task_name} (confidence: {r.confidence:.2f}) ---\n{r.summary}"
            for r in results
        )

        self.supervisor_synth.system_prompt = SUPERVISOR_SYNTHESIS_SYSTEM.format(
            goal=goal,
            subagent_results=agent_context,
        )

        raw = self.supervisor_synth.run([
            {"role": "user", "content": (
                f"Synthesize the following sub-agent results into a cohesive deliverable "
                f"addressing the goal: {goal}\n\n{agent_context}"
            )}
        ])

        console.print(f"[dim]  Synthesis complete ({len(raw)} chars)[/]")
        return raw

    # ------------------------------------------------------------------
    # Step 4: Grade
    # ------------------------------------------------------------------

    def grade(self, goal: str, output: str) -> GradeResult:
        """Grading agent evaluates output against the rubric."""
        console.print(
            Panel("[bold magenta]📊 Grading Output[/]", title="Step 4")
        )

        self.grader.system_prompt = GRADER_SYSTEM.format(
            rubric=self.config.rubric,
            goal=goal,
            output=output,
        )

        raw = self.grader.run([
            {"role": "user", "content": (
                f"Goal: {goal}\n\n"
                f"Output:\n{output[:8000]}\n\n"
                f"Evaluate this output against the rubric."
            )}
        ])
        data = _parse_json(raw)

        grade = GradeResult(
            passed=data.get("passed", False),
            overall_score=data.get("overall_score", 0.0),
            criteria_scores=data.get("criteria_scores", {}),
            failures=data.get("failures", []),
            suggestions=data.get("suggestions", []),
            critical_failure=data.get("critical_failure", False),
        )

        # Display grade
        status = "✅ PASSED" if grade.passed else "🔄 FAILED"
        console.print(f"  {status} — Overall: {grade.overall_score:.2f}")

        if grade.criteria_scores:
            table = Table(title="Criteria Scores")
            table.add_column("Criterion", style="cyan")
            table.add_column("Score", style="yellow")
            for criterion, score in grade.criteria_scores.items():
                table.add_row(criterion, f"{score:.2f}")
            console.print(table)

        for failure in grade.failures:
            console.print(f"  [red]✗ {failure}[/]")
        for suggestion in grade.suggestions:
            console.print(f"  [dim]💡 {suggestion}[/]")

        return grade

    # ------------------------------------------------------------------
    # Revision loop
    # ------------------------------------------------------------------

    def revise_output(self, goal: str, output: str, grade: GradeResult) -> str:
        """Revised the output based on grading feedback."""
        console.print(Rule(f"[yellow]🔄 Revision {self.revision_count + 1}/{self.config.max_revisions}[/]"))

        revision_prompt = (
            f"Original goal: {goal}\n\n"
            f"Your previous output:\n{output}\n\n"
            f"Grading feedback:\n"
            f"- Overall score: {grade.overall_score:.2f}\n"
        )
        if grade.failures:
            revision_prompt += f"- Failures: {', '.join(grade.failures)}\n"
        if grade.suggestions:
            revision_prompt += f"- Suggestions: {', '.join(grade.suggestions)}\n"
        revision_prompt += (
            "\nRevise the output to address all failures and suggestions. "
            "Keep what worked, fix what didn't. Produce a polished final version."
        )

        self.supervisor_synth.system_prompt = SUPERVISOR_SYNTHESIS_SYSTEM.format(
            goal=goal,
            subagent_results="(revision pass — see previous context)",
        )

        revised = self.supervisor_synth.run([
            {"role": "user", "content": revision_prompt}
        ])

        console.print(f"[dim]  Revision complete ({len(revised)} chars)[/]")
        return revised

    # ------------------------------------------------------------------
    # Full run
    # ------------------------------------------------------------------

    def run(self, goal: str) -> dict[str, Any]:
        """Execute the full Supervisor → Sub-agents → Synthesis → Grade loop."""
        info = (
            f"Provider: {self.config.provider}  |  "
            f"Supv: {self.config.supervisor_model}  |  "
            f"Sub: {self.config.subagent_model}  |  "
            f"Grader: {self.config.grader_model}"
        )
        console.rule(f"[bold green]Supervisor+Outcomes Run[/]: {goal[:60]}…\n{info}")
        start = time.time()

        # 1. Decompose
        complexity, sub_tasks = self.decompose(goal)

        # Simple tasks: skip sub-agents, go straight to synthesis
        if complexity == "low" and len(sub_tasks) <= 1:
            console.print("[bold]→ Low complexity: direct synthesis (no sub-agents)[/]")
            self.supervisor_synth.system_prompt = SUPERVISOR_SYNTHESIS_SYSTEM.format(
                goal=goal,
                subagent_results="(no sub-agents — direct response)",
            )
            final_output = self.supervisor_synth.run([
                {"role": "user", "content": f"Provide a comprehensive answer to: {goal}"}
            ])
            elapsed = time.time() - start
            return {
                "provider": self.config.provider,
                "goal": goal,
                "route": "direct",
                "complexity": complexity,
                "final_output": final_output,
                "elapsed_seconds": round(elapsed, 2),
                "subagent_count": 0,
                "revisions": 0,
            }

        # 2. Execute sub-agents
        results = self.execute_subagents(goal, sub_tasks)

        # 3. Synthesize
        final_output = self.synthesize(goal, results)

        # 4. Grade and revise loop
        final_grade = None
        for attempt in range(self.config.max_revisions + 1):
            self.revision_count = attempt
            grade = self.grade(goal, final_output)

            self.history.append({
                "attempt": attempt + 1,
                "passed": grade.passed,
                "overall_score": grade.overall_score,
                "critical_failure": grade.critical_failure,
                "failures": grade.failures,
            })

            if grade.passed and not grade.critical_failure:
                final_grade = grade
                console.print("\n[bold green]✓ Quality threshold met![/]")
                break

            if attempt < self.config.max_revisions:
                final_output = self.revise_output(goal, final_output, grade)
            else:
                final_grade = grade
                console.print(
                    f"\n[yellow]Max revisions reached. Delivering best available.[/]"
                )

        elapsed = time.time() - start

        # Save output
        output_dir = Path(self.config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        report_path = output_dir / f"supervisor_{timestamp}.md"
        report_path.write_text(final_output)

        summary = {
            "provider": self.config.provider,
            "goal": goal,
            "complexity": complexity,
            "sub_tasks": [{"name": t.name, "role": t.agent_role} for t in sub_tasks],
            "subagent_count": len(results),
            "revisions": self.revision_count,
            "final_score": final_grade.overall_score if final_grade else 0.0,
            "passed": final_grade.passed if final_grade else False,
            "elapsed_seconds": round(elapsed, 2),
            "history": self.history,
        }
        meta_path = output_dir / f"supervisor_{timestamp}.json"
        meta_path.write_text(json.dumps(summary, indent=2))

        console.print(f"\n[dim]Report saved to {report_path}[/]")
        console.print(f"[dim]Metadata saved to {meta_path}[/]")

        console.rule("[bold green]Final Output[/]")
        console.print(final_output)
        console.rule("[bold green]Done[/]")

        return {**summary, "final_output": final_output}
