#!/usr/bin/env python3
"""
Publish a Markdown post to Substack from the daily Morning Brief.

Part of the ai-workflows daily automation: takes the morning brief's
5 article summaries and Best Workflow Pick, publishes to a Substack
newsletter with a reader-friendly structure, and links back to the
ai-workflows GitHub repo.

Usage:
    python substack_publish.py post.md --title "My Post" --dry-run
    python substack_publish.py post.md --title "My Post" --publish --send
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Load .env if python-dotenv is available
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def resolve_auth() -> dict:
    """Resolve Substack authentication from environment variables."""
    publication_url = os.getenv("SUBSTACK_PUBLICATION_URL")
    if not publication_url:
        print("❌ ERROR: SUBSTACK_PUBLICATION_URL not set in .env")
        sys.exit(1)

    kwargs: dict = {"publication_url": publication_url}

    cookie_string = os.getenv("SUBSTACK_COOKIE_STRING")
    if cookie_string:
        kwargs["cookies_string"] = cookie_string
        print(f"🔐 Authenticating via cookie string → {publication_url}")
        return kwargs

    cookies_path = os.getenv("SUBSTACK_COOKIES_PATH")
    if cookies_path and os.path.exists(cookies_path):
        kwargs["cookies_path"] = cookies_path
        print(f"🔐 Authenticating via cookies file → {publication_url}")
        return kwargs

    email = os.getenv("SUBSTACK_EMAIL")
    password = os.getenv("SUBSTACK_PASSWORD")
    if email and password:
        kwargs["email"] = email
        kwargs["password"] = password
        print(f"🔐 Authenticating as {email} → {publication_url}")
        return kwargs

    print("❌ ERROR: No Substack credentials found in .env")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Content extraction from the morning brief
# ---------------------------------------------------------------------------

def extract_date(raw: str) -> str:
    """Extract the date from a morning brief — the ``**July 24, 2026**`` line."""
    for line in raw.split("\n"):
        m = re.search(r"\*\*([A-Z][a-z]+ \d{1,2}, \d{4})\*\*", line)
        if m:
            return m.group(1)
    return datetime.now().strftime("%B %d, %Y")


def extract_articles(raw: str) -> str:
    """Extract all 5 article summaries from the brief.

    Returns a single Markdown string containing the intro paragraph
    and all five article sections (## #1 through ## #5), minus any
    GFM tables (which Substack can't render).
    """
    lines = raw.split("\n")
    start = None
    end = None

    for i, line in enumerate(lines):
        stripped = line.strip()
        # Start at the intro paragraph after "Below are the top 5 articles"
        if stripped == "Below are the top 5 articles shaping the conversation right now.":
            start = i + 1  # skip that line, start at ---
        # End at the Best Workflow Pick / trophy marker
        if stripped.startswith("## 🏆") and start is not None:
            end = i
            break
        if "Best Workflow Pick" in stripped and stripped.startswith("##") and start is not None:
            end = i
            break

    if start is None:
        return ""  # no articles section found

    if end is None:
        end = len(lines)

    articles_md = "\n".join(lines[start:end]).strip()

    # Remove any GFM tables (Substack can't render them)
    articles_md = _strip_tables(articles_md)

    # Truncate summaries and strip "Why valuable" sections
    articles_md = _truncate_article_summaries(articles_md)

    # Strip --- separators (they break Substack heading parsing)
    articles_md = _strip_horizontal_rules(articles_md)

    # Normalize: ensure blank lines after headings
    articles_md = _normalize_headings(articles_md)

    return articles_md


def _demote_article_headings(markdown: str) -> str:
    """Convert article headings from H2 (## #N) to H3 (### #N)."""
    lines = markdown.split("\n")
    result: list[str] = []

    for line in lines:
        if re.match(r"^## #\d+\s", line.strip()):
            result.append("#" + line)
        else:
            result.append(line)

    return "\n".join(result)


def _strip_horizontal_rules(markdown: str) -> str:
    """Remove standalone --- lines that separate articles.

    Substack's from_markdown merges a horizontal-rule line (---) with the
    next heading, consuming it. Removing them fixes articles #2-#5 headings.
    """
    lines = markdown.split("\n")
    result: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped in ("---", "--- ", " ---"):
            continue
        result.append(line)

    return "\n".join(result)


def _replace_em_dashes(markdown: str) -> str:
    """Replace em dashes (U+2014) with simple hyphens."""
    return markdown.replace("\u2014", "-")


def _normalize_headings(markdown: str) -> str:
    """Ensure blank lines before AND after every heading.

    Without blank lines, Substack's from_markdown merges headings with
    adjacent content into a single paragraph or heading node.
    """
    lines = markdown.split("\n")
    result: list[str] = []

    for i, line in enumerate(lines):
        stripped = line.strip()

        if re.match(r"^#{2,3}\s", stripped):
            # Ensure blank line BEFORE heading (unless it's the first line)
            if result and result[-1].strip() != "":
                result.append("")

            result.append(line)

            # Ensure blank line AFTER heading
            if i + 1 < len(lines) and lines[i + 1].strip():
                result.append("")
        else:
            result.append(line)

    return "\n".join(result)


def _truncate_article_summaries(markdown: str, max_chars: int = 400) -> str:
    """Shorten article summaries and strip 'Why this workflow is valuable' sections.

    The morning brief articles have this structure:
        ## #N — Title
        **Source:** ...
        **Published:** ...
        **Link:** ...

        **Summary:**
        Long paragraph(s) with possible **inline bold**...

        **Why this workflow is valuable:**
        Paragraph(s)...

    This function:
      1. Truncates the Summary paragraph to max_chars
      2. Removes the 'Why this workflow is valuable' section entirely
    """
    lines = markdown.split("\n")
    result: list[str] = []
    in_valuable = False
    in_summary = False
    summary_chars = 0
    done_summary = False  # After truncation, skip until next article marker

    for line in lines:
        stripped = line.strip()

        # Detect start of "Why this workflow is valuable" section → skip everything until next heading or ---
        if re.match(r"^\*\*Why this workflow is valuable:\*\*", stripped):
            in_valuable = True
            continue

        # Detect end of valuable section (next heading or ---)
        if in_valuable:
            if stripped.startswith("---") or stripped.startswith("##"):
                in_valuable = False
                result.append(line)
            continue

        # After truncation, skip all content until next --- or ##
        if done_summary:
            if stripped.startswith("---") or stripped.startswith("##"):
                done_summary = False
                result.append(line)
            continue

        # Detect start of Summary section
        if re.match(r"^\*\*Summary:\*\*", stripped):
            in_summary = True
            summary_chars = 0
            result.append("**Summary:**  ")  # Keep label, start content after it
            continue

        # Track summary length, truncate when over max
        if in_summary:
            # End summary only on structural article markers, NOT on inline **bold**
            is_struct_marker = (
                stripped.startswith("---")
                or stripped.startswith("##")
                or re.match(r"^\*\*Source:\*\*", stripped)
                or re.match(r"^\*\*Published:\*\*", stripped)
                or re.match(r"^\*\*Link:\*\*", stripped)
                or re.match(r"^\*\*Summary:\*\*", stripped)
                or re.match(r"^\*\*Why", stripped)
            )

            if stripped == "":
                # Blank line: add it but don't end summary (multi-paragraph summaries)
                result.append(line)
                continue

            if is_struct_marker:
                in_summary = False
                result.append(line)
                continue

            # Count accumulated chars
            if summary_chars + len(stripped) > max_chars:
                remaining = max_chars - summary_chars
                if remaining > 0:
                    # Truncate at word boundary
                    truncated = stripped[:remaining]
                    last_space = truncated.rfind(" ")
                    if last_space > 0:
                        truncated = truncated[:last_space] + "…"
                    result.append(truncated)
                in_summary = False
                done_summary = True
                continue
            summary_chars += len(stripped)
            result.append(line)
            continue

        result.append(line)

    return "\n".join(result)


def extract_best_pick(raw: str) -> str:
    """Extract the Best Workflow Pick section from the brief.

    Returns only the detailed breakdown — strips the trophy heading
    and the implementation link since those will be rebuilt.
    """
    lines = raw.split("\n")
    start = None

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## 🏆") or (
            "Best Workflow Pick" in stripped and stripped.startswith("##")
        ):
            start = i
            break

    if start is None:
        return ""

    # Skip the trophy heading line itself
    start += 1

    # Skip the implementation link line and surrounding blank lines
    while start < len(lines):
        stripped = lines[start].strip()
        if stripped == "" or \
           stripped.startswith("**👉") or \
           stripped.strip("*- ").startswith("Code:") or \
           stripped.startswith("> 📁"):
            start += 1
        else:
            break

    # Extract until Key Takeaway or Next Step
    end = len(lines)
    for i in range(start, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("## 🚀 Key Takeaway") or stripped.startswith("## 🚀 Next Step"):
            end = i
            break

    pick_md = "\n".join(lines[start:end]).rstrip()

    # Strip trailing blank lines
    while pick_md.endswith("\n"):
        pick_md = pick_md[:-1]

    return pick_md


def extract_takeaway(raw: str) -> str:
    """Extract the Key Takeaway section from the brief."""
    lines = raw.split("\n")
    start = None

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## 🚀 Key Takeaway"):
            start = i + 1  # skip heading
            break

    if start is None:
        return ""

    # Skip blank lines after heading
    while start < len(lines) and lines[start].strip() == "":
        start += 1

    end = len(lines)
    for i in range(start, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("## 🚀 Next Step"):
            end = i
            break

    return "\n".join(lines[start:end]).strip()


def extract_github_link(raw: str) -> str:
    """Extract the implementation subdirectory link from the brief header."""
    for line in raw.split("\n"):
        m = re.search(r"\[ai-workflows/([^\]]+)\]\(([^)]+)\)", line)
        if m:
            return m.group(2)
    return "https://github.com/TheRealVincentSordo/ai-workflows"


# ---------------------------------------------------------------------------
# Substack Markdown compatibility fixes
# ---------------------------------------------------------------------------

def _strip_tables(markdown: str) -> str:
    """Remove GFM pipe tables from Markdown (Substack doesn't support them)."""
    lines = markdown.split("\n")
    result: list[str] = []
    in_table = False
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Detect table start: line starts and ends with |
        if stripped.startswith("|") and stripped.endswith("|"):
            if not in_table:
                in_table = True
            i += 1
            continue

        if in_table:
            in_table = False

        result.append(line)
        i += 1

    return "\n".join(result)


def _convert_tables_to_bullets(markdown: str) -> str:
    """Convert GFM tables to bullet lists (Substack doesn't support tables)."""
    lines = markdown.split("\n")
    result: list[str] = []
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        if line.startswith("|") and line.endswith("|") and i + 1 < len(lines):
            next_line = lines[i + 1].strip()
            if re.match(r"^\|[-\s|:]+\|$", next_line):
                i += 2
                while i < len(lines) and lines[i].strip().startswith("|"):
                    data_line = lines[i].strip()
                    cells = [c.strip() for c in data_line.split("|")[1:-1]]
                    if len(cells) >= 2:
                        cell1 = re.sub(r"^\*\*(.+?)\*\*$", r"\1", cells[0])
                        cell2 = re.sub(r"^\*\*(.+?)\*\*$", r"\1", cells[1])
                        result.append(f"- **{cell1}** — {cell2}")
                    i += 1
                continue
        result.append(lines[i])
        i += 1
    return "\n".join(result)


def _fix_bold_links(markdown: str) -> str:
    """Strip bold markers from around lines that contain markdown links."""
    lines = markdown.split("\n")
    for idx in range(len(lines)):
        line = lines[idx]
        if re.search(r"\[.+?\]\(.+?\)", line):
            stripped = line.strip()
            while stripped.startswith("**") and stripped.endswith("**"):
                inner = stripped[2:-2].strip()
                if inner == stripped:
                    break
                stripped = inner
            lines[idx] = stripped
    return "\n".join(lines)


def _fix_bullet_lists(markdown: str) -> str:
    """Insert double newlines between consecutive bullet items."""
    lines = markdown.split("\n")
    result: list[str] = []

    for i, line in enumerate(lines):
        stripped = line.strip()
        is_bullet = bool(re.match(r"^[-*]\s", stripped))

        if is_bullet and result:
            prev_stripped = result[-1].strip()
            prev_is_bullet = bool(re.match(r"^[-*]\s", prev_stripped))
            prev_is_colon = prev_stripped.endswith(":")
            if prev_is_bullet or prev_is_colon:
                result.append("")

        result.append(line)

    while result and result[-1].strip() == "":
        result.pop()

    return "\n".join(result)


def _ensure_bare_links(markdown: str) -> str:
    """Append bare URLs after GitHub markdown links for clickable fallback."""
    lines = markdown.split("\n")
    result: list[str] = []

    for line in lines:
        result.append(line)
        urls = re.findall(r"\[.+?\]\((https?://[^\)]+)\)", line)
        for url in urls:
            if "github.com/TheRealVincentSordo/ai-workflows" in url:
                result.append(f"↳ {url}")
                break
    return "\n".join(result)


def _apply_substack_fixes(markdown: str) -> str:
    """Apply all Substack-specific Markdown compatibility fixes."""
    md = _convert_tables_to_bullets(markdown)
    md = _fix_bold_links(md)
    md = _fix_bullet_lists(md)
    md = _ensure_bare_links(md)
    return md


# ---------------------------------------------------------------------------
# Deduplication tracking
# ---------------------------------------------------------------------------

DEDUP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "published_workflows.json")


def _load_published() -> dict:
    """Load the published workflows tracking file."""
    if not os.path.exists(DEDUP_FILE):
        return {"workflows": []}
    try:
        with open(DEDUP_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {"workflows": []}


def check_dedup(workflow_name: str, github_link: str) -> Optional[dict]:
    """Check if this workflow pattern has already been published.

    Returns the existing entry dict if found, None otherwise.
    Matches on both name similarity and GitHub subdirectory.
    """
    data = _load_published()
    name_key = workflow_name.lower().strip()

    for entry in data.get("workflows", []):
        existing_name = entry.get("name", "").lower().strip()
        existing_link = entry.get("github_link", "")

        # Match by GitHub link (most reliable)
        if existing_link and existing_link == github_link:
            return entry

        # Match by name similarity (fuzzy)
        if name_key == existing_name:
            return entry

        # Match if one is contained in the other
        if name_key in existing_name or existing_name in name_key:
            return entry

    return None


def record_published(workflow_name: str, github_link: str, date_str: str, slug: str) -> None:
    """Record a published workflow to the tracking file."""
    data = _load_published()
    data["workflows"].append({
        "name": workflow_name,
        "github_link": github_link,
        "date": date_str,
        "slug": slug,
        "published_at": datetime.utcnow().isoformat() + "Z",
    })

    # Keep only last 100 entries
    if len(data["workflows"]) > 100:
        data["workflows"] = data["workflows"][-100:]

    with open(DEDUP_FILE, "w") as f:
        json.dump(data, f, indent=2)


# ---------------------------------------------------------------------------
# Post body builder
# ---------------------------------------------------------------------------

def build_post_body(
    articles_md: str,
    best_pick_md: str,
    takeaway_md: str,
    github_link: str,
    date_str: str,
    brief_intro: str = "",
    workflow_name: str = "",
) -> str:
    """Build the final Substack post body.

    Structure:
      1. Header (date + GitHub links)
      2. ## Today's Top 5 AI Workflow Articles (with H3 per article)
      3. ## Best AI Workflow (H3: Why This Pattern Wins + deep dive)
      4. ### Suggested Implementation Stack
      5. ## Key Takeaways
    """

    intro = (brief_intro.strip() + "\n\n") if brief_intro else ""

    # --- Split best_pick into sections --------------------------------------
    # Strip the "Based on all 5 articles..." duplicate — the intro handles that
    pick_cleaned_lines = []
    skip_rationale = False
    for line in best_pick_md.split("\n"):
        stripped = line.strip()
        # Skip "Based on all 5 articles..." / "single most impactful..." lines
        if ("Based on all 5 articles" in stripped and "**" in stripped) or \
           ("single most impactful" in stripped):
            skip_rationale = True
            continue
        # Also skip the workflow name line that follows the rationale
        if skip_rationale and stripped.startswith("**") and stripped.endswith("**"):
            skip_rationale = False
            continue
        skip_rationale = False
        pick_cleaned_lines.append(line)

    pick_cleaned = "\n".join(pick_cleaned_lines).strip()
    while pick_cleaned.endswith("\n"):
        pick_cleaned = pick_cleaned[:-1]

    # Separate "Why this pattern wins" from the numbered step description
    # and the Implementation Stack
    lines = pick_cleaned.split("\n")
    why_wins_start = None
    why_wins_end = None
    impl_start = None

    for i, line in enumerate(lines):
        stripped = line.strip()
        if re.match(r"^\*?\*?Why this pattern wins:?\*?\*?", stripped):
            why_wins_start = i
            continue
        if stripped.startswith("### Suggested Implementation Stack"):
            impl_start = i
            break
        # Track where the "Why this pattern wins" bullet section ends
        if why_wins_start is not None and why_wins_end is None:
            if stripped and not stripped.startswith("-") and not stripped.startswith("*") \
               and not stripped.startswith("**") and not stripped.startswith("|"):
                # First non-bullet, non-table line after bullets = end
                why_wins_end = i
                # Don't continue — let the impl_start check above catch it

    # Extract deep dive (description of the pattern, before "Why this pattern wins")
    if why_wins_start is not None:
        deep_dive_md = "\n".join(lines[:why_wins_start]).rstrip()
        why_wins_md = "\n".join(lines[why_wins_start:why_wins_end or impl_start or len(lines)]).rstrip()
    else:
        deep_dive_md = pick_cleaned
        why_wins_md = ""

    # Strip "### Suggested Implementation Stack" heading — we add our own
    if impl_start is not None:
        impl_stack_md = "\n".join(lines[impl_start:]).strip()
        first_line = impl_stack_md.split("\n", 1)[0].strip()
        if first_line.startswith("###"):
            impl_stack_md = impl_stack_md.split("\n", 1)[1].strip() if "\n" in impl_stack_md else ""
        while impl_stack_md.endswith("\n---") or impl_stack_md.endswith("\n"):
            impl_stack_md = impl_stack_md.rstrip("\n- ")
    else:
        impl_stack_md = ""

    # Replace the first line with a clean H3 heading
    if why_wins_md:
        rest = "\n".join(why_wins_md.split("\n")[1:])
        why_wins_md = "### Why This Pattern Wins" + ("\n" + rest if rest.strip() else "")

    # --- Convert article headings to H3 -------------------------------------
    articles_md = _demote_article_headings(articles_md)

    # --- Main header ---------------------------------------------------------
    header = f"""*Daily AI Workflow Brief -- {date_str}*

Code on GitHub: [{github_link}]({github_link})
Full repo: [ai-workflows](https://github.com/TheRealVincentSordo/ai-workflows)

"""

    # --- Assemble ------------------------------------------------------------
    sections: list[str] = [header]

    # 1. Today's Top 5 Articles
    if articles_md:
        sections.append("## Today's Top 5 AI Workflow Articles\n")
        if intro:
            sections.append(intro)
        sections.append(articles_md)
        sections.append("")  # no --- separator between sections

    # 2. Best AI Workflow — include the workflow name in the heading
    best_heading = f"## Best AI Workflow: {workflow_name}" if workflow_name else "## Best AI Workflow"
    if deep_dive_md or why_wins_md:
        sections.append(f"{best_heading}\n")
        if deep_dive_md:
            sections.append("### How It Works\n")
            sections.append(deep_dive_md + "\n")
        if why_wins_md:
            sections.append(why_wins_md + "\n")

    # 3. Suggested Implementation Stack
    if impl_stack_md:
        sections.append("### Suggested Implementation Stack\n")
        sections.append(impl_stack_md + "\n")

    # 4. Key Takeaways
    if takeaway_md:
        sections.append("## Key Takeaways\n")
        sections.append(takeaway_md)

    body = "\n".join(sections)

    # Apply Substack compatibility fixes (order matters)
    body = _apply_substack_fixes(body)

    # Final pass: normalize all headings to prevent merging
    body = _normalize_headings(body)

    # Replace all em dashes
    body = _replace_em_dashes(body)

    # Remove any remaining --- lines (they break Substack heading parsing)
    body = _strip_horizontal_rules(body)

    return body


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Publish a Markdown post to Substack")
    parser.add_argument("markdown_file", type=str, help="Path to the morning brief Markdown file")
    parser.add_argument("--title", "-t", required=True, type=str, help="Post title")
    parser.add_argument("--subtitle", "-s", type=str, default="", help="Post subtitle")
    parser.add_argument("--tag", action="append", dest="tags", default=[], help="Tag (repeatable)")
    parser.add_argument("--slug", type=str, default="", help="URL slug (auto-generated if omitted)")
    parser.add_argument("--github-link", type=str, default="", help="GitHub subdirectory link")
    parser.add_argument("--publish", action="store_true", help="Publish immediately")
    parser.add_argument("--send", action="store_true", help="Email subscribers on publish")
    parser.add_argument("--dry-run", action="store_true", help="Preview without publishing")
    parser.add_argument("--no-dedup", action="store_true", help="Skip deduplication check")
    parser.add_argument("--seo-title", type=str, default="", help="SEO title")
    parser.add_argument("--seo-description", type=str, default="", help="SEO description")

    args = parser.parse_args()

    # --- Read the brief ------------------------------------------------------
    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"❌ ERROR: File not found: {args.markdown_file}")
        sys.exit(1)

    raw = md_path.read_text()

    # --- Extract content sections --------------------------------------------
    date_str = extract_date(raw)
    articles_md = extract_articles(raw)
    best_pick_md = extract_best_pick(raw)
    takeaway_md = extract_takeaway(raw)
    github_link = args.github_link or extract_github_link(raw)

    # Extract the intro paragraph from the brief
    intro_lines = []
    in_intro = False
    for line in raw.split("\n"):
        stripped = line.strip()
        if stripped == "Below are the top 5 articles shaping the conversation right now.":
            break
        if in_intro:
            if stripped == "":
                break
            intro_lines.append(stripped)
        if stripped.startswith("The AI") and "**" in stripped:
            in_intro = True
            intro_lines.append(stripped)
    brief_intro = " ".join(intro_lines).strip()
    # Normalize bold markers
    brief_intro = brief_intro.replace("**", "").strip()

    # --- Resolve tags --------------------------------------------------------
    tags = args.tags
    if not tags:
        default_tags = os.getenv("SUBSTACK_DEFAULT_TAGS", "")
        tags = [t.strip() for t in default_tags.split(",") if t.strip()]

    # --- Resolve slug --------------------------------------------------------
    slug = args.slug or ""
    if not slug:
        slug = args.title.lower()
        slug = "".join(c if c.isalnum() or c == "-" else "-" for c in slug.replace(" ", "-"))
        slug = "-".join(part for part in slug.split("-") if part)
        try:
            date_obj = datetime.strptime(date_str, "%B %d, %Y")
            slug = f"{date_obj.strftime('%Y-%m-%d')}-{slug[:50]}"
        except ValueError:
            slug = f"{datetime.now().strftime('%Y-%m-%d')}-{slug[:50]}"

    # --- Deduplication check -------------------------------------------------
    # Strip "Best AI Workflow:" prefix if present to get just the pattern name
    workflow_name = args.title
    for prefix in ("Best AI Workflow: ", "Best AI Workflow:"):
        if workflow_name.startswith(prefix):
            workflow_name = workflow_name[len(prefix):]
            break
    if not args.no_dedup:
        existing = check_dedup(workflow_name, github_link)
        if existing:
            print(f"⚠️  DUPLICATE DETECTED: This workflow was already published!")
            print(f"   Name:  {existing.get('name')}")
            print(f"   Date:  {existing.get('date')}")
            print(f"   Slug:  {existing.get('slug')}")
            print(f"   Link:  {existing.get('github_link')}")
            print(f"\n   Use --no-dedup to force-publish anyway.")
            sys.exit(1)

    # --- Build body ----------------------------------------------------------
    final_body = build_post_body(
        articles_md=articles_md,
        best_pick_md=best_pick_md,
        takeaway_md=takeaway_md,
        github_link=github_link,
        date_str=date_str,
        brief_intro=brief_intro,
        workflow_name=workflow_name,
    )

    # --- Dry-run mode --------------------------------------------------------
    if args.dry_run:
        print("=" * 60)
        print("🔍 DRY RUN — nothing will be published")
        print("=" * 60)
        print(f"\nTitle:    {args.title}")
        if args.subtitle:
            print(f"Subtitle: {args.subtitle}")
        print(f"Date:     {date_str}")
        print(f"Slug:     {slug}")
        print(f"Tags:     {', '.join(tags) if tags else '(none)'}")
        print(f"Publish:  {'Yes' if args.publish else 'No (draft only)'}")
        if args.publish:
            print(f"Send:     {'Yes' if args.send else 'No (silent publish)'}")
        print(f"Articles: {len(articles_md)} chars")
        print(f"BestPick: {len(best_pick_md)} chars")
        print(f"Takeaway: {len(takeaway_md)} chars")
        print(f"Body:     {len(final_body)} chars")
        print(f"\n--- Preview (first 800 chars) ---")
        print(final_body[:800])
        print("\n---")
        return

    # --- Authenticate & publish ----------------------------------------------
    try:
        from substack import Api
        from substack.post import Post
    except ImportError:
        print("❌ ERROR: python-substack not installed.")
        print("   Run: pip install python-substack")
        sys.exit(1)

    auth_kwargs = resolve_auth()

    print(f"\n📝 Creating {'draft' if not args.publish else 'post'}...")
    print(f"   Date:     {date_str}")
    print(f"   Articles: {len(articles_md)} chars")
    print(f"   Body:     {len(final_body)} chars")

    api = Api(**auth_kwargs)
    user_id = api.get_user_id()
    print(f"   User ID:  {user_id}")

    post = Post(
        title=args.title,
        subtitle=args.subtitle or "",
        user_id=user_id,
        audience="everyone",
        write_comment_permissions="everyone",
    )

    post.from_markdown(final_body, api=api)
    draft_obj = post.get_draft()

    if args.seo_title:
        draft_obj["search_engine_title"] = args.seo_title
    if args.seo_description:
        draft_obj["search_engine_description"] = args.seo_description
    if slug:
        draft_obj["slug"] = slug

    result = api.post_draft(draft_obj)
    draft_id = result.get("id")
    if not draft_id:
        print(f"❌ ERROR: Failed to create draft. Response: {result}")
        sys.exit(1)

    print(f"✅ Draft created: ID={draft_id}")

    if tags:
        for tag in tags:
            try:
                api.add_tag_to_post(draft_id, tag)
                print(f"   🏷  Tagged: {tag}")
            except Exception as e:
                print(f"   ⚠️  Tag '{tag}' failed: {e}")

    api.prepublish_draft(draft_id)
    print(f"✅ Draft pre-published (validated)")

    if args.publish:
        api.publish_draft(draft_id, send=args.send, share_automatically=False)
        send_str = "email sent" if args.send else "silent"
        print(f"🚀 Published! ({send_str})")
        print(f"   View at: {auth_kwargs['publication_url']}/p/{slug}")

        # Record to dedup tracking
        record_published(workflow_name, github_link, date_str, slug)
        print(f"   📋 Recorded to {DEDUP_FILE}")
    else:
        pub_url = auth_kwargs.get("publication_url", "")
        print(f"📄 Draft saved (not published).")
        print(f"   Edit at: {pub_url}/publish/post/{draft_id}")

    print("\n✅ Done!")


if __name__ == "__main__":
    main()
