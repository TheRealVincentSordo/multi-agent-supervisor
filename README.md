# 🤖 AI Workflows

**Production-ready AI workflow implementations** — powered by **DeepSeek V4 Pro**.

Each subdirectory is a self-contained, runnable implementation of a best-in-class AI workflow pattern, selected daily from the latest industry research. Every workflow is **provider-agnostic** (DeepSeek, Anthropic, OpenAI, or any OpenAI-compatible API) and **production-ready** with configurable models, observability, and output management.

---

## 📋 Workflow Index

| # | Date | Workflow | Description |
|---|------|----------|-------------|
| 3 | 2026-07-27 | [✅ **Supervisor with Outcomes Grading**](./supervisor-outcomes/) | Supervisor → Sub-agents → Synthesis → Grade → Revise. Decomposes goals into sub-tasks for parallel specialist sub-agents, synthesizes results, then grades output against a rubric. Self-corrects via targeted revision. Best for quality-critical content, research reports, and analytical deliverables. |
| 2 | 2026-07-25 | [🚀 **Adaptive Multi-Agent Pipeline**](./multi-agent-pipeline/) | Router → Parallel Workers → Supervisor → Synthesis. Intelligent routing with parallel fan-out across research domains, gap detection, and synthesis. Best for complex research, competitive analysis, and multi-faceted tasks. |
| 1 | 2026-07-24 | [🔧 **Multi-Agent Supervisor**](./multi-agent-supervisor/) | Planner → Executor → Critic loop. Decomposes goals into structured task graphs, executes sequentially, and self-corrects via critique-driven revision. Best for content generation, code review, and structured task execution. |

---

## 🚀 Quick Start

Every workflow follows the same pattern:

```bash
cd <workflow-directory>
pip install -r requirements.txt
export DEEPSEEK_API_KEY="sk-..."   # DeepSeek V4 Pro (default)
python run.py "Your task description here"
```

Or use any supported provider:

```bash
# Anthropic Claude
python run.py --provider anthropic "Your task"

# OpenAI GPT
python run.py --provider openai "Your task"
```

---

## 🏗️ Architecture

```
ai-workflows/
├── README.md                      ← You are here
├── daily.sh                       ← Automation script for daily workflow creation
│
├── multi-agent-supervisor/        ← July 24 pick
│   ├── config.py                  ← Configuration (provider, models, settings)
│   ├── supervisor.py              ← Core orchestration logic
│   ├── run.py                     ← CLI entry point
│   ├── requirements.txt           ← Python dependencies
│   └── README.md                  ← Workflow-specific docs
│
├── multi-agent-pipeline/          ← July 25 pick
│   ├── config.py
│   ├── pipeline.py
│   ├── run.py
│   ├── requirements.txt
│   └── README.md
│
├── supervisor-outcomes/          ← July 27 pick
│   ├── config.py                  ← Configuration with rubric support
│   ├── supervisor.py              ← Core orchestration + grading logic
│   ├── run.py                     ← CLI entry point
│   ├── requirements.txt           ← Python dependencies
│   └── README.md                  ← Workflow-specific docs
│
└── ...                            ← More workflows added daily
```

---

## 🔄 Daily Automation

