from datetime import date

from paperboy.formatter import (
    render_archive_index,
    render_digest_markdown,
    render_issue_body,
    render_job_summary,
)
from paperboy.models import Candidate, DigestItem


def _sample_item(rank: int = 1) -> DigestItem:
    cand = Candidate(
        id="abc12345",
        title="ESPHome 2026 Release",
        url="https://esphome.io/changelog",
        source="rss:esphome",
        summary="New Matter support.",
        tags=["esphome"],
    )
    return DigestItem(
        candidate=cand,
        rank=rank,
        score=94,
        description="Adds improved Matter sensor support and faster builds.",
        reason="Matches your ESPHome interest.",
        tags=["esphome", "home-assistant"],
        exploration=False,
    )


def test_render_digest_markdown_has_no_checkboxes_and_links_issue():
    md = render_digest_markdown(
        date(2026, 12, 28),
        [_sample_item()],
        issue_url="https://github.com/bbbenji/Paperboy/issues/1",
        view="detailed",
    )
    assert "Paperboy Digest — 2026-12-28" in md
    assert "https://esphome.io/changelog" in md
    assert "https://github.com/bbbenji/Paperboy/issues/1" in md
    assert "- [ ]" not in md
    assert "paperboy:item:" not in md


def test_render_digest_markdown_compact_and_balanced_views():
    items = [_sample_item(rank=1)]
    compact = render_digest_markdown(date(2026, 12, 28), items, view="compact")
    assert "1. [ESPHome 2026 Release](https://esphome.io/changelog) · `rss:esphome` · **94**" in compact
    assert "*Why:*" not in compact
    assert "Adds improved Matter" not in compact

    balanced = render_digest_markdown(date(2026, 12, 28), items, view="balanced")
    assert "**1. [ESPHome 2026 Release](https://esphome.io/changelog)**" in balanced
    assert "Adds improved Matter" in balanced
    assert "*Why:*" not in balanced


def test_render_issue_body_contains_like_dislike_markers():
    body = render_issue_body(
        date(2026, 12, 28),
        [_sample_item()],
        digest_path="digests/2026-12-28.md",
    )
    assert "### 1. [ESPHome 2026 Release](https://esphome.io/changelog)" in body
    assert "- [ ] 👍 Like <!-- paperboy:item:abc12345:like -->" in body
    assert "- [ ] 👎 Dislike <!-- paperboy:item:abc12345:dislike -->" in body
    assert "digests/2026-12-28.md" in body


def test_render_digest_markdown_includes_top_picks_when_enough_items():
    items = [_sample_item(rank=i) for i in range(1, 5)]
    md = render_digest_markdown(date(2026, 12, 28), items)
    assert "## Top Picks" in md
    assert "- **#1** [ESPHome 2026 Release]" in md


def test_render_archive_index_lists_digests_newest_first(tmp_path):
    (tmp_path / "2026-12-27.md").write_text(
        "# Paperboy Digest — 2026-12-27\n\n**Items:** 40 (ranked)\n**Top themes:** `linux`, `webdev`\n",
        encoding="utf-8",
    )
    (tmp_path / "2026-12-28.md").write_text(
        "# Paperboy Digest — 2026-12-28\n\n**Items:** 50 (ranked)\n**Top themes:** `esphome`, `hardware`\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("old index", encoding="utf-8")

    index = render_archive_index(tmp_path)
    assert index.index("2026-12-28.md") < index.index("2026-12-27.md")
    assert "| [2026-12-28](2026-12-28.md) | 50 | `esphome`, `hardware` |" in index
    assert "README.md" not in index


def test_render_job_summary_includes_stats_errors_and_top_stories():
    health = {
        "kept_fresh": 42,
        "dropped_stale": 10,
        "dropped_muted": 3,
        "collapsed_dupes": 5,
        "sources": {"hacker_news": 20, "rss:esphome": 22},
        "errors": {"telegram": "HTTPError"},
    }
    summary = render_job_summary(date(2026, 12, 29), health, [_sample_item(rank=1)])
    assert "## Paperboy Daily Digest — 2026-12-29" in summary
    assert "| Kept fresh | 42 |" in summary
    assert "| Dropped stale | 10 |" in summary
    assert "| `rss:esphome` | 22 |" in summary
    assert "- `telegram`: `HTTPError`" in summary
    assert "1. [ESPHome 2026 Release](https://esphome.io/changelog)" in summary
