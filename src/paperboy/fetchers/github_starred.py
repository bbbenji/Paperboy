"""GitHub starred-repository release watcher (no extra secrets required)."""

from __future__ import annotations

import logging

import httpx

from paperboy.config import StarredReleasesConfig
from paperboy.fetchers.rss import parse_feed_entries
from paperboy.models import Candidate

logger = logging.getLogger(__name__)

_STARRED_URL = "https://api.github.com/users/{username}/starred"


def fetch_starred_releases(
    cfg: StarredReleasesConfig,
    client: httpx.Client,
    username: str | None = None,
    token: str | None = None,
) -> list[Candidate]:
    """Check recent releases on a user's starred GitHub repositories via releases.atom."""
    target_user = (cfg.username or username or "").strip()
    if not target_user:
        logger.debug("Starred releases watcher skipped: no GitHub username configured.")
        return []

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        resp = client.get(
            _STARRED_URL.format(username=target_user),
            params={"per_page": min(100, cfg.max_repos), "sort": "updated", "direction": "desc"},
            headers=headers,
        )
        resp.raise_for_status()
        repos = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to list starred repos for %s: %s", target_user, exc)
        return []

    results: list[Candidate] = []
    for repo in repos[: cfg.max_repos]:
        full_name = (repo.get("full_name") or "").strip()
        if not full_name:
            continue
        atom_url = f"https://github.com/{full_name}/releases.atom"
        try:
            rel_resp = client.get(atom_url, headers={"User-Agent": "paperboy-curator/0.1"})
            if rel_resp.status_code == 404:
                continue
            rel_resp.raise_for_status()
            entries = parse_feed_entries(
                rel_resp.content,
                source="github_release",
                default_tags=["release", "starred"],
                limit=3,
            )
            for entry in entries:
                prefix = f"{full_name}: "
                title = entry.title if full_name.lower() in entry.title.lower() else prefix + entry.title
                results.append(entry.model_copy(update={"title": title}))
        except Exception as exc:  # noqa: BLE001
            logger.debug("Starred release check failed for %s: %s", full_name, exc)

    return results
