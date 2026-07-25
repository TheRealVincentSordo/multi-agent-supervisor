#!/usr/bin/env python3
"""
Publish a Markdown post to Substack.

Part of the ai-workflows daily automation: takes the morning brief's
Best Workflow Pick content and publishes it to a Substack newsletter,
linking back to the ai-workflows GitHub repo.

Usage:
    # Publish from a Markdown file (with title taken from first heading)
    python substack_publish.py post.md --title "My Post Title"

    # Dry-run: create draft but don't publish
    python substack_publish.py post.md --title "My Post" --dry-run

    # Publish immediately and send email to subscribers
    python substack_publish.py post.md --title "My Post" --publish --send

    # Custom tags, slug, SEO metadata
    python substack_publish.py post.md \\
        --title "Best AI Workflow" \\
        --subtitle "July 25, 2026" \\
        --tag ai --tag workflows \\
        --slug best-ai-workflow-2026-07-25 \\
        --publish
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Load .env if python-dotenv is available
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except ImportError:
    pass  # dotenv not installed — env vars must be set manually


def resolve_auth() -> dict:
    """Resolve Substack authentication from environment variables.

    Returns a dict of kwargs for substack.Api().
    Supports email/password or cookie-based auth.
    """
    publication_url = os.getenv("SUBSTACK_PUBLICATION_URL")
    if not publication_url:
        print("❌ ERROR: SUBSTACK_PUBLICATION_URL not set in .env")
        print("   Copy .env.example to .env and fill in your Substack URL.")
        sys.exit(1)

    kwargs: dict = {"publication_url": publication_url}

    # Method 1: Cookie string (preferred for unattended automation)
    cookie_string = os.getenv("SUBSTACK_COOKIE_STRING")
    if cookie_string:
        kwargs["cookies_string"] = cookie_string
        print(f"🔐 Authenticating via cookie string → {publication_url}")
        return kwargs

    # Method 2: Cookie JSON file
    cookies_path = os.getenv("SUBSTACK_COOKIES_PATH")
    if cookies_path and os.path.exists(cookies_path):
        kwargs["cookies_path"] = cookies_path
        print(f"🔐 Authenticating via cookies file → {publication_url}")
        return kwargs

    # Method 3: Email + password
    email = os.getenv("SUBSTACK_EMAIL")
    password = os.getenv("SUBSTACK_PASSWORD")
    if email and password:
        kwargs["email"] = email
        kwargs["password"] = password
        print(f"🔐 Authenticating as {email} → {publication_url}")
        return kwargs

    print("❌ ERROR: No Substack credentials found.")
    print("   Set one of these in .env:")
    print("     - SUBSTACK_COOKIE_STRING  (recommended)")
    print("     - SUBSTACK_COOKIES_PATH")
    print("     - SUBSTACK_EMAIL + SUBSTACK_PASSWORD")
    sys.exit(1)


def strip_frontmatter(markdown: str) -> str:
    """Strip YAML frontmatter / leading metadata from markdown content.

    The morning brief format has header lines like '# ☀️ Morning Brief...'
    followed by dates and separators. We strip everything before the
    'Best Workflow Pick' section.
    """
    lines = markdown.split("\n")
    start_idx = 0

    # Try to find the "Best Workflow Pick" or "🏆" marker
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## 🏆") or stripped.startswith("🏆"):
            start_idx = i
            break
        # Also look for "Best Workflow Pick" heading
        if "Best Workflow Pick" in stripped and stripped.startswith("##"):
            start_idx = i
            break

    if start_idx > 0:
        return "\n".join(lines[start_idx:])

    # Fallback: strip just the title/date header lines
    for i, line in enumerate(lines):
        if line.strip().startswith("---"):
            start_idx = i + 1
            break
    if start_idx == 0:
        # Strip first heading + date line if present
        if lines and lines[0].startswith("# "):
            start_idx = 1
            if len(lines) > 1 and lines[1].startswith("**"):
                start_idx = 2

    return "\n".join(lines[start_idx:])


def build_post_body(markdown_content: str, github_link: str, date_str: str) -> str:
    """Build the final Substack post body from the morning brief content.

    Adds a header with links back to the GitHub repo.
    """
    header = f"""*Daily AI Workflow Brief — {date_str}*

