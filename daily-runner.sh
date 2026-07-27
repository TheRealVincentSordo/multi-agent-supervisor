#!/usr/bin/env bash
# ============================================================================
# daily-runner.sh — Morning Brief → GitHub → Substack (full automation)
# ============================================================================
#
# Invoked by the Cowork agent at the end of each morning-brief run, or
# directly by launchd for the full pipeline.
#
# Usage (from the agent):
#   ./daily-runner.sh \
#     --brief ../morning-brief-ai-workflows-YYYY-MM-DD.md \
#     --slug my-workflow-slug \
#     --name "Workflow Display Name" \
#     --desc "Short description" \
#     --post-title "Best AI Workflow: ..." \
#     [--publish] [--send]
#
# Usage (scheduled standalone — runs the full harness):
#   ./daily-runner.sh --standalone
#
# The --standalone mode generates the morning brief via an LLM, creates
# the workflow code, updates README, then commits+publishes. This is the
# mode used by the launchd timer (see com.user.workflow-daily.plist).
#
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DATE=$(date +%Y-%m-%d)
BRIEF_FILE=""
WORKFLOW_SLUG=""
WORKFLOW_NAME=""
WORKFLOW_DESC=""
POST_TITLE=""
PUBLISH=false
SEND=false
STANDALONE=false
GITHUB_LINK=""

# --- Parse args --------------------------------------------------------------
while [[ $# -gt 0 ]]; do
    case "$1" in
        --brief)          BRIEF_FILE="$2";          shift 2 ;;
        --slug)           WORKFLOW_SLUG="$2";       shift 2 ;;
        --name)           WORKFLOW_NAME="$2";       shift 2 ;;
        --desc)           WORKFLOW_DESC="$2";       shift 2 ;;
        --post-title)     POST_TITLE="$2";          shift 2 ;;
        --github-link)    GITHUB_LINK="$2";         shift 2 ;;
        --publish)        PUBLISH=true;              shift ;;
        --send)           SEND=true;                 shift ;;
        --standalone)     STANDALONE=true;           shift ;;
        --help|-h)
            echo "Usage: $0 [options]"
            echo ""
            echo "Options:"
            echo "  --brief <path>       Morning brief markdown file"
            echo "  --slug <name>        Workflow directory slug"
            echo "  --name <name>        Workflow display name"
            echo "  --desc <text>        Short workflow description"
            echo "  --post-title <text>  Substack post title"
            echo "  --github-link <url>  GitHub subdirectory URL"
            echo "  --publish            Publish to Substack (not just draft)"
            echo "  --send               Email subscribers"
            echo "  --standalone         Run full pipeline (not agent-driven)"
            echo "  --help               This message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Usage: $0 [--standalone | --brief ... --slug ... --name ...]"
            exit 1
            ;;
    esac
done

# =============================================================================
# SECTION: Standalone mode (launchd / headless)
# =============================================================================

if [ "$STANDALONE" = true ]; then
    echo "============================================"
    echo " 🕐 Daily AI Workflow — Standalone Run"
    echo " Date: $DATE"
    echo "============================================"

    # In standalone mode the cognitive work (web search, article analysis,
    # code writing) is done by the Cowork agent which is separately
    # scheduled. This script handles the mechanical post-generation steps.
    #
    # If the agent has already run, the brief and workflow dir will exist
    # and we proceed to git+substack. If not, we skip silently
    # (the agent's scheduled task handles the cognitive work).

    AUTO_BRIEF="$WORKSPACE_DIR/morning-brief-ai-workflows-$DATE.md"

    if [ -f "$AUTO_BRIEF" ]; then
        echo "✅ Morning brief found: $AUTO_BRIEF"
        BRIEF_FILE="$AUTO_BRIEF"

        # Extract workflow slug from the brief's best pick section
        # Look for the GitHub link pattern
        EXTRACTED_SLUG=$(grep -oP 'tree/main/\K[^)"'']+' "$AUTO_BRIEF" 2>/dev/null | head -1 || echo "")
        if [ -n "$EXTRACTED_SLUG" ]; then
            WORKFLOW_SLUG="$EXTRACTED_SLUG"
            echo "✅ Extracted slug: $WORKFLOW_SLUG"
            # Check if the workflow directory actually exists
            if [ -d "$SCRIPT_DIR/$WORKFLOW_SLUG" ]; then
                echo "✅ Workflow directory exists: $WORKFLOW_SLUG"
            else
                echo "⚠️  Workflow directory $WORKFLOW_SLUG not found — git push will fail"
            fi
        fi

        # Extract workflow name from the brief's Best Workflow Pick heading
        EXTRACTED_NAME=$(grep -oP '(?<=Best Workflow Pick:\s).*' "$AUTO_BRIEF" 2>/dev/null | head -1 || echo "")
        if [ -n "$EXTRACTED_NAME" ] && [ -z "$WORKFLOW_NAME" ]; then
            WORKFLOW_NAME="$EXTRACTED_NAME"
        fi
    fi

    # If we don't have a brief file, skip the rest
    if [ ! -f "$BRIEF_FILE" ]; then
        echo "⚠️  No morning brief found for $DATE — the agent may not have run yet."
        echo "   Skipping git+substack. This is normal if the agent runs later."
        exit 0
    fi

    # Set defaults for post title if not already set
    if [ -z "$POST_TITLE" ]; then
        POST_TITLE="Best AI Workflow: ${WORKFLOW_NAME:-Daily Pick}"
    fi
