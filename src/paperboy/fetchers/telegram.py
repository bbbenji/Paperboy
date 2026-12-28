"""Public Telegram channel preview fetcher (no API key required)."""

from __future__ import annotations

import html
import logging
import re

import httpx

from paperboy.models import Candidate, candidate_id_for_url, canonicalize_url

logger = logging.getLogger(__name__)

_POST_SPLIT_RE = re.compile(r'data-post="([^"]+)"')
_TEXT_RE = re.compile(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.DOTALL)
_TIME_RE = re.compile(r'<time[^>]+datetime="([^"]+)"')
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _clean_text(raw: str) -> str:
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", html.unescape(raw or ""))).strip()


def parse_telegram_preview_html(page_html: str, channel: str, limit: int = 20) -> list[Candidate]:
    """Parse messages from a public https://t.me/s/<channel> preview HTML page."""
    clean_channel = channel.lstrip("@").strip()
    parts = _POST_SPLIT_RE.split(page_html)
    # parts alternates: [preamble, post_ref_1, block_1, post_ref_2, block_2, ...]
    items: list[Candidate] = []
    for i in range(1, len(parts) - 1, 2):
        post_ref, block = parts[i], parts[i + 1]
        text_match = _TEXT_RE.search(block)
        time_match = _TIME_RE.search(block)
        if not text_match or not time_match:
            continue
        text = _clean_text(text_match.group(1))
        if not text:
            continue
        url = canonicalize_url(f"https://t.me/{post_ref}")
        title = text[:110].rstrip()
        if len(text) > 110:
            title += "…"
        items.append(
            Candidate(
                id=candidate_id_for_url(url),
                title=title,
                url=url,
                source="telegram",
                summary=text[:400],
                tags=["telegram", clean_channel.lower()],
                published_at=time_match.group(1),
            )
        )
    return items[-limit:]


def fetch_telegram_channels(
    channels: list[str],
    client: httpx.Client,
    per_channel_limit: int = 15,
) -> list[Candidate]:
    """Fetch recent public posts from Telegram channels via t.me/s/<channel>."""
    if not channels:
        return []
    results: list[Candidate] = []
    for channel in channels:
        clean = channel.lstrip("@").strip()
        if not clean:
            continue
        try:
            resp = client.get(
                f"https://t.me/s/{clean}",
                headers={"User-Agent": "paperboy-curator/0.1"},
            )
            resp.raise_for_status()
            results.extend(parse_telegram_preview_html(resp.text, clean, limit=per_channel_limit))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Telegram channel @%s fetch failed: %s", clean, exc)
    return results
