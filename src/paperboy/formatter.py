"""Markdown renderers for the daily digest file and feedback GitHub Issue."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path
import re

from paperboy.models import DigestItem

_DIGEST_FILE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")
_ITEMS_LINE_RE = re.compile(r"^\*\*Items:\*\*\s*(\d+)")
_THEMES_LINE_RE = re.compile(r"^\*\*Top themes:\*\*\s*(.+)$")


def _escape_link_text(text: str) -> str:
    return text.replace("[", r"\[").replace("]", r"\]").replace("\n", " ").strip()


def _format_tags(tags: list[str]) -> str:
    return " · ".join(f"`{tag}`" for tag in tags) if tags else "`general`"


def _source_link_md(item: DigestItem) -> str:
    disc = item.candidate.discussion_url
    if disc and disc != item.candidate.url:
        label = "hn" if item.candidate.source == "hacker_news" else "thread"
        return f" · [{label}]({disc})"
    return ""


def render_digest_markdown(
    digest_date: date,
    items: list[DigestItem],
    issue_url: str | None = None,
    view: str = "balanced",
    reader_url: str | None = None,
) -> str:
    """Render a daily Markdown digest in compact, balanced, or detailed view."""
    tag_counts = Counter(tag for item in items for tag in item.tags)
    top_tags = [tag for tag, _ in tag_counts.most_common(6)]

    lines = [
        f"# Paperboy Digest — {digest_date.isoformat()}",
        "",
        f"**Items:** {len(items)} (ranked most → least likely to interest you)",
    ]
    if top_tags:
        lines.append(f"**Top themes:** {', '.join(f'`{t}`' for t in top_tags)}")
    if reader_url:
        lines.append(f"**Reader:** [Open interactive reader (switch views & like/dislike)]({reader_url})")
    elif issue_url:
        lines.append(f"**Feedback:** [Like / dislike items in today's issue]({issue_url})")

    if view == "compact":
        lines.extend(["", "---", ""])
        for item in items:
            title = _escape_link_text(item.candidate.title)
            lines.append(
                f"{item.rank}. [{title}]({item.candidate.url}) · `{item.candidate.source}` · **{item.score}**{_source_link_md(item)}"
            )
        return "\n".join(lines).rstrip() + "\n"

    if len(items) >= 3:
        lines.extend(["", "## Top Picks", ""])
        for item in items[:5]:
            title = _escape_link_text(item.candidate.title)
            lines.append(
                f"- **#{item.rank}** [{title}]({item.candidate.url}) — *score {item.score}* (`{item.candidate.source}`)"
            )

    lines.extend(["", "---", ""])

    if view == "balanced":
        for item in items:
            title = _escape_link_text(item.candidate.title)
            desc = item.description.replace("\n", " ").strip()
            lines.append(
                f"**{item.rank}. [{title}]({item.candidate.url})** · `{item.candidate.source}` · **{item.score}**{_source_link_md(item)}  "
            )
            lines.append(desc)
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    # detailed view
    for item in items:
        title = _escape_link_text(item.candidate.title)
        meta_parts = [f"`{item.candidate.source}`", _format_tags(item.tags), f"score **{item.score}**"]
        if item.candidate.discussion_url and item.candidate.discussion_url != item.candidate.url:
            label = "hn" if item.candidate.source == "hacker_news" else "thread"
            meta_parts.append(f"[{label}]({item.candidate.discussion_url})")
        if item.exploration:
            meta_parts.append("`exploration`")
        lines.append(f"### {item.rank}. [{title}]({item.candidate.url})")
        lines.append(" · ".join(meta_parts))
        lines.append("")
        lines.append(item.description.strip())
        if item.reason.strip():
            lines.append(f"*Why:* {item.reason.strip()}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_issue_body(
    digest_date: date,
    items: list[DigestItem],
    digest_path: str,
) -> str:
    """Render the single daily GitHub Issue body with clickable Like/Dislike checkboxes."""
    lines = [
        f"## Paperboy Digest — {digest_date.isoformat()}",
        "",
        f"Reading copy: `{digest_path}` ({len(items)} items, ranked best → least).",
        "",
        "Click **Star**, **Like** or **Dislike** on any items below — Paperboy reads your checks during the next daily run to refine your taste profile.",
        "",
        "---",
        "",
    ]

    for item in items:
        title = _escape_link_text(item.candidate.title)
        tags_str = _format_tags(item.tags)
        description = item.description.replace("\n", " ").strip()
        lines.append(f"### {item.rank}. [{title}]({item.candidate.url})")
        lines.append(f"`{item.candidate.source}` · {tags_str} · score {item.score} — {description}")
        lines.append(f"- [ ] ⭐ Star <!-- paperboy:item:{item.candidate.id}:star -->")
        lines.append(f"- [ ] 👍 Like <!-- paperboy:item:{item.candidate.id}:like -->")
        lines.append(f"- [ ] 👎 Dislike <!-- paperboy:item:{item.candidate.id}:dislike -->")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_archive_index(digests_dir: Path) -> str:
    """Build a reverse-chronological digests/README.md index of all daily digests."""
    files = sorted(
        (p for p in digests_dir.glob("*.md") if _DIGEST_FILE_RE.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    lines = [
        "# Paperboy Digest Archive",
        "",
        "Daily curated digests ordered newest first.",
        "",
        "| Date | Items | Top themes |",
        "| --- | ---: | --- |",
    ]
    for path in files:
        day = path.stem
        item_count = "—"
        themes = "—"
        for raw_line in path.read_text(encoding="utf-8").splitlines()[:10]:
            m_items = _ITEMS_LINE_RE.match(raw_line)
            if m_items:
                item_count = m_items.group(1)
            m_themes = _THEMES_LINE_RE.match(raw_line)
            if m_themes:
                themes = m_themes.group(1).strip()
        lines.append(f"| [{day}]({path.name}) | {item_count} | {themes} |")
    if not files:
        lines.append("| *(No digests yet)* | 0 | — |")
    return "\n".join(lines).rstrip() + "\n"


def render_job_summary(
    digest_date: date,
    health: dict | None,
    items: list[DigestItem],
) -> str:
    """Render a compact Markdown summary for GITHUB_STEP_SUMMARY."""
    h = health or {}
    sources: dict[str, int] = h.get("sources") or {}
    errors: dict[str, str] = h.get("errors") or {}

    lines = [
        f"## Paperboy Daily Digest — {digest_date.isoformat()}",
        "",
        f"Curated **{len(items)}** items.",
        "",
        "### Pipeline stats",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Kept fresh | {h.get('kept_fresh', 0)} |",
        f"| Dropped stale | {h.get('dropped_stale', 0)} |",
        f"| Dropped muted | {h.get('dropped_muted', 0)} |",
        f"| Collapsed duplicates | {h.get('collapsed_dupes', 0)} |",
    ]

    if sources:
        lines.extend(["", "### Sources", "", "| Source | Items |", "| --- | ---: |"])
        for src, count in sorted(sources.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| `{src}` | {count} |")

    if errors:
        lines.extend(["", "### Source errors", ""])
        for src, err in sorted(errors.items()):
            lines.append(f"- `{src}`: `{err}`")

    if items:
        lines.extend(["", "### Top 5 stories", ""])
        for item in items[:5]:
            title = _escape_link_text(item.candidate.title)
            lines.append(
                f"{item.rank}. [{title}]({item.candidate.url}) · `{item.candidate.source}` · **{item.score}**"
            )

    return "\n".join(lines).rstrip() + "\n"
