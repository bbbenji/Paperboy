"""Shared data models and URL canonicalization helpers."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, Field

_TRACKING_PARAMS = frozenset({"ref", "fbclid", "gclid"})


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO 8601 or RFC 2822 timestamp string into a UTC-aware datetime."""
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def is_within_hours(published_at: str | None, now: datetime, max_age_hours: float) -> bool:
    """Return True if published_at parses cleanly and is within max_age_hours of now."""
    dt = parse_timestamp(published_at)
    if dt is None:
        return False
    ref = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
    cutoff = ref.astimezone(UTC) - timedelta(hours=max_age_hours)
    return dt >= cutoff


def canonicalize_url(url: str) -> str:
    """Normalize a URL for deduplication by removing tracking params and fragments."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    kept_params = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    kept_params.sort()
    query = urlencode(kept_params, doseq=True)
    return urlunsplit((scheme, netloc, path, query, ""))


def candidate_id_for_url(url: str) -> str:
    """Return a deterministic 8-char lowercase hex ID for a URL."""
    canonical = canonicalize_url(url)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]


class Candidate(BaseModel):
    """Normalized item fetched from any source before curation."""

    id: str
    title: str
    url: str
    source: str
    discussion_url: str | None = None
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    published_at: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class DigestItem(BaseModel):
    """A candidate selected and ranked for the daily digest."""

    candidate: Candidate
    rank: int
    score: int = Field(ge=0, le=100)
    description: str
    reason: str
    tags: list[str] = Field(default_factory=list)
    exploration: bool = False


class FeedbackEvent(BaseModel):
    """A recorded like/dislike signal from a daily Paperboy GitHub Issue."""

    recorded_at: str
    issue_number: int
    item_id: str
    title: str
    url: str
    source: str
    tags: list[str] = Field(default_factory=list)
    sentiment: Literal["like", "dislike", "star"]
    description: str = ""
