"""Git-backed state persistence for seen items, feedback history, and taste profile."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from paperboy.models import FeedbackEvent


def load_seen(path: Path) -> dict[str, str]:
    """Load the candidate_id -> YYYY-MM-DD deduplication map."""
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items()}


def save_seen(path: Path, seen: dict[str, str]) -> None:
    """Write the deduplication map sorted by key for clean Git diffs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(seen, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def prune_seen(seen: dict[str, str], today: date, retention_days: int) -> dict[str, str]:
    """Drop entries older than retention_days relative to today."""
    cutoff = today - timedelta(days=retention_days)
    kept: dict[str, str] = {}
    for item_id, seen_date_str in seen.items():
        try:
            seen_date = date.fromisoformat(seen_date_str)
        except ValueError:
            continue
        if seen_date >= cutoff:
            kept[item_id] = seen_date_str
    return kept


def load_feedback_events(path: Path) -> list[FeedbackEvent]:
    """Load append-only FeedbackEvent records from a JSONL file."""
    if not path.exists():
        return []
    events: list[FeedbackEvent] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        events.append(FeedbackEvent.model_validate_json(line))
    return events


def append_feedback_events(path: Path, events: list[FeedbackEvent]) -> None:
    """Append FeedbackEvent records to a JSONL file."""
    if not events:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for ev in events:
            fh.write(ev.model_dump_json() + "\n")


def load_effective_feedback(
    events: list[FeedbackEvent],
) -> dict[tuple[int, str], FeedbackEvent]:
    """Reduce feedback events to the latest event per (issue_number, item_id)."""
    effective: dict[tuple[int, str], FeedbackEvent] = {}
    for ev in sorted(events, key=lambda e: e.recorded_at):
        effective[(ev.issue_number, ev.item_id)] = ev
    return effective


def load_taste(path: Path, topics: list[str] | None = None) -> str:
    """Read the Markdown taste profile, or generate a minimal seed from topics."""
    if path.exists():
        content = path.read_text(encoding="utf-8")
        if content.strip():
            return content
    if not topics:
        return ""
    topic_list = ", ".join(topics)
    return (
        "# Taste Profile\n\n"
        "> Auto-seeded from configured topics. Refined automatically as you vote on digest items.\n\n"
        "## Core Interests\n"
        f"- {topic_list}\n\n"
        "## Strongly Liked Patterns\n"
        "- Hands-on projects, working code, and practical engineering write-ups.\n\n"
        "## Disliked / Avoid\n"
        "- Clickbait, corporate press releases, vague hype without substance.\n\n"
        "## Preferred Sources & Formats\n"
        "- GitHub repos, release notes, technical posts, and concise analysis over marketing fluff.\n\n"
        "## Recent Adjustments Log\n"
        "- (none yet — vote on digest items to start refining)\n"
    )


def save_taste(path: Path, content: str) -> None:
    """Write the Markdown taste profile."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def load_mutes(path: Path) -> dict[str, list[str]]:
    """Load muted domains and sources from data/mutes.json."""
    empty: dict[str, list[str]] = {"domains": [], "sources": []}
    if not path.exists():
        return empty
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return empty
    data = json.loads(raw)
    if not isinstance(data, dict):
        return empty
    domains = sorted({str(d).strip().lower() for d in data.get("domains", []) if str(d).strip()})
    sources = sorted({str(s).strip().lower() for s in data.get("sources", []) if str(s).strip()})
    return {"domains": domains, "sources": sources}


def save_mutes(path: Path, mutes: dict[str, list[str]]) -> None:
    """Write sorted muted domains and sources for clean Git diffs."""
    normalized = {
        "domains": sorted({str(d).strip().lower() for d in mutes.get("domains", []) if str(d).strip()}),
        "sources": sorted({str(s).strip().lower() for s in mutes.get("sources", []) if str(s).strip()}),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalized, indent=2) + "\n", encoding="utf-8")


def load_health(path: Path) -> dict:
    """Load the last run's source health stats."""
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def save_health(path: Path, health: dict) -> None:
    """Write the last run's source health stats."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(health, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_saved(path: Path) -> dict[str, dict]:
    """Load synced bookmarks (item_id -> metadata dict) from data/saved.json."""
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def save_saved(path: Path, saved: dict[str, dict]) -> None:
    """Write synced bookmarks sorted by item ID for clean Git diffs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