fi

# =============================================================================
# SECTION: Validate required inputs
# =============================================================================

if [ ! -f "$BRIEF_FILE" ]; then
    echo "❌ ERROR: Brief file not found: $BRIEF_FILE"
    echo "   Pass --brief <path> or use --standalone."
    exit 1
fi

if [ -z "$WORKFLOW_SLUG" ]; then
    echo "❌ ERROR: No workflow slug provided. Pass --slug <name>."
    exit 1
fi

if [ -z "$WORKFLOW_NAME" ]; then
    WORKFLOW_NAME="$WORKFLOW_SLUG"
    echo "⚠️  No workflow name provided, using slug: $WORKFLOW_NAME"
fi

if [ -z "$GITHUB_LINK" ]; then
    GITHUB_LINK="https://github.com/TheRealVincentSordo/ai-workflows/tree/main/$WORKFLOW_SLUG"
fi

if [ -z "$POST_TITLE" ]; then
    POST_TITLE="Best AI Workflow: $WORKFLOW_NAME ($DATE)"
fi

# =============================================================================
# SECTION: Run daily.sh (git commit + push + substack)
# =============================================================================

cd "$SCRIPT_DIR"

echo ""
echo "============================================"
echo " 📦 Step 1: Verify workflow directory"
echo "============================================"

if [ ! -d "$WORKFLOW_SLUG" ]; then
    echo "❌ Workflow directory '$WORKFLOW_SLUG' not found."
    echo ""
    echo "   The Cowork agent must create the workflow subdirectory with"
    echo "   config.py, supervisor.py/pipeline.py, run.py, requirements.txt,"
    echo "   and README.md before running this script."
    echo ""
    echo "   Expected: $SCRIPT_DIR/$WORKFLOW_SLUG/"
    exit 1
fi

echo "✅ Workflow dir: $WORKFLOW_SLUG/"
echo "✅ Brief file:   $BRIEF_FILE"
echo "✅ Post title:   $POST_TITLE"
echo "✅ GitHub link:  $GITHUB_LINK"
echo "✅ Publish:      $PUBLISH"
echo "✅ Send email:   $SEND"

echo ""
echo "============================================"
echo " 📦 Step 2: Run daily.sh"
echo "============================================"

# Resolve brief path relative to the ai-workflows dir
BRIEF_REL=""
if [[ "$BRIEF_FILE" == "$WORKSPACE_DIR/"* ]]; then
    BRIEF_REL="../$(basename "$BRIEF_FILE")"
else
    BRIEF_REL="$BRIEF_FILE"
fi

DAILY_ARGS=(
    "$WORKFLOW_SLUG"
    "$WORKFLOW_NAME"
    "$WORKFLOW_DESC"
    --brief-file "$BRIEF_REL"
    --post-title "$POST_TITLE"
    --github-link "$GITHUB_LINK"
)

if [ "$PUBLISH" = true ]; then
    DAILY_ARGS+=(--publish)
fi

if [ "$SEND" = true ]; then
    DAILY_ARGS+=(--send)
fi

echo "Running: bash ./daily.sh ${DAILY_ARGS[*]}"
bash ./daily.sh "${DAILY_ARGS[@]}"

EXIT_CODE=$?

if [ $EXIT_CODE -ne 0 ]; then
    echo "⚠️  daily.sh exited with code $EXIT_CODE"
    exit $EXIT_CODE
fi

echo ""
echo "============================================"
echo " ✅ Daily run complete!"
echo "   Date:     $DATE"
echo "   Workflow: $WORKFLOW_NAME"
echo "   GitHub:   $GITHUB_LINK"
echo "   Substack: $POST_TITLE"
echo "============================================"
