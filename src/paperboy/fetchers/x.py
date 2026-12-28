"""X (Twitter) fetcher via the X API v2 (requires Bearer token with read access)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import httpx

from paperboy.config import XSourceConfig
from paperboy.models import Candidate, candidate_id_for_url

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://api.twitter.com/2/tweets/search/recent"
_USERS_BY_URL = "https://api.twitter.com/2/users/by"
_USER_TWEETS_URL = "https://api.twitter.com/2/users/{user_id}/tweets"

_TWEET_FIELDS = "created_at,public_metrics,entities"
_USER_FIELDS = "name,username"
_EXPANSIONS = "author_id"


def _build_author_map(includes: dict) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for user in includes.get("users") or []:
        uid = user.get("id")
        if uid:
            result[uid] = {"username": user.get("username", ""), "name": user.get("name", "")}
    return result


def _tweet_to_candidate(tweet: dict, author_map: dict[str, dict], extra_tags: list[str]) -> Candidate | None:
    tweet_id = tweet.get("id")
    text = (tweet.get("text") or "").strip()
    if not tweet_id or not text:
        return None

    author_id = tweet.get("author_id") or ""
    author = author_map.get(author_id, {})
    username = author.get("username", "")

    tweet_url = f"https://x.com/{username}/status/{tweet_id}" if username else f"https://x.com/i/status/{tweet_id}"

    title = text[:110].rstrip()
    if len(text) > 110:
        title += "…"
    if username:
        title = f"@{username}: {title}"

    metrics = tweet.get("public_metrics") or {}
    likes = int(metrics.get("like_count") or 0)
    retweets = int(metrics.get("retweet_count") or 0)
    replies = int(metrics.get("reply_count") or 0)

    entities = tweet.get("entities") or {}
    external_url = None
    for u in entities.get("urls") or []:
        expanded = (u.get("expanded_url") or "").strip()
        if expanded and "twitter.com" not in expanded and "x.com" not in expanded:
            external_url = expanded
            break

    if external_url:
        candidate_url = external_url
        discussion_url = tweet_url
    else:
        candidate_url = tweet_url
        discussion_url = None

    return Candidate(
        id=candidate_id_for_url(candidate_url),
        title=title,
        url=candidate_url,
        source="x",
        discussion_url=discussion_url,
        summary=text[:400],
        tags=extra_tags,
        published_at=tweet.get("created_at"),
        meta={"likes": likes, "retweets": retweets, "replies": replies, "username": username},
    )


def _resolve_user_ids(
    usernames: list[str], client: httpx.Client, headers: dict[str, str]
) -> dict[str, dict]:
    """Resolve usernames to {user_id: {username, name}} via a single batch lookup."""
    if not usernames:
        return {}
    resp = client.get(
        _USERS_BY_URL,
        params={"usernames": ",".join(usernames), "user.fields": "name"},
        headers=headers,
    )
    resp.raise_for_status()
    result: dict[str, dict] = {}
    for user in resp.json().get("data") or []:
        uid = user.get("id")
        if uid:
            result[uid] = {"username": user.get("username", ""), "name": user.get("name", "")}
    return result


def fetch_x(
    cfg: XSourceConfig,
    client: httpx.Client,
    now: datetime,
    bearer_token: str | None = None,
) -> list[Candidate]:
    """Fetch recent tweets via X API v2 search and optional user timelines."""
    if not bearer_token:
        logger.debug("X fetcher skipped: no X_BEARER_TOKEN configured.")
        return []

    headers = {
        "Authorization": f"Bearer {bearer_token}",
        "User-Agent": "paperboy-curator/0.1",
    }
    results: list[Candidate] = []

    for query in cfg.queries:
        try:
            resp = client.get(
                _SEARCH_URL,
                params={
                    "query": f"{query} -is:retweet lang:en",
                    "max_results": min(max(cfg.per_query_limit, 10), 100),
                    "tweet.fields": _TWEET_FIELDS,
                    "user.fields": _USER_FIELDS,
                    "expansions": _EXPANSIONS,
                },
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            author_map = _build_author_map(data.get("includes") or {})
            tag = query.lower().replace(" ", "-")
            for tweet in data.get("data") or []:
                cand = _tweet_to_candidate(tweet, author_map, [tag])
                if cand is not None:
                    results.append(cand)
        except Exception as exc:  # noqa: BLE001
            logger.warning("X search query %r failed: %s", query, exc)

    clean_usernames = [u.lstrip("@").strip() for u in cfg.usernames if u.lstrip("@").strip()]
    if not clean_usernames:
        return results

    try:
        user_map = _resolve_user_ids(clean_usernames, client, headers)
    except Exception as exc:  # noqa: BLE001
        logger.warning("X user ID resolution failed: %s", exc)
        return results

    since = (now - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for user_id, info in user_map.items():
        uname = info.get("username", "")
        try:
            resp = client.get(
                _USER_TWEETS_URL.format(user_id=user_id),
                params={
                    "max_results": min(max(cfg.per_user_limit, 5), 100),
                    "tweet.fields": _TWEET_FIELDS,
                    "start_time": since,
                    "exclude": "retweets,replies",
                },
                headers=headers,
            )
            resp.raise_for_status()
            author_map_single = {user_id: info}
            for tweet in resp.json().get("data") or []:
                cand = _tweet_to_candidate(tweet, author_map_single, [uname.lower()])
                if cand is not None:
                    results.append(cand)
        except Exception as exc:  # noqa: BLE001
            logger.warning("X user @%s timeline fetch failed: %s", uname, exc)

    return results
