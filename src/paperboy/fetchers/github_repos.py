"""GitHub repository search fetcher."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import httpx

from paperboy.config import GitHubSourceConfig
from paperboy.models import Candidate, candidate_id_for_url

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://api.github.com/search/repositories"


def fetch_github_repos(
    cfg: GitHubSourceConfig,
    client: httpx.Client,
    now: datetime,
    token: str | None = None,
) -> list[Candidate]:
    """Fetch recent/rising GitHub repositories matching configured queries."""
    results: list[Candidate] = []
    since_date = (now - timedelta(days=cfg.lookback_days)).date().isoformat()
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    for query in cfg.queries:
        full_query = f"{query} created:>={since_date} stars:>={cfg.min_stars}"
        try:
            resp = client.get(
                _SEARCH_URL,
                params={
                    "q": full_query,
                    "sort": "stars",
                    "order": "desc",
                    "per_page": cfg.per_query_limit,
                },
                headers=headers,
            )
            resp.raise_for_status()
            for item in resp.json().get("items", []):
                url = (item.get("html_url") or "").strip()
                title = (item.get("full_name") or "").strip()
                if not url or not title:
                    continue
                description = (item.get("description") or "").strip()
                stars = item.get("stargazers_count") or 0
                language = item.get("language") or ""
                topics = [str(t) for t in item.get("topics") or []][:5]
                results.append(
                    Candidate(
                        id=candidate_id_for_url(url),
                        title=title,
                        url=url,
                        source="github",
                        summary=description[:400],
                        tags=topics or [query.replace("topic:", "").lower()],
                        published_at=item.get("created_at") or item.get("pushed_at"),
                        meta={"stars": stars, "language": language},
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("GitHub query %r failed: %s", query, exc)

    return results
