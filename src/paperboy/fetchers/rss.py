"""Generic RSS/Atom feed fetcher and shared entry parser."""

from __future__ import annotations

import html
import logging
import re

import feedparser
import httpx

from paperboy.config import RSSSourceConfig
from paperboy.models import Candidate, candidate_id_for_url

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def _strip_html(text: str) -> str:
    unescaped = html.unescape(text or "")
    cleaned = _HTML_TAG_RE.sub(" ", unescaped)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def parse_feed_entries(
    content: bytes,
    source: str,
    default_tags: list[str],
    limit: int = 20,
) -> list[Candidate]:
    """Parse RSS/Atom bytes into normalized Candidate objects."""
    parsed = feedparser.parse(content)
    candidates: list[Candidate] = []
    for entry in parsed.entries[:limit]:
        url = str(entry.get("link") or "").strip()
        title = _strip_html(str(entry.get("title") or ""))
        if not url or not title:
            continue
        raw_summary = ""
        if entry.get("summary"):
            raw_summary = str(entry.summary)
        elif entry.get("content"):
            first = entry.content[0]
            raw_summary = str(first.get("value", "")) if isinstance(first, dict) else ""
        published = entry.get("published") or entry.get("updated")
        candidates.append(
            Candidate(
                id=candidate_id_for_url(url),
                title=title,
                url=url,
                source=source,
                summary=_strip_html(raw_summary)[:400],
                tags=list(default_tags),
                published_at=str(published) if published else None,
            )
        )
    return candidates


def fetch_rss(cfg: RSSSourceConfig, client: httpx.Client) -> list[Candidate]:
    """Fetch all configured RSS/Atom feeds with per-feed error isolation."""
    results: list[Candidate] = []
    headers = {"User-Agent": cfg.user_agent}

    for feed in cfg.feeds:
        try:
            resp = client.get(feed.url, headers=headers)
            resp.raise_for_status()
            entries = parse_feed_entries(
                resp.content,
                source=f"rss:{feed.name}",
                default_tags=feed.tags,
                limit=cfg.per_feed_limit,
            )
            results.extend(entries)
        except Exception as exc:  # noqa: BLE001
            logger.warning("RSS fetch for %s (%s) failed: %s", feed.name, feed.url, exc)

    return results


def fetch_youtube_channels(
    channel_ids: list[str],
    client: httpx.Client,
    per_channel_limit: int = 10,
) -> list[Candidate]:
    """Fetch recent uploads from YouTube channels via their standard public Atom RSS feed."""
    if not channel_ids:
        return []
    results: list[Candidate] = []
    headers = {"User-Agent": "paperboy-curator/0.1"}
    for channel_id in channel_ids:
        cid = channel_id.strip()
        if not cid:
            continue
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
        try:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            results.extend(
                parse_feed_entries(
                    resp.content,
                    source="youtube",
                    default_tags=["youtube", "video"],
                    limit=per_channel_limit,
                )
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("YouTube RSS fetch for %s failed: %s", cid, exc)
    return results
