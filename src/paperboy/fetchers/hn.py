"""Hacker News candidate fetcher via the Algolia HN Search API."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import httpx

from paperboy.config import HackerNewsConfig
from paperboy.models import Candidate, candidate_id_for_url

logger = logging.getLogger(__name__)

_ALGOLIA_SEARCH = "https://hn.algolia.com/api/v1/search"
_ALGOLIA_SEARCH_BY_DATE = "https://hn.algolia.com/api/v1/search_by_date"


def _hit_to_candidate(hit: dict, extra_tags: list[str]) -> Candidate | None:
    object_id = hit.get("objectID")
    title = (hit.get("title") or "").strip()
    if not object_id or not title:
        return None
    hn_url = f"https://news.ycombinator.com/item?id={object_id}"
    url = (hit.get("url") or "").strip() or hn_url
    points = hit.get("points") or 0
    comments = hit.get("num_comments") or 0
    summary = (hit.get("story_text") or "").strip()
    if not summary:
        summary = f"HN discussion: {points} points, {comments} comments."
    return Candidate(
        id=candidate_id_for_url(url),
        title=title,
        url=url,
        source="hacker_news",
        discussion_url=hn_url,
        summary=summary[:400],
        tags=extra_tags,
        published_at=hit.get("created_at"),
        meta={"points": points, "num_comments": comments, "hn_id": str(object_id)},
    )


def fetch_hn(cfg: HackerNewsConfig, client: httpx.Client, now: datetime) -> list[Candidate]:
    """Fetch Hacker News front-page stories and recent topic search hits."""
    results: list[Candidate] = []
    cutoff_ts = int((now - timedelta(hours=cfg.lookback_hours)).timestamp())

    try:
        resp = client.get(
            _ALGOLIA_SEARCH,
            params={"tags": "front_page", "hitsPerPage": cfg.front_page_limit},
        )
        resp.raise_for_status()
        for hit in resp.json().get("hits", []):
            cand = _hit_to_candidate(hit, ["front-page"])
            if cand is not None:
                results.append(cand)
    except Exception as exc:  # noqa: BLE001
        logger.warning("HN front page fetch failed: %s", exc)

    for query in cfg.queries:
        try:
            resp = client.get(
                _ALGOLIA_SEARCH_BY_DATE,
                params={
                    "query": query,
                    "tags": "story",
                    "numericFilters": f"created_at_i>{cutoff_ts}",
                    "hitsPerPage": cfg.per_query_limit,
                },
            )
            resp.raise_for_status()
            tag = query.lower().replace(" ", "-")
            for hit in resp.json().get("hits", []):
                cand = _hit_to_candidate(hit, [tag])
                if cand is not None:
                    results.append(cand)
        except Exception as exc:  # noqa: BLE001
            logger.warning("HN query %r failed: %s", query, exc)

    return results