> 📁 **Code on GitHub:** [{github_link}]({github_link})
> 🏗️ **Full repo:** [ai-workflows](https://github.com/TheRealVincentSordo/ai-workflows)

---

"""
    return header + "\n" + markdown_content


def main():
    parser = argparse.ArgumentParser(
        description="Publish a Markdown post to Substack"
    )
    parser.add_argument(
        "markdown_file",
        type=str,
        help="Path to the Markdown file to publish",
    )
    parser.add_argument(
        "--title", "-t",
        required=True,
        type=str,
        help="Post title",
    )
    parser.add_argument(
        "--subtitle", "-s",
        type=str,
        default="",
        help="Post subtitle (optional)",
    )
    parser.add_argument(
        "--tag",
        action="append",
        dest="tags",
        default=[],
        help="Tag to apply (repeat for multiple). Defaults from SUBSTACK_DEFAULT_TAGS.",
    )
    parser.add_argument(
        "--slug",
        type=str,
        default="",
        help="URL slug (auto-generated from title if omitted)",
    )
    parser.add_argument(
        "--github-link",
        type=str,
        default="",
        help="Link to the workflow subdirectory on GitHub",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish immediately (otherwise creates draft only)",
    )
    parser.add_argument(
        "--send",
        action="store_true",
        help="Send email to subscribers on publish (requires --publish)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be published without actually doing it",
    )
    parser.add_argument(
        "--no-strip",
        action="store_true",
        help="Don't strip frontmatter — publish the full Markdown as-is",
    )
    parser.add_argument(
        "--seo-title",
        type=str,
        default="",
        help="SEO title (defaults to post title)",
    )
    parser.add_argument(
        "--seo-description",
        type=str,
        default="",
        help="SEO description",
    )

    args = parser.parse_args()

    # --- Read Markdown -------------------------------------------------------
    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"❌ ERROR: File not found: {args.markdown_file}")
        sys.exit(1)

    markdown_content = md_path.read_text()

    # --- Process content -----------------------------------------------------
    if not args.no_strip:
        markdown_content = strip_frontmatter(markdown_content)

    # --- Resolve tags --------------------------------------------------------
    tags = args.tags
    if not tags:
        default_tags = os.getenv("SUBSTACK_DEFAULT_TAGS", "")
        tags = [t.strip() for t in default_tags.split(",") if t.strip()]

    # --- Resolve date & slug ------------------------------------------------
    date_str = datetime.now().strftime("%B %d, %Y")
    slug = args.slug or ""
    if not slug:
        # Auto-generate from title: lowercase, replace spaces/special chars with hyphens
        slug = args.title.lower()
        slug = "".join(c if c.isalnum() or c == "-" else "-" for c in slug.replace(" ", "-"))
        slug = "-".join(part for part in slug.split("-") if part)
        # Add date prefix
        slug = f"{datetime.now().strftime('%Y-%m-%d')}-{slug[:50]}"

    # --- Build body with GitHub link -----------------------------------------
    github_link = args.github_link or "https://github.com/TheRealVincentSordo/ai-workflows"
    final_body = build_post_body(markdown_content, github_link, date_str)

    # --- Dry-run mode --------------------------------------------------------
    if args.dry_run:
        print("=" * 60)
        print("🔍 DRY RUN — nothing will be published")
        print("=" * 60)
        print(f"\nTitle:    {args.title}")
        if args.subtitle:
            print(f"Subtitle: {args.subtitle}")
        print(f"Slug:     {slug}")
        print(f"Tags:     {', '.join(tags) if tags else '(none)'}")
        print(f"Publish:  {'Yes' if args.publish else 'No (draft only)'}")
        if args.publish:
            print(f"Send:     {'Yes' if args.send else 'No (silent publish)'}")
        print(f"Source:   {args.markdown_file}")
        print(f"Body:     {len(final_body)} chars")
        print(f"\n--- Preview (first 500 chars) ---")
        print(final_body[:500])
        print("---")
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

    api = Api(**auth_kwargs)

    # Get the user ID
    user_id = api.get_user_id()
    print(f"   User ID: {user_id}")

    # Build the post from Markdown (using low-level API)
    post = Post(
        title=args.title,
        subtitle=args.subtitle or "",
        user_id=user_id,
        audience="everyone",
        write_comment_permissions="everyone",
    )

    # Convert Markdown to Substack draft format
    post.from_markdown(final_body, api=api)

    # Set SEO metadata and slug via the draft object
    draft_obj = post.get_draft()
    if args.seo_title:
        draft_obj["search_engine_title"] = args.seo_title
    if args.seo_description:
        draft_obj["search_engine_description"] = args.seo_description
    if slug:
        draft_obj["slug"] = slug

    # Create the draft via API
    result = api.post_draft(draft_obj)
    draft_id = result.get("id")
    if not draft_id:
        print(f"❌ ERROR: Failed to create draft. Response: {result}")
        sys.exit(1)

    print(f"✅ Draft created: ID={draft_id}")

    # Add tags (if any)
    if tags:
        for tag in tags:
            try:
                api.add_tag_to_post(draft_id, tag)
                print(f"   🏷  Tagged: {tag}")
            except Exception as e:
                print(f"   ⚠️  Tag '{tag}' failed: {e}")

    # Prepublish (required before publishing)
    api.prepublish_draft(draft_id)
    print(f"✅ Draft pre-published (validated)")

    if args.publish:
        api.publish_draft(
            draft_id,
            send=args.send,
            share_automatically=False,
        )
        send_str = "email sent" if args.send else "silent"
        print(f"🚀 Published! ({send_str})")
        print(f"   View at: {auth_kwargs['publication_url']}/p/{slug}")
    else:
        pub_url = auth_kwargs.get("publication_url", "")
        print(f"📄 Draft saved (not published).")
        print(f"   Edit at: {pub_url}/publish/post/{draft_id}")

    print("\n✅ Done!")


if __name__ == "__main__":
    main()
