# Multi-Agent Supervisor

> 📁 Part of [ai-workflows](https://github.com/TheRealVincentSordo/ai-workflows) — a collection of production-ready AI workflow implementations.  
> 🏆 July 24, 2026 Best Workflow Pick

A production-ready implementation of the **Planner → Executor → Critic** agentic workflow — **provider-agnostic, defaults to DeepSeek V4 Pro**.

Works with **DeepSeek V4 Pro**, **Anthropic Claude**, **OpenAI GPT**, or **any OpenAI-compatible API** (local LLMs, Ollama, etc.).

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

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
```

### 2. Set your API key

Choose your provider:

```bash
# DeepSeek V4 Pro (default)
export DEEPSEEK_API_KEY="sk-..."

# Anthropic
export ANTHROPIC_API_KEY="sk-ant-..."

# OpenAI
export OPENAI_API_KEY="sk-..."
```

### 3. Run

```bash
# DeepSeek V4 Pro (default)
python run.py "Write a customer-facing changelog from these bullet points"

# Anthropic
python run.py --provider anthropic "Write a detailed analysis of our Q2 metrics"

# OpenAI
python run.py --provider openai "Summarize these research papers"

# Any OpenAI-compatible API (Ollama, local LLM, etc.)
python run.py --provider openai --base-url http://localhost:11434/v1 "Hello"
```

Or load a task from a file:

```bash
python run.py --task-file prompts/my_task.txt
```

## Supported Providers

| Provider   | `--provider`    | Env var              | Default model      | Notes                              |
|------------|-----------------|----------------------|--------------------|-------------------------------------|
| DeepSeek   | `deepseek`      | `DEEPSEEK_API_KEY`   | `deepseek-chat`    | **Default** — DeepSeek V4 Pro, OpenAI-compatible |
| Anthropic  | `anthropic`     | `ANTHROPIC_API_KEY`  | `claude-opus-4`    | Best reasoning depth for complex tasks |
| OpenAI     | `openai`        | `OPENAI_API_KEY`     | `gpt-4o`           | Native OpenAI API                   |
| Custom     | `openai`        | `OPENAI_API_KEY`     | —                  | Pass `--base-url` for local LLMs    |

Each agent role can use a different model:

```bash
python run.py --provider openai \
  --planner-model gpt-4o \
  --executor-model gpt-4o-mini \
  --critic-model gpt-4o \
  "Draft a product roadmap"
```

## Examples

```bash
# DeepSeek — research synthesis
python run.py --provider deepseek \
  "Summarize the key findings from these Q2 analyst reports"

# OpenAI — content generation
python run.py --provider openai \
  --planner-model gpt-4o --critic-model gpt-4o \
  "Write a one-page executive summary of the AI industry trends in 2026"

# Anthropic — highest-quality reasoning (recommended for complex tasks)
python run.py \
  "Analyze the attached sales data and produce a report with 3 key recommendations"

# Custom local LLM
python run.py --provider openai --base-url http://localhost:8000/v1 \
  "Generate a report from the data folder"
```

## Configuration

All configuration lives in `config.py`. Key options:

| Option          | Default (Anthropic) | Description                               |
|-----------------|---------------------|-------------------------------------------|
| `provider`      | `anthropic`         | LLM provider to use                       |
| `planner_model` | provider default    | Model used by the Planner                 |
| `executor_model`| provider default    | Model used by the Executor                |
| `critic_model`  | provider default    | Model used by the Critic                  |
| `max_iterations`| `3`                 | Maximum revision loops before forcing      |
| `base_url`      | `None`              | Custom API base for OpenAI-compatible APIs |
| `output_dir`    | `./output`          | Where run reports (JSON) are saved        |

## Why This Pattern?

| Factor             | Why it wins |
|--------------------|------------|
| **Proven**         | Anthropic's Agent SDK scored highest on multi-agent supervisor tasks — 2/3 runs completed without human intervention |
| **Self-correcting**| The Critic catches errors and drives revision, solving the #1 trust issue in production AI |
| **Broad applicability**| Code review, content generation, research synthesis, data pipelines, customer support |
| **Provider-agnostic**| Same workflow, any model — Anthropic for reasoning depth, DeepSeek for cost, OpenAI for speed |
| **Transparent**    | Every critique and revision is logged — you see exactly what changed and why |

## Output

Each run produces a JSON report in `./output/` with:
- Full task decomposition from the Planner
- All task outputs from the Executor
- Each Critique with scores, issues, and suggestions
- Provider and model metadata
- Timing information

## Adding a New Provider

The `Agent` class in `supervisor.py` dispatches on `self.provider`. To add a new one:

1. Add the provider name to the `Provider` type in `config.py`
2. Add its env-var name and default model to the lookup dicts
3. Add a `_call_<provider>()` method in the `Agent` class
4. Wire it in `run()`

That's it — the entire Supervisor orchestrator stays unchanged.

## References

- [Building Effective Agents — Anthropic](https://www.anthropic.com/engineering/building-effective-agents)
- [OpenAI vs Anthropic vs Google Agent SDK — TensAI](https://blog.stackademic.com/openai-vs-anthropic-vs-google-agent-sdk-the-brutal-truth-981200082684)
- [AI Is Moving Beyond Chat — AIViewer](https://aiviewer.ai/guides/ai-workflow-shift-openai-anthropic-google-2026/)

## License

MIT
