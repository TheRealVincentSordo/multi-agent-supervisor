# Multi-Agent Supervisor

A production-ready implementation of the **Planner → Executor → Critic** agentic workflow, as recommended by Anthropic's engineering team and validated in the 2026 Agent SDK comparison.

## The Pattern

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│ Planner  │ ──→ │ Executor │ ──→ │  Critic  │
│          │     │          │     │          │
│ Decompose│     │ Complete │     │ Evaluate │
│ goal into│     │ sub-tasks│     │ & provide│
│ sub-tasks│     │ one-by-  │     │ feedback │
│          │     │ one      │     │          │
└──────────┘     └──────────┘     └──────────┘
                      ↑                │
                      │   (loop with   │
                      └──  revisions)  ┘
```

**Three specialized agents working in a self-correcting loop:**

1. **Planner** — Takes a high-level goal and decomposes it into a structured task graph with dependencies and success criteria.
2. **Executor** — Completes each sub-task sequentially, using previous outputs as context.
3. **Critic** — Reviews the completed work against the success criteria. If it fails, the loop revises; if it passes, the workflow finishes.

This is the single most impactful workflow pattern from the 2026 AI agent landscape. It's broadly applicable (content generation, code review, data analysis, research synthesis, customer support) and self-correcting by design.

## Why This Pattern?

| Factor | Why it wins |
|--------|------------|
| **Proven in practice** | Anthropic's Agent SDK scored highest on multi-agent supervisor tasks — 2/3 runs completed without human intervention |
| **Self-correcting** | The Critic catches errors and drives revision, solving the #1 trust issue in production AI |
| **Broad applicability** | Works for code review, content generation, research synthesis, data pipelines, customer support |
| **SDK-agnostic** | Implemented with the raw Anthropic API — swap models and protocols freely |
| **Transparent** | Every critique and revision is logged — you see exactly what changed and why |

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
```

### 2. Set your API key

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

### 3. Run

```bash
python run.py "Write a customer-facing changelog from these bullet points"
```

Or load a task from a file:

```bash
python run.py --task-file prompts/my_task.txt
```

## Examples

```bash
# Simple content generation
python run.py "Write a one-page executive summary of the AI industry trends in 2026"

# Analysis workflow
python run.py "Analyze the attached sales data and produce a report with 3 key recommendations"

# Research synthesis
python run.py --task-file prompts/research_question.md "Summarize the latest findings"
```

## Configuration

All configuration lives in `config.py`. Key options:

| Option | Default | Description |
|--------|---------|-------------|
| `planner_model` | `claude-opus-4-20260416` | Model used by the Planner |
| `executor_model` | `claude-opus-4-20260416` | Model used by the Executor |
| `critic_model` | `claude-opus-4-20260416` | Model used by the Critic |
| `max_iterations` | `3` | Maximum revision loops before forcing a result |
| `output_dir` | `./output` | Where run reports (JSON) are saved |

Pass overrides on the CLI:

```bash
python run.py --planner-model claude-sonnet-4-20260501 "My task"
```

## Output

Each run produces a JSON report in `./output/` with:
- Full task decomposition from the Planner
- All task outputs from the Executor
- Each Critique with scores, issues, and suggestions
- Timing information

## Extending

The agents are plain Anthropic API calls — easily swapped for OpenAI, Google, or local models:

1. Subclass `Agent` or replace the `run()` method
2. Update prompts in `supervisor.py`
3. Add MCP tool integration by connecting the Executor to MCP servers

## References

- [Building Effective Agents — Anthropic](https://www.anthropic.com/engineering/building-effective-agents)
- [OpenAI vs Anthropic vs Google Agent SDK — TensAI](https://blog.stackademic.com/openai-vs-anthropic-vs-google-agent-sdk-the-brutal-truth-981200082684)
- [AI Is Moving Beyond Chat — AIViewer](https://aiviewer.ai/guides/ai-workflow-shift-openai-anthropic-google-2026/)

## License

MIT
