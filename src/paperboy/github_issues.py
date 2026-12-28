"""GitHub Issues checkbox feedback parsing and REST lifecycle client."""

from __future__ import annotations

import logging
import re
from typing import Literal

import httpx

from paperboy.models import FeedbackEvent

logger = logging.getLogger(__name__)

_CHECKBOX_RE = re.compile(
    r"^\s*-\s*\[([ xX])\]\s*.*?<!--\s*paperboy:item:([a-f0-9]+):(like|dislike|star)\s*-->"
)
_MUTE_RE = re.compile(r"<!--\s*paperboy:mute:(domain|source):([^\s>]+)\s*-->")
_SAVE_LINE_RE = re.compile(
    r"^\s*-\s*\[[xX]\]\s*Save\s+\[(.+?)\]\((https?://[^\s)]+)\)(?:\s*`([^`]*)`)?.*?<!--\s*paperboy:save:([a-f0-9]+)\s*-->"
)
_UNSAVE_RE = re.compile(r"<!--\s*paperboy:unsave:([a-f0-9]+)\s*-->")
_HEADING_RE = re.compile(r"^###\s+\d+\.\s+\[(.+?)\]\((https?://[^\s)]+)\)\s*$")
_META_TAG_RE = re.compile(r"`([^`]+)`")


def _parse_metadata_line(line: str) -> tuple[str, list[str], str]:
    """Parse `` `source` · `tag1` · score N — description `` into (source, tags, description)."""
    if " — " in line:
        prefix, description = line.split(" — ", 1)
    else:
        prefix, description = line, ""
    code_tokens = _META_TAG_RE.findall(prefix)
    if code_tokens:
        source = code_tokens[0]
        tags = code_tokens[1:]
    else:
        source = "unknown"
        tags = []
    return source, tags, description.strip()


def parse_issue_feedback(
    issue_number: int,
    body: str,
    recorded_at: str,
) -> list[FeedbackEvent]:
    """Extract unambiguous Like/Dislike checkbox signals from a Paperboy Issue body."""
    if not body:
        return []

    current_title = ""
    current_url = ""
    current_source = "unknown"
    current_tags: list[str] = []
    current_desc = ""
    expect_meta = False

    checked_by_item: dict[str, set[Literal["like", "dislike", "star"]]] = {}
    meta_by_item: dict[str, dict] = {}

    for line in body.splitlines():
        heading = _HEADING_RE.match(line.strip())
        if heading:
            current_title = heading.group(1).replace(r"\[", "[").replace(r"\]", "]").strip()
            current_url = heading.group(2).strip()
            current_source = "unknown"
            current_tags = []
            current_desc = ""
            expect_meta = True
            continue

        if expect_meta and line.strip():
            current_source, current_tags, current_desc = _parse_metadata_line(line.strip())
            expect_meta = False
            continue

        cb = _CHECKBOX_RE.match(line)
        if cb:
            mark, item_id, sentiment = cb.group(1), cb.group(2), cb.group(3)
            meta_by_item.setdefault(
                item_id,
                {
                    "title": current_title,
                    "url": current_url,
                    "source": current_source,
                    "tags": list(current_tags),
                    "description": current_desc,
                },
            )
            if mark.lower() == "x":
                checked_by_item.setdefault(item_id, set()).add(sentiment)  # type: ignore[arg-type]

    events: list[FeedbackEvent] = []
    for item_id, sentiments in checked_by_item.items():
        if "like" in sentiments and "dislike" in sentiments:
            logger.warning(
                "Issue #%d item %s has both Like and Dislike checked; skipping",
                issue_number,
                item_id,
            )
            continue
        if "star" in sentiments:
            sentiment: Literal["like", "dislike", "star"] = "star"
        elif len(sentiments) == 1:
            sentiment = next(iter(sentiments))
        else:
            continue
        meta = meta_by_item.get(item_id, {})
        events.append(
            FeedbackEvent(
                recorded_at=recorded_at,
                issue_number=issue_number,
                item_id=item_id,
                title=meta.get("title", ""),
                url=meta.get("url", ""),
                source=meta.get("source", "unknown"),
                tags=meta.get("tags", []),
                sentiment=sentiment,
                description=meta.get("description", ""),
            )
        )
    return events