New workflows are added automatically via the [Morning Brief AI Workflows](https://github.com/TheRealVincentSordo/ai-workflows) task. Each day:

1. Searches the web for the latest AI workflow patterns
2. Selects the **Best Workflow Pick** from the day's research
3. Generates a production-ready implementation using **DeepSeek V4 Pro**
4. Creates a new subdirectory with full code, config, and docs
5. Updates this README with the new entry
6. Pushes to GitHub automatically

See [`daily.sh`](./daily.sh) for the automation script.

Two scheduling layers ensure reliability:

| Layer | Mechanism | Purpose |
|-------|-----------|---------|
| **Cowork scheduler** | Platform-level scheduled task, triggered daily | Runs the agent: web search, article analysis, brief generation, workflow code creation |
| **macOS launchd** | [`com.user.workflow-daily`](https://github.com/TheRealVincentSordo/ai-workflows/blob/main/daily-runner.sh) at 10:00 AM | Safety net: detects if the agent already ran and runs the git+Substack steps |

### The full daily flow

```
08:00 — Cowork scheduled task triggers the agent
       ↓
       Agent searches web, analyzes articles, writes brief + workflow code
       ↓
       Agent calls ./daily-runner.sh --brief ... --slug ... --name ...  (git+substack)
       ↓
10:00 — launchd runs daily-runner.sh --standalone (safety net — checks if agent ran)
       ↓
       If brief exists → runs git push + Substack publish
       If not → exits silently (agent hasn't run yet)
```

---

## 📰 Substack Newsletter

Each day's **Best Workflow Pick** is also published as a Substack post, linking back to the code on GitHub.

### Setup (one-time)

```bash
# 1. Install the Substack dependency
pip install -r requirements-substack.txt

# 2. Configure credentials
cp .env.example .env
# Edit .env with your Substack credentials
```

Two auth methods (`.env.example` has details):

| Method | Env var | Best for |
|--------|---------|----------|
| **Cookie string** | `SUBSTACK_COOKIE_STRING` | Unattended automation (recommended) |
| Email + password | `SUBSTACK_EMAIL` + `SUBSTACK_PASSWORD` | Quick setup |

### How it works

After the git push, `daily.sh` checks for `.env`. If credentials are present, it calls [`substack_publish.py`](./substack_publish.py) which:

1. Parses the morning brief Markdown, extracting the **Best Workflow Pick** section
2. Adds a header with the GitHub link
3. Creates a draft on your Substack publication
4. Publishes it (if `--publish` is set) and optionally emails subscribers

### CLI reference

```bash
# Dry-run: preview what would be posted
python substack_publish.py brief.md --title "My Post" --dry-run

# Create draft only (review before publishing)
python substack_publish.py brief.md --title "My Post"

# Publish immediately (silent, no email)
python substack_publish.py brief.md --title "My Post" --publish

# Publish and email subscribers
python substack_publish.py brief.md --title "My Post" --publish --send
```

---

## 🎯 Supported Providers

| Provider   | Default Model      | Env Var              | Best For                          |
|------------|--------------------|----------------------|-----------------------------------|
| **DeepSeek** | `deepseek-chat` (V4 Pro) | `DEEPSEEK_API_KEY` | **Default** — best cost-to-quality ratio |
| Anthropic  | `claude-opus-4`    | `ANTHROPIC_API_KEY`  | Deep reasoning, complex analysis  |
| OpenAI     | `gpt-4o`           | `OPENAI_API_KEY`     | Speed, broad compatibility        |
| Custom     | Any                | `OPENAI_API_KEY`     | Local LLMs via `--base-url`       |

---

## 📊 Why This Repo?

| Factor             | Value |
|--------------------|-------|
| **Daily updates**  | Fresh workflow patterns from the latest industry research |
| **Production-ready**| Not demos — each workflow includes error handling, logging, output management |
| **Provider-agnostic**| Switch between DeepSeek, Anthropic, and OpenAI with a CLI flag |
| **DeepSeek V4 Pro**| All workflows default to the most cost-effective agentic model |
| **Self-contained** | Each subdirectory is a complete, runnable project |
| **MIT licensed**   | Use freely in any project |

---

## 📚 References

- [Morning Brief: AI Workflows (July 27, 2026)](https://github.com/TheRealVincentSordo/ai-workflows/blob/main/supervisor-outcomes/README.md)
- [Morning Brief: AI Workflows (July 25, 2026)](https://github.com/TheRealVincentSordo/ai-workflows/blob/main/multi-agent-pipeline/README.md)
- [Morning Brief: AI Workflows (July 24, 2026)](https://github.com/TheRealVincentSordo/ai-workflows/blob/main/multi-agent-supervisor/README.md)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/engineering/building-effective-agents)
- [DeepSeek V4 Agentic Token Share — OpenRouter](https://openrouter.ai/blog/insights/deepseek-v4-adoption/)
- [Multi-Agent AI Architecture in Production — MACGPU](https://macgpu.com/en/blog/2026-0622-multi-agent-ai-architecture-production-guide.html)

---

## 📄 License

MIT — see individual workflow directories for details.
