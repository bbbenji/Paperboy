"""Bluesky fetcher via AT Protocol API (authenticated when credentials available, public fallback)."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta

import httpx

from paperboy.config import BlueskySourceConfig
from paperboy.models import Candidate, candidate_id_for_url

logger = logging.getLogger(__name__)

_PUBLIC_BASE = "https://public.api.bsky.app"
_AUTH_BASE = "https://bsky.social"


def _create_session(client: httpx.Client) -> str | None:
    """Authenticate and return a bearer token, or None if no credentials."""
    handle = os.environ.get("BLUESKY_HANDLE", "").strip()
    app_password = os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not handle or not app_password:
        return None
    try:
        resp = client.post(
            f"{_AUTH_BASE}/xrpc/com.atproto.server.createSession",
            json={"identifier": handle, "password": app_password},
        )
        resp.raise_for_status()
        token = resp.json().get("accessJwt")
        if token:
            logger.info("Bluesky authenticated as %s", handle)
        return token
    except Exception as exc:  # noqa: BLE001
        logger.warning("Bluesky authentication failed: %s", exc)
        return None


def _post_to_candidate(post: dict, extra_tags: list[str]) -> Candidate | None:
    record = post.get("record") or {}
    text = (record.get("text") or "").strip()
    if not text:
        return None

    author = post.get("author") or {}
    handle = author.get("handle") or ""
    display_name = author.get("displayName") or handle

    uri = post.get("uri") or ""
    # at://did:plc:xxx/app.bsky.feed.post/rkey -> https://bsky.app/profile/handle/post/rkey
    rkey = uri.rsplit("/", 1)[-1] if "/" in uri else ""
    post_url = f"https://bsky.app/profile/{handle}/post/{rkey}" if handle and rkey else ""
    if not post_url:
        return None

    title = text[:110].rstrip()
    if len(text) > 110:
        title += "…"
    if handle:
        title = f"@{handle}: {title}"

    likes = int(post.get("likeCount") or 0)
    reposts = int(post.get("repostCount") or 0)
    replies = int(post.get("replyCount") or 0)

    external_url = None
    embed = post.get("embed") or {}
    if embed.get("$type") == "app.bsky.embed.external#view":
        ext = embed.get("external") or {}
        external_url = (ext.get("uri") or "").strip() or None
    elif embed.get("$type") == "app.bsky.embed.recordWithMedia#view":
        media = embed.get("media") or {}
        if media.get("$type") == "app.bsky.embed.external#view":
            ext = media.get("external") or {}
            external_url = (ext.get("uri") or "").strip() or None

    if not external_url:
        for facet in record.get("facets") or []:
            for feature in facet.get("features") or []:
                if feature.get("$type") == "app.bsky.richtext.facet#link":
                    external_url = (feature.get("uri") or "").strip() or None
                    if external_url:
                        break
            if external_url:
                break

    if external_url and "bsky.app" not in external_url:
        candidate_url = external_url
        discussion_url = post_url
    else:
        candidate_url = post_url
        discussion_url = None

    published_at = record.get("createdAt") or post.get("indexedAt")

    return Candidate(
        id=candidate_id_for_url(candidate_url),
        title=title,
        url=candidate_url,
        source="bluesky",
        discussion_url=discussion_url,
        summary=text[:400],
        tags=extra_tags,
        published_at=published_at,
        meta={
            "likes": likes,
            "reposts": reposts,
            "replies": replies,
            "handle": handle,
            "display_name": display_name,
        },
    )


def fetch_bluesky(
    cfg: BlueskySourceConfig,
    client: httpx.Client,
    now: datetime,
) -> list[Candidate]:
    """Fetch recent Bluesky posts, using authenticated API when credentials are set."""
    token = _create_session(client)
    if token:
        api_base = _AUTH_BASE
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
    else:
        api_base = _PUBLIC_BASE
        headers = {"User-Agent": "paperboy-curator/0.1", "Accept": "application/json"}

    search_url = f"{api_base}/xrpc/app.bsky.feed.searchPosts"
    author_feed_url = f"{api_base}/xrpc/app.bsky.feed.getAuthorFeed"
    results: list[Candidate] = []

    since = (now - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")

    for query in cfg.queries:
        try:
            resp = client.get(
                search_url,
                params={
                    "q": query,
                    "limit": min(max(cfg.per_query_limit, 1), 100),
                    "sort": "latest",
                    "since": since,
                    "lang": "en",
                },
                headers=headers,
            )
            resp.raise_for_status()
            tag = query.lower().replace(" ", "-")
            for post in resp.json().get("posts") or []:
                cand = _post_to_candidate(post, [tag])
                if cand is not None:
                    results.append(cand)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Bluesky search query %r failed: %s", query, exc)

    for handle in cfg.handles:
        clean = handle.lstrip("@").strip()
        if not clean:
            continue
        try:
            resp = client.get(
                author_feed_url,
                params={
                    "actor": clean,
                    "limit": min(max(cfg.per_handle_limit, 1), 100),
                    "filter": "posts_no_replies",
                },
                headers=headers,
            )
            resp.raise_for_status()
            for item in resp.json().get("feed") or []:
                post = item.get("post") or {}
                cand = _post_to_candidate(post, [clean.split(".")[0].lower()])
                if cand is not None:
                    results.append(cand)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Bluesky author feed @%s failed: %s", clean, exc)

    return results
