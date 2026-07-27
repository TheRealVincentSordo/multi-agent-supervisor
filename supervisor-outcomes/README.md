# Supervisor with Outcomes Grading

> 📁 Part of [ai-workflows](https://github.com/TheRealVincentSordo/ai-workflows) — a collection of production-ready AI workflow implementations.  
> 🏆 July 27, 2026 Best Workflow Pick

A production-ready implementation of the **Supervisor → Sub-agents → Synthesis → Grade → Revise** agentic workflow with quality-guaranteed output — **provider-agnostic, defaults to DeepSeek V4 Pro**.

Inspired by Anthropic's **Outcomes** pattern (Code with Claude SF 2026) and validated by the industry-wide convergence on **hub-and-spoke orchestration** as the 2026 production standard.

Works with **DeepSeek V4 Pro**, **Anthropic Claude**, **OpenAI GPT**, or **any OpenAI-compatible API**.

## The Pattern

```
                         ┌──────────────────────────────────┐
                         │     🔀 Supervisor Agent          │
                         │  (Decompose goal → delegate to   │
                         │   specialist sub-agents)         │
                         └──────┬───────────────┬───────────┘
                                │               │
                    ┌───────────┼───────┬───────┼───────────┐
                    ▼           ▼       ▼       ▼           ▼
              ┌──────────┐┌────────┐┌──────┐┌────────┐┌──────────┐
              │Research  ││ Coder  ││Writer││Reviewer││   ...    │
              │Agent     ││ Agent  ││Agent ││ Agent  ││ Specialist│
              └────┬─────┘└────┬───┘└──┬───┘└────┬───┘└────┬─────┘
                   │           │       │         │         │
                   └───────────┼───────┼─────────┼─────────┘
                               │       │         │
                               ▼       ▼         ▼
                         ┌──────────────────────────────┐
                         │   📝 Supervisor Synthesis    │
                         │  (Combine → Cross-reference  │
                         │   → Structure → Polish)      │
                         └──────────────┬───────────────┘
                                        ▼
                         ┌──────────────────────────────┐
                         │  📊 Grading Agent (Outcomes) │
                         │  • Separate model instance   │
                         │  • Evaluates vs rubric       │
                         │  • Accuracy / Completeness   │
                         │    / Clarity / Actionability │
                         │  • Pass or specific failures │
                         └──────┬───────────────────────┘
                                │
                     ┌──────────┴──────────┐
                     ▼                     ▼
               ✅ PASSED              🔄 FAILED
               (deliver)           (revise → regrade)
```

**Two specialized layers with a quality guarantee loop:**

1. **Supervisor Agent** — Receives the goal, decomposes it into independent sub-tasks, delegates to specialist sub-agents in parallel (each with its own model and prompt), and synthesizes results from the shared context. Sub-agents return **compressed summaries** — not full transcripts — following the validated production pattern (NiteAgent, May 2026).

2. **Grading Agent** — A separate model instance that evaluates the supervisor's output against a configurable plain-text rubric covering accuracy, completeness, clarity, actionability, and format. If output fails, the grader returns **specific failure points** for targeted revision, not vague feedback. The loop continues until output meets threshold or max retries reached.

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
# DeepSeek V4 Pro (default) — full supervisor + grading loop
python run.py "Research the latest AI agent frameworks and produce a comparison report"

# Simple query — automatically routes to direct synthesis (no sub-agents spawned)
python run.py "What is the Model Context Protocol?"

# Different models per role — use Claude Opus as grader
python run.py \
  --subagent-model deepseek-chat \
  --grader-model claude-opus-4-20260416 \
  --provider anthropic \
  "Write a strategic memo on AI competition"

# Custom rubric file
python run.py --rubric my_custom_rubric.txt \
  "Analyze our Q3 product roadmap"
```

Or load a task from a file:

```bash
python run.py --task-file prompts/research_task.txt
```

## Supported Providers

| Provider   | `--provider`    | Env var              | Default model      | Best For                          |
|------------|-----------------|----------------------|--------------------|------------------------------------|
| DeepSeek   | `deepseek`      | `DEEPSEEK_API_KEY`   | `deepseek-chat`    | **Default** — cost-to-quality ratio |
| Anthropic  | `anthropic`     | `ANTHROPIC_API_KEY`  | `claude-opus-4`    | Strongest reasoning for grading     |
| OpenAI     | `openai`        | `OPENAI_API_KEY`     | `gpt-4o`           | Speed, broad compatibility         |
| Custom     | `openai`        | `OPENAI_API_KEY`     | —                  | Pass `--base-url` for local LLMs   |

Each role can use a different model — the key insight from the 5 patterns research:

```bash
# Cheaper sub-agents + stronger grader = optimal cost-quality
python run.py \
  --provider deepseek \
  --subagent-model deepseek-chat \
  --grader-model claude-opus-4-20260416 \
  --api-key $ANTHROPIC_API_KEY \
  "Research competitive landscape"
```

## Examples

```bash
# DeepSeek V4 Pro — cost-effective research with self-grading
python run.py "Compare leading AI agent SDKs in 2026"

# Anthropic — highest-quality synthesis for critical deliverables
python run.py --provider anthropic \
  "Write a board-level strategic memo on AI adoption"

# Mixed models — DeepSeek sub-agents + Anthropic grader
python run.py \
  --subagent-model deepseek-chat \
  --grader-model claude-opus-4-20260416 \
  --provider anthropic \
  "Analyze our competitive positioning in the AI workflow market"

# Custom local LLM for privacy-sensitive work
python run.py --provider openai --base-url http://localhost:8000/v1 \
  "Analyze our internal customer feedback"
```

## Configuration

All configuration lives in `config.py`. Key options:

| Option               | Default                | Description                                    |
|----------------------|------------------------|------------------------------------------------|
| `provider`           | `deepseek`             | LLM provider (DeepSeek V4 Pro)                 |
| `supervisor_model`   | provider default       | Model for decomposition + synthesis            |
| `subagent_model`     | provider default       | Model for specialist sub-agents                |
| `grader_model`       | provider default       | Model for grading (separate from working agent) |
| `max_subagents`      | `4`                    | Max parallel sub-agents                        |
| `max_revisions`      | `3`                    | Max revision passes after failed grading       |
| `rubric`             | 5-criterion default    | Plain-text quality rubric                      |

### Default Rubric

The default rubric evaluates five criteria:
- **Accuracy** — Are facts, data, and claims correct and verifiable?
- **Completeness** — Does the output fully address every aspect of the goal?
- **Clarity** — Is the output well-structured, readable, and free of ambiguity?
- **Actionability** — Can the reader act on the conclusions or recommendations?
- **Format** — Does the output follow the requested format and length?

Pass threshold: overall score >= 0.7. A score below 0.4 on ANY criterion is a critical failure.

Pass `--rubric my_rubric.txt` to load a custom rubric for domain-specific quality criteria.

## Why This Pattern Wins

| Factor | Why |
|--------|-----|
| **Production validated** | Hub-and-spoke orchestration is where 5 major vendors converged in 2026. It survived the "more agents = more intelligence" failure of 2024. |
| **Cost realism** | Sub-agents use compressed summaries (not full transcripts) — saving ~15× token overhead vs naive multi-agent. The grading layer adds only ~20% cost (the Critique variant), far less than a full debate pattern's ~2.5×. |
| **Quality guarantee** | The grading layer solves the #1 trust problem: how to know output quality without human review. Rubric is plain text — any team can write one for their domain. |
| **Role-specific models** | Use a cheap model for sub-agents and a strong model for the grader. Optimize cost without sacrificing quality. |
| **MCP-ready** | Sub-agents access tools through MCP servers (97M+ downloads, Linux Foundation governance). A2A handles cross-agent coordination. No custom glue code. |
| **Traceable** | Full history of decomposition, sub-agent results, grading scores, and revision attempts — saved as JSON metadata. |

## Output

Each run produces two files in `./output/`:

- **`supervisor_YYYYMMDD_HHMMSS.md`** — The final graded deliverable (Markdown)
- **`supervisor_YYYYMMDD_HHMMSS.json`** — Full metadata: sub-tasks, sub-agent results, grading scores per criterion, revision history, timing

## References

- [Code with Claude SF 2026: Anthropic Ships Outcomes and Multi-Agent Orchestration](https://www.claudeainews.com/news/code-with-claude-sf-2026-outcomes-multi-agent)
- [Multi-Agent Orchestration: 5 Patterns That Work in 2026](https://www.digitalapplied.com/blog/multi-agent-orchestration-5-patterns-that-work)
- [Multi-Agent in Production 2026: 3 Patterns That Survived](https://niteagent.com/blog/multi-agent-production-2026/)
- [How to Build Production AI Agents in 2026](https://andrew.ooo/answers/how-to-build-production-ai-agents-2026/)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/engineering/building-effective-agents)

## License

MIT
