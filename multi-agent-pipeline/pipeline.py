"""
Adaptive Multi-Agent Pipeline
==============================

A four-stage agentic workflow that intelligently routes tasks:

  1. Intent Router   — classifies complexity, routes simple tasks directly
  2. Parallel Workers — fan-out to specialized sub-agents (research domains)
  3. Supervisor       — evaluates outputs, identifies gaps, routes revisions
  4. Synthesis Agent  — aggregates all outputs into a cohesive deliverable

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
from rich.progress import Progress, SpinnerColumn, TextColumn

from config import (
    PipelineConfig,
    resolve_api_key,
    PROVIDER_BASE_URL,
    COMPLEXITY_KEYWORDS,
    DEFAULT_RESEARCH_DOMAINS,
)

logger = logging.getLogger("pipeline")
console = Console()


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class RouteDecision:
    """Output from the Intent Router."""

    complexity: float  # 0.0 (simple) → 1.0 (complex)
    reasoning: str
    route: str  # "direct" | "fan_out" | "single_worker"
    domains: list[str] = field(default_factory=list)
    task_decomposition: list[str] = field(default_factory=list)


@dataclass
class WorkerResult:
    """Output from a single parallel research worker."""

    domain: str
    content: str
    sources: list[str] = field(default_factory=list)
    confidence: float = 1.0


@dataclass
class SupervisorVerdict:
    """Evaluation from the Supervisor after reviewing worker outputs."""

    passed: bool
    score: float  # 0.0 – 1.0
    gaps: list[str] = field(default_factory=list)
    additional_domains: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Provider-agnostic Agent
# ---------------------------------------------------------------------------

class Agent:
    """Calls an LLM through any supported provider.

    Supported providers:
      - ``deepseek``   → DeepSeek V4 Pro (default, OpenAI-compatible)
      - ``anthropic``  → Claude models (Anthropic SDK)
      - ``openai``     → GPT models (OpenAI SDK)
    """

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

ROUTER_SYSTEM = """\
You are an **Intent Router** agent for an adaptive AI pipeline. Your job is to
analyze a user's task and determine:

1. **complexity** (0.0–1.0): How complex is this task?
   - <0.3: simple question or lookup (route to DIRECT answer)
   - 0.3–0.6: moderately complex (route to SINGLE specialized worker)
   - >0.6: highly complex, multi-faceted task (route to FULL pipeline with
     parallel fan-out)

2. **domains**: Which research domains apply?
   Choose from: academic, industry, news, technical, market, legal, financial,
   creative, scientific, strategic

3. **task_decomposition**: Break the goal into 3–5 sub-questions that workers
   should investigate.

Respond with valid JSON **only**:

{
  "complexity": 0.75,
  "reasoning": "Brief explanation of routing decision",
  "route": "fan_out",
  "domains": ["industry", "news", "technical"],
  "task_decomposition": ["Sub-question 1", "Sub-question 2", "Sub-question 3"]
}
"""

WORKER_SYSTEM = """\
You are a specialized **Research Worker** agent focused on {domain} analysis.
Your job is to investigate one aspect of a larger research task.

Context:
- Goal: {goal}
- Your domain: {domain}
- Sub-questions to address: {sub_questions}

Produce a thorough, well-structured analysis from the {domain} perspective.
Include specific findings, data points, and insights. Be precise and
evidence-based.

Respond with valid JSON **only**:

{
  "domain": "{domain}",
  "content": "Your detailed analysis here...",
  "sources": ["relevant sources or references"],
  "confidence": 0.85
}
"""

SUPERVISOR_SYSTEM = """\
You are a **Supervisor** agent reviewing outputs from parallel research workers.
Your job is to evaluate whether the combined results adequately address the
original goal.

Goal: {goal}

For each worker output, assess:
1. Does it contribute meaningful, relevant information?
2. Are there gaps — topics the goal requires but no worker addressed?
3. Is any output low-quality, vague, or incorrect?

Respond with valid JSON **only**:

{
  "passed": true,
  "score": 0.92,
  "gaps": ["Any missing topics or unanswered questions"],
  "additional_domains": ["Extra domains to investigate if gaps exist"],
  "suggestions": ["Specific improvements for the synthesis stage"]
}
"""

SYNTHESIS_SYSTEM = """\
You are a **Synthesis Agent**. Your job is to combine all research worker
outputs, supervisor feedback, and the original goal into a cohesive,
well-structured final deliverable.

Goal: {goal}

Instructions:
1. Synthesize findings across all domains into a unified narrative
2. Address any gaps identified by the Supervisor
3. Structure the output with clear sections, headings, and bullet points
4. Cite which domain contributed each insight
5. End with actionable recommendations or conclusions

Produce polished, publication-ready output. Be comprehensive but concise.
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
# Adaptive Pipeline orchestrator
# ---------------------------------------------------------------------------

class AdaptivePipeline:
    """Orchestrates the Router → Workers → Supervisor → Synthesis pipeline."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        api_key = resolve_api_key(config.provider, config.api_key)

        agent_kwargs = dict(
            api_key=api_key,
            provider=config.provider,
            base_url=config.base_url,
        )

        self.router = Agent(
            model=config.router_model,
            system_prompt=ROUTER_SYSTEM,
            **agent_kwargs,
        )
        self.supervisor_agent = Agent(
            model=config.supervisor_model,
            system_prompt=SUPERVISOR_SYSTEM,
            **agent_kwargs,
        )
        self.synthesis = Agent(
            model=config.synthesis_model,
            system_prompt=SYNTHESIS_SYSTEM,
            **agent_kwargs,
        )
        self.agent_kwargs = agent_kwargs

        self.results: list[WorkerResult] = []
        self.history: list[dict] = []

    # ------------------------------------------------------------------
    # Step 1: Route
    # ------------------------------------------------------------------

    def route(self, goal: str) -> RouteDecision:
        """Classify the task and decide how to handle it."""
        console.print(Panel(f"[bold blue]🔀 Routing[/]\n\n{goal}", title="Step 1"))

        # Fast-path: keyword-based pre-check
        goal_lower = goal.lower()
        simple_patterns = ["what is", "who is", "when was", "define", "how many"]
        for pattern in simple_patterns:
            if goal_lower.startswith(pattern) and not any(
                kw in goal_lower for kw in COMPLEXITY_KEYWORDS
            ):
                console.print("[dim]  ⚡ Fast-path: simple question → direct answer[/]")
                return RouteDecision(
                    complexity=0.1,
                    reasoning="Fast-path: simple query pattern detected",
                    route="direct",
                )

        # LLM-based routing
        raw = self.router.run([
            {"role": "user", "content": f"Task: {goal}\n\nRoute this task."}
        ])
        data = _parse_json(raw)

        decision = RouteDecision(
            complexity=data.get("complexity", 0.5),
            reasoning=data.get("reasoning", ""),
            route=data.get("route", "fan_out"),
            domains=data.get("domains", DEFAULT_RESEARCH_DOMAINS[:3]),
            task_decomposition=data.get("task_decomposition", []),
        )

        route_icon = {"direct": "→", "single_worker": "👤", "fan_out": "🔀"}
        console.print(
            f"[dim]  {route_icon.get(decision.route, '?')} "
            f"Complexity: {decision.complexity:.2f} → {decision.route}[/dim]"
        )
        if decision.domains:
            console.print(f"[dim]  📚 Domains: {', '.join(decision.domains)}[/dim]")

        return decision

    # ------------------------------------------------------------------
    # Step 2: Execute (parallel fan-out)
    # ------------------------------------------------------------------

    def execute_workers(
        self, goal: str, decision: RouteDecision
    ) -> list[WorkerResult]:
        """Run parallel research workers across domains."""
        if decision.route == "direct":
            console.print("[dim]  ⏩ Skipping workers — direct answer path[/]")
            return []

        domains = decision.domains or DEFAULT_RESEARCH_DOMAINS[:3]
        sub_qs = decision.task_decomposition or [goal]

        console.print(
            Panel(
                f"[bold yellow]⚡ Parallel Workers[/]\n\n"
                f"Domains: {', '.join(domains)}",
                title="Step 2",
            )
        )

        def run_worker(domain: str) -> WorkerResult:
            worker = Agent(
                model=self.config.worker_model,
                system_prompt=WORKER_SYSTEM.format(
                    domain=domain,
                    goal=goal,
                    sub_questions="\n".join(f"- {q}" for q in sub_qs),
                ),
                **self.agent_kwargs,
            )
            prompt = (
                f"Research goal: {goal}\n\n"
                f"Your domain: {domain}\n\n"
                f"Sub-questions:\n" + "\n".join(f"- {q}" for q in sub_qs)
            )
            raw = worker.run([{"role": "user", "content": prompt}])
            data = _parse_json(raw)
            return WorkerResult(
                domain=data.get("domain", domain),
                content=data.get("content", raw),
                sources=data.get("sources", []),
                confidence=data.get("confidence", 1.0),
            )

        results: list[WorkerResult] = []
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            tasks = {
                progress.add_task(f"[cyan]{d}[/]", total=None): d
                for d in domains
            }

            with ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
                futures = {pool.submit(run_worker, d): d for d in domains}
                for future in as_completed(futures):
                    domain = futures[future]
                    try:
                        result = future.result()
                        results.append(result)
                        preview = result.content[:100].replace("\n", " ")
                        console.print(
                            f"  [green]✓[/] {result.domain}: {preview}… "
                            f"(confidence: {result.confidence:.2f})"
                        )
                    except Exception as e:
                        console.print(f"  [red]✗[/] {domain}: {e}")
                        results.append(WorkerResult(
                            domain=domain,
                            content=f"Error: {e}",
                            confidence=0.0,
                        ))
                    # Mark completed
                    for tid, d in tasks.items():
                        if d == domain:
                            progress.update(tid, visible=False)

        self.results = results
        return results

    # ------------------------------------------------------------------
    # Step 3: Supervise
    # ------------------------------------------------------------------

    def supervise(self, goal: str, results: list[WorkerResult]) -> SupervisorVerdict:
        """Review worker outputs and identify gaps."""
        console.print(
            Panel("[bold magenta]🔍 Supervising[/]", title="Step 3")
        )

        # Build context from all worker outputs
        worker_summaries = []
        for r in results:
            worker_summaries.append(
                f"--- {r.domain} (confidence: {r.confidence:.2f}) ---\n"
                f"{r.content[:1000]}\n"
            )

        raw = self.supervisor_agent.run([
            {
                "role": "user",
                "content": (
                    f"Goal: {goal}\n\n"
                    f"Worker Outputs:\n{''.join(worker_summaries)}\n\n"
                    "Evaluate these results against the goal."
                ),
            }
        ])
        data = _parse_json(raw)

        verdict = SupervisorVerdict(
            passed=data.get("passed", True),
            score=data.get("score", 0.8),
            gaps=data.get("gaps", []),
            additional_domains=data.get("additional_domains", []),
            suggestions=data.get("suggestions", []),
        )

        status = "✅" if verdict.passed else "🔄"
        console.print(f"  {status} Score: {verdict.score:.2f}")
        for gap in verdict.gaps:
            console.print(f"  [red]🕳  Gap: {gap}[/red]")
        for sug in verdict.suggestions:
            console.print(f"  [dim]💡 {sug}[/dim]")

        return verdict

    # ------------------------------------------------------------------
    # Step 4: Synthesize
    # ------------------------------------------------------------------

    def synthesize(
        self, goal: str, results: list[WorkerResult], verdict: SupervisorVerdict
    ) -> str:
        """Combine all outputs into a final deliverable."""
        console.print(
            Panel("[bold green]📝 Synthesizing[/]", title="Step 4")
        )

        all_content = []
        for r in results:
            all_content.append(
                f"## {r.domain.upper()} FINDINGS\n"
                f"(Confidence: {r.confidence:.2f})\n\n"
                f"{r.content}\n"
            )

        context = (
            f"Research Findings:\n\n{''.join(all_content)}\n\n"
            f"Supervisor Feedback:\n"
            f"- Score: {verdict.score:.2f}\n"
        )
        if verdict.gaps:
            context += f"- Gaps to address: {', '.join(verdict.gaps)}\n"
        if verdict.suggestions:
            context += f"- Suggestions: {', '.join(verdict.suggestions)}\n"

        raw = self.synthesis.run([
            {
                "role": "user",
                "content": context,
            }
        ])

        console.print(f"[dim]  Synthesis complete ({len(raw)} chars)[/]")
        return raw

    # ------------------------------------------------------------------
    # Full run
    # ------------------------------------------------------------------

    def run(self, goal: str) -> dict[str, Any]:
        """Execute the full Router → Workers → Supervisor → Synthesis pipeline."""
        info = f"Provider: {self.config.provider}  |  Model: {self.config.router_model}"
        console.rule(f"[bold green]Pipeline Run[/]: {goal[:60]}…\n{info}")
        start = time.time()

        # 1. Route
        decision = self.route(goal)

        # Direct path for simple queries
        if decision.route == "direct" and decision.complexity < self.config.complexity_threshold:
            console.print("[bold]→ Direct answer (simple query)[/]")
            raw = self.synthesis.run([
                {"role": "user", "content": f"Answer this question comprehensively: {goal}"}
            ])
            final_output = raw
            elapsed = time.time() - start
            return {
                "provider": self.config.provider,
                "goal": goal,
                "route": "direct",
                "complexity": decision.complexity,
                "final_output": final_output,
                "elapsed_seconds": round(elapsed, 2),
                "worker_count": 0,
                "iterations": 0,
            }

        # Full pipeline with optional supervisor loop
        final_output = ""
        verdict = None

        for iteration in range(1, self.config.max_iterations + 1):
            console.print(
                f"\n[bold]─── Pipeline Iteration {iteration}"
                f"/{self.config.max_iterations} ───[/]"
            )

            # 2. Execute parallel workers
            results = self.execute_workers(goal, decision)

            # 3. Supervise
            verdict = self.supervise(goal, results)

            # Log to history
            self.history.append({
                "iteration": iteration,
                "verdict": {
                    "passed": verdict.passed,
                    "score": verdict.score,
                    "gaps": verdict.gaps,
                },
                "worker_count": len(results),
            })

            if verdict.passed and verdict.score >= 0.7:
                # 4. Synthesize
                final_output = self.synthesize(goal, results, verdict)
                console.print("\n[bold green]✓ Pipeline complete![/]")
                break

            if iteration < self.config.max_iterations:
                console.print(
                    f"\n[yellow]↻ Adding {len(verdict.additional_domains)} "
                    f"additional domain(s) and retrying…[/]"
                )
                decision.domains.extend(verdict.additional_domains)
                decision.domains = list(dict.fromkeys(decision.domains))  # dedupe
            else:
                console.print(
                    f"\n[yellow]Max iterations reached. Synthesizing best available.[/]"
                )
                final_output = self.synthesize(goal, results, verdict)

        elapsed = time.time() - start

        # Save output
        output_dir = Path(self.config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Save synthesis
        report_path = output_dir / f"pipeline_{timestamp}.md"
        report_path.write_text(final_output)

        # Save JSON metadata
        summary = {
            "provider": self.config.provider,
            "goal": goal,
            "route": decision.route,
            "complexity": decision.complexity,
            "domains": decision.domains,
            "iterations": len(self.history),
            "final_score": verdict.score if verdict else 0.0,
            "passed": verdict.passed if verdict else False,
            "elapsed_seconds": round(elapsed, 2),
            "history": self.history,
        }
        meta_path = output_dir / f"pipeline_{timestamp}.json"
        meta_path.write_text(json.dumps(summary, indent=2))

        console.print(f"\n[dim]Report saved to {report_path}[/]")
        console.print(f"[dim]Metadata saved to {meta_path}[/]")

        # Print final output
        console.rule("[bold green]Final Output[/]")
        console.print(final_output)
        console.rule("[bold green]Done[/]")

        return {**summary, "final_output": final_output}
