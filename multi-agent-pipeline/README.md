# Adaptive Multi-Agent Pipeline

> 📁 Part of [ai-workflows](https://github.com/TheRealVincentSordo/ai-workflows) — a collection of production-ready AI workflow implementations.  
> 🏆 July 25, 2026 Best Workflow Pick

A production-ready implementation of the **Router → Parallel Workers → Supervisor → Synthesis** agentic workflow — **provider-agnostic, defaults to DeepSeek V4 Pro**.

Works with **DeepSeek V4 Pro**, **Anthropic Claude**, **OpenAI GPT**, or **any OpenAI-compatible API** (local LLMs, Ollama, etc.).

## The Pattern

```
                         ┌─────────────────────────────────────┐
                         │         🔀 Intent Router            │
                         │  (Classify complexity, route task)  │
                         └──────────┬──────────────────────────┘
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
              ┌──────────┐   ┌──────────┐   ┌──────────┐
              │  Worker  │   │  Worker  │   │  Worker  │  … (3–5 parallel)
              │ Academic │   │ Industry │   │   News   │
              └────┬─────┘   └────┬─────┘   └────┬─────┘
                   │              │              │
                   └──────────────┼──────────────┘
                                  ▼
                         ┌────────────────┐
                         │  🔍 Supervisor │
                         │ (Evaluate,     │
                         │  find gaps,    │
                         │  route back)   │
                         └───────┬────────┘
                                 ▼
                         ┌────────────────┐
                         │  📝 Synthesis  │
                         │ (Aggregate,    │
                         │  polish,       │
                         │  deliver)      │
                         └────────────────┘
```

**Four specialized agents in an adaptive pipeline:**

1. **Intent Router** — Classifies task complexity (simple → direct; moderate → single worker; complex → full pipeline). Uses keyword fast-path (<1ms) + LLM routing for ambiguous cases.
2. **Parallel Workers** — 3–5 specialized research agents fan out across domains (academic, industry, news, technical, market), each with independent context windows.
3. **Supervisor** — Evaluates all worker outputs, identifies gaps, routes additional research domains if needed. Loops up to 3 iterations.
4. **Synthesis Agent** — Aggregates all findings into a cohesive, publication-ready deliverable with cited sources.

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
```

### 2. Set your API key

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
# DeepSeek V4 Pro (default) — full pipeline
python run.py "Research the latest AI workflow trends and produce a comprehensive report"

# Simple query — automatically routes to direct answer (no workers spawned)
python run.py "What is the Model Context Protocol?"

# Custom research domains
python run.py --domains academic,legal,financial "Analyze AI regulation trends in 2026"

# Anthropic for reasoning-heavy tasks
python run.py --provider anthropic "Evaluate our competitive positioning"

# Any OpenAI-compatible API (local LLM)
python run.py --provider openai --base-url http://localhost:8000/v1 "Summarize this"
```

Or load a task from a file:

```bash
python run.py --task-file prompts/research_task.txt
```

## Supported Providers

| Provider   | `--provider`    | Env var              | Default model      | Notes                              |
|------------|-----------------|----------------------|--------------------|-------------------------------------|
| DeepSeek   | `deepseek`      | `DEEPSEEK_API_KEY`   | `deepseek-chat`    | **Default** — DeepSeek V4 Pro       |
| Anthropic  | `anthropic`     | `ANTHROPIC_API_KEY`  | `claude-opus-4`    | Best reasoning for complex analysis |
| OpenAI     | `openai`        | `OPENAI_API_KEY`     | `gpt-4o`           | Native OpenAI API                   |
| Custom     | `openai`        | `OPENAI_API_KEY`     | —                  | Pass `--base-url` for local LLMs    |

Each agent role can use a different model:

```bash
python run.py --provider openai \
  --router-model gpt-4o-mini \
  --worker-model gpt-4o \
  --supervisor-model gpt-4o \
  --synthesis-model gpt-4o \
  "Research AI trends"
```

## Examples

```bash
# DeepSeek V4 Pro — cost-effective research (default)
python run.py "Compare leading AI agent frameworks in 2026"

# Multi-domain competitive analysis
python run.py --domains market,technical,financial \
  "Analyze the competitive landscape for AI workflow automation platforms"

# Anthropic — highest-quality synthesis for complex tasks
python run.py --provider anthropic \
  --supervisor-model claude-opus-4 \
  "Write a strategic recommendation memo on AI adoption for our board"

# Custom local LLM for privacy-sensitive research
python run.py --provider openai --base-url http://localhost:8000/v1 \
  "Analyze our internal sales data"
```

## Configuration

All configuration lives in `config.py`. Key options:

| Option               | Default            | Description                                    |
|----------------------|--------------------|------------------------------------------------|
| `provider`           | `deepseek`         | LLM provider (DeepSeek V4 Pro)                 |
| `router_model`       | provider default   | Model for the Intent Router                    |
| `worker_model`       | provider default   | Model for Research Workers                     |
| `supervisor_model`   | provider default   | Model for the Supervisor                       |
| `synthesis_model`    | provider default   | Model for the Synthesis Agent                  |
| `max_iterations`     | `3`                | Max supervisor revision loops                  |
| `max_workers`        | `5`                | Max parallel workers                           |
| `domains`            | 5 research domains | Domains for fan-out research                   |
| `complexity_threshold`| `0.3`             | Tasks below this skip workers (direct answer)  |
| `output_dir`         | `./output`         | Where run reports are saved                    |

## Why This Pattern?

| Factor                | Why it wins |
|-----------------------|------------|
| **Adaptive routing**  | Simple queries bypass the full pipeline entirely — no wasted tokens |
| **Parallel execution**| 3–5 workers run concurrently, cutting total latency to max(single-worker) |
| **Self-correcting**   | Supervisor identifies gaps and routes additional research domains |
| **Cost-optimized**    | Simple queries use 1 call; complex tasks use parallel + loops only when needed |
| **Provider-agnostic** | Same workflow, any model — DeepSeek V4 Pro for cost, Anthropic for depth |
| **Proven topology**   | Google's 6× speedup, AdaptOrch's 12–23% gains from topology optimization |

## Output

Each run produces two files in `./output/`:

- **`pipeline_YYYYMMDD_HHMMSS.md`** — The final synthesized deliverable (Markdown)
- **`pipeline_YYYYMMDD_HHMMSS.json`** — Full metadata: route decision, worker results, supervisor verdicts, timing

## How Routing Works

1. **Fast-path** (<1ms): Simple question patterns ("what is", "who is", "when was") without complexity keywords → routes **direct** to Synthesis Agent
2. **LLM routing**: For all other queries, the Intent Router evaluates complexity (0.0–1.0):
   - **<0.3** → Direct answer (1 LLM call)
   - **0.3–0.6** → Single specialized worker
   - **>0.6** → Full pipeline with 3–5 parallel workers + Supervisor + Synthesis

## References

- [AI Agents News — Week of July 25, 2026](https://aiagentstore.ai/ai-agent-news/this-week)
- [DeepSeek V4 Is Earning Agentic Token Share — OpenRouter](https://openrouter.ai/blog/insights/deepseek-v4-adoption/)
- [2026 Multi-Agent AI Architecture in Production — MACGPU](https://macgpu.com/en/blog/2026-0622-multi-agent-ai-architecture-production-guide.html)
- [Anthropic and OpenAI Agent Orchestration — Flocker](https://flocker.md/blog/anthropic-openai-agent-orchestration/)

## License

MIT
