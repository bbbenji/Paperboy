"""Mastodon public hashtag timeline fetcher (no API key required)."""

from __future__ import annotations

import html
import logging
import re
from urllib.parse import urlsplit

import httpx

from paperboy.config import MastodonSourceConfig
from paperboy.models import Candidate, candidate_id_for_url, canonicalize_url

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_HREF_RE = re.compile(r'<a\b[^>]*\bhref="([^"]+)"')


def _strip_html(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", _HTML_TAG_RE.sub(" ", html.unescape(text or ""))).strip()


def _extract_external_link(content_html: str, post_host: str) -> str | None:
    """Extract the first non-Mastodon link from post HTML content."""
    for href in _HREF_RE.findall(content_html or ""):
        href = href.strip()
        if not href.startswith("http"):
            continue
        link_host = urlsplit(href).netloc.lower()
        if link_host == post_host:
            continue
        if any(fedi in link_host for fedi in ("mastodon.", "mstdn.", "fosstodon.", "hachyderm.")):
            continue
        return href
    return None


def fetch_mastodon(cfg: MastodonSourceConfig, client: httpx.Client) -> list[Candidate]:
    """Fetch recent public posts from Mastodon hashtag timelines."""
    if not cfg.hashtags:
        return []

    base = cfg.instance_url.rstrip("/")
    allowed_langs = {lang.lower() for lang in cfg.languages}
    results: list[Candidate] = []
    for tag in cfg.hashtags:
        clean_tag = tag.lstrip("#").strip()
        if not clean_tag:
            continue
        try:
            resp = client.get(
                f"{base}/api/v1/timelines/tag/{clean_tag}",
                params={"limit": cfg.per_tag_limit},
            )
            resp.raise_for_status()
            for post in resp.json():
                post_lang = (post.get("language") or "").lower()
                if allowed_langs and post_lang and post_lang not in allowed_langs:
                    continue
                card = post.get("card") or {}
                card_url = (card.get("url") or "").strip()
                post_url = (post.get("url") or "").strip()
                content_html = str(post.get("content") or "")
                post_host = urlsplit(post_url).netloc.lower() if post_url else ""
                body_link = _extract_external_link(content_html, post_host) if not card_url else None
                raw_url = card_url or body_link or post_url
                if not raw_url:
                    continue
                url = canonicalize_url(raw_url)
                discussion_url = canonicalize_url(post_url) if post_url and canonicalize_url(post_url) != url else None
                content = _strip_html(str(post.get("content") or ""))
                title = (card.get("title") or "").strip()
                if not title:
                    title = content[:110].rstrip()
                    if len(content) > 110:
                        title += "…"
                if not title:
                    continue
                summary = (card.get("description") or "").strip() or content
                favourites = int(post.get("favourites_count") or 0)
                reblogs = int(post.get("reblogs_count") or 0)
                results.append(
                    Candidate(
                        id=candidate_id_for_url(url),
                        title=title,
                        url=url,
                        source="mastodon",
                        discussion_url=discussion_url,
                        summary=summary[:400],
                        tags=[clean_tag.lower()],
                        published_at=post.get("created_at"),
                        meta={"favourites": favourites, "reblogs": reblogs},
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Mastodon hashtag #%s fetch failed: %s", clean_tag, exc)

    return results
