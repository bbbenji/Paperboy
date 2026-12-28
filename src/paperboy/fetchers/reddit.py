"""Reddit fetcher supporting private authenticated RSS feeds or official OAuth API."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import httpx

from paperboy.config import RedditSourceConfig
from paperboy.fetchers.rss import parse_feed_entries
from paperboy.models import Candidate, candidate_id_for_url

logger = logging.getLogger(__name__)

_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
_OAUTH_BASE = "https://oauth.reddit.com"


def _fetch_access_token(
    client: httpx.Client,
    client_id: str,
    client_secret: str,
    user_agent: str,
) -> str:
    resp = client.post(
        _TOKEN_URL,
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": user_agent},
    )
    resp.raise_for_status()
    token = resp.json().get("access_token")
    if not token:
        raise ValueError("Reddit OAuth response did not include access_token")
    return str(token)


def fetch_reddit(
    cfg: RedditSourceConfig,
    client: httpx.Client,
    client_id: str | None = None,
    client_secret: str | None = None,
    feed_url: str | None = None,
) -> list[Candidate]:
    """Fetch Reddit posts via private RSS feed URL (REDDIT_FEED_URL) or official OAuth API."""
    headers = {"User-Agent": cfg.user_agent}

    if feed_url:
        try:
            resp = client.get(feed_url, headers=headers)
            resp.raise_for_status()
            limit = min(100, max(cfg.per_subreddit_limit, len(cfg.subreddits) * 5))
            return parse_feed_entries(
                resp.content,
                source="reddit",
                default_tags=["reddit"],
                limit=limit,
            )
        except httpx.HTTPStatusError as exc:
            # Do not log feed_url because it contains a private Reddit token.
            logger.warning("Reddit private RSS feed fetch failed: HTTP %d", exc.response.status_code)
            return []
        except Exception as exc:  # noqa: BLE001
            # Do not log feed_url because it contains a private Reddit token.
            logger.warning("Reddit private RSS feed fetch failed: %s", type(exc).__name__)
            return []

    if not cfg.subreddits:
        return []
    if not client_id or not client_secret:
        logger.warning(
            "Reddit credentials (REDDIT_FEED_URL or REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET) "
            "not configured; skipping Reddit fetch."
        )
        return []

    try:
        token = _fetch_access_token(client, client_id, client_secret, cfg.user_agent)
        headers["Authorization"] = f"Bearer {token}"

        joined = "+".join(cfg.subreddits)
        limit = min(100, max(cfg.per_subreddit_limit, len(cfg.subreddits) * 5))
        resp = client.get(
            f"{_OAUTH_BASE}/r/{joined}/hot",
            params={"limit": limit, "raw_json": 1},
            headers=headers,
        )
        resp.raise_for_status()

        results: list[Candidate] = []
        for child in resp.json().get("data", {}).get("children", []):
            post = child.get("data") or {}
            if post.get("stickied"):
                continue
            title = (post.get("title") or "").strip()
            if not title:
                continue
            permalink = post.get("permalink") or ""
            reddit_url = f"https://www.reddit.com{permalink}" if permalink else None
            external_url = (post.get("url") or "").strip()
            url = external_url or reddit_url or ""
            if not url:
                continue
            created_utc = post.get("created_utc")
            published_at = (
                datetime.fromtimestamp(float(created_utc), tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                if created_utc is not None
                else None
            )
            subreddit = str(post.get("subreddit") or "reddit").lower()
            score = int(post.get("score") or 0)
            comments = int(post.get("num_comments") or 0)
            selftext = (post.get("selftext") or "").strip()
            summary = selftext if selftext else f"r/{subreddit}: {score} upvotes, {comments} comments."
            results.append(
                Candidate(
                    id=candidate_id_for_url(url),
                    title=title,
                    url=url,
                    source="reddit",
                    discussion_url=reddit_url,
                    summary=summary[:400],
                    tags=[subreddit],
                    published_at=published_at,
                    meta={"score": score, "num_comments": comments, "subreddit": subreddit},
                )
            )
        return results
    except Exception as exc:  # noqa: BLE001
        logger.warning("Reddit OAuth fetch failed: %s", exc)
        return []