def parse_mute_directives(body: str) -> tuple[list[str], list[str]]:
    """Extract muted domains and sources from paperboy:mute HTML comment markers."""
    if not body:
        return [], []
    domains: list[str] = []
    sources: list[str] = []
    for kind, value in _MUTE_RE.findall(body):
        clean = value.strip().lower()
        if not clean:
            continue
        if kind == "domain":
            domains.append(clean)
        elif kind == "source":
            sources.append(clean)
    return list(dict.fromkeys(domains)), list(dict.fromkeys(sources))


def parse_saved_directives(body: str) -> tuple[list[dict], list[str]]:
    """Extract saved bookmark entries and unsaved item IDs from issue HTML comments."""
    if not body:
        return [], []
    saved_entries: dict[str, dict] = {}
    unsaved_ids: list[str] = []
    for line in body.splitlines():
        m_save = _SAVE_LINE_RE.match(line)
        if m_save:
            title, url, source, item_id = m_save.groups()
            saved_entries[item_id] = {
                "id": item_id,
                "title": title.replace(r"\[", "[").replace(r"\]", "]").strip(),
                "url": url.strip(),
                "source": (source or "unknown").strip(),
            }
            continue
        for item_id in _UNSAVE_RE.findall(line):
            unsaved_ids.append(item_id.strip())
    return list(saved_entries.values()), list(dict.fromkeys(unsaved_ids))


def diff_feedback(
    parsed: list[FeedbackEvent],
    existing_effective: dict[tuple[int, str], FeedbackEvent],
) -> list[FeedbackEvent]:
    """Return only feedback events that are new or changed from existing effective state."""
    changed: list[FeedbackEvent] = []
    for ev in parsed:
        prev = existing_effective.get((ev.issue_number, ev.item_id))
        if prev is None or prev.sentiment != ev.sentiment:
            changed.append(ev)
    return changed


class GitHubIssuesClient:
    """Minimal REST client for Paperboy's daily digest issues."""

    def __init__(self, repo: str, token: str, client: httpx.Client | None = None) -> None:
        self.repo = repo
        self.base_url = f"https://api.github.com/repos/{repo}"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=20.0)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def ensure_label(
        self,
        name: str,
        color: str = "1d76db",
        description: str = "Paperboy daily digest",
    ) -> None:
        resp = self._client.post(
            f"{self.base_url}/labels",
            headers=self.headers,
            json={"name": name, "color": color, "description": description},
        )
        if resp.status_code == 422:
            # Label already exists.
            return
        resp.raise_for_status()

    def list_recent_digest_issues(self, label: str, since_iso: str) -> list[dict]:
        resp = self._client.get(
            f"{self.base_url}/issues",
            headers=self.headers,
            params={
                "labels": label,
                "state": "all",
                "since": since_iso,
                "per_page": 50,
            },
        )
        resp.raise_for_status()
        # Exclude pull requests returned by the /issues endpoint.
        return [item for item in resp.json() if "pull_request" not in item]

    def create_issue(self, title: str, body: str, label: str) -> dict:
        resp = self._client.post(
            f"{self.base_url}/issues",
            headers=self.headers,
            json={"title": title, "body": body, "labels": [label]},
        )
        resp.raise_for_status()
        return resp.json()

    def close_issue(self, issue_number: int) -> None:
        resp = self._client.patch(
            f"{self.base_url}/issues/{issue_number}",
            headers=self.headers,
            json={"state": "closed"},
        )
        resp.raise_for_status()

    def comment_issue(self, issue_number: int, body: str) -> dict:
        resp = self._client.post(
            f"{self.base_url}/issues/{issue_number}/comments",
            headers=self.headers,
            json={"body": body},
        )
        resp.raise_for_status()
        return resp.json()
