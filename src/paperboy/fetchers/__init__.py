"""Candidate fetcher aggregator with per-source error isolation, freshness, mutes, and health stats."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from paperboy.config import PaperboyConfig, RSSSourceConfig
from paperboy.dedup import deduplicate_stories
from paperboy.fetchers.github_repos import fetch_github_repos
from paperboy.fetchers.github_starred import fetch_starred_releases
from paperboy.fetchers.hn import fetch_hn
from paperboy.fetchers.mastodon import fetch_mastodon
from paperboy.fetchers.reddit import fetch_reddit
from paperboy.fetchers.rss import fetch_rss, fetch_youtube_channels
from paperboy.fetchers.telegram import fetch_telegram_channels
from paperboy.fetchers.bluesky import fetch_bluesky
from paperboy.fetchers.x import fetch_x
from paperboy.models import Candidate, canonicalize_url, is_within_hours
from paperboy.opml import parse_opml

logger = logging.getLogger(__name__)


def _host_of(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def _is_muted(item: Candidate, muted_domains: set[str], muted_sources: set[str]) -> bool:
    if muted_sources and item.source.lower() in muted_sources:
        return True
    if muted_domains:
        host = _host_of(item.url)
        if any(host == dom or host.endswith(f".{dom}") for dom in muted_domains):
            return True
    return False


def fetch_all_candidates(
    cfg: PaperboyConfig,
    client: httpx.Client | None = None,
    now: datetime | None = None,
    github_token: str | None = None,
    github_username: str | None = None,
    reddit_client_id: str | None = None,
    reddit_client_secret: str | None = None,
    reddit_feed_url: str | None = None,
    x_bearer_token: str | None = None,
    muted_domains: set[str] | None = None,
    muted_sources: set[str] | None = None,
    stats_out: dict | None = None,
) -> list[Candidate]:
    """Run all enabled fetchers, isolate errors, enforce freshness/mutes, and dedup."""
    current_time = now or datetime.now(tz=UTC)
    max_age_hours = cfg.digest.max_age_hours
    owns_client = client is None
    http = client or httpx.Client(timeout=20.0, follow_redirects=True)
    collected: list[Candidate] = []
    source_counts: dict[str, int] = {}
    errors: dict[str, str] = {}

    eff_muted_domains = {d.strip().lower().removeprefix("www.") for d in (muted_domains or set()) if d.strip()}
    eff_muted_sources = {s.strip().lower() for s in (muted_sources or set()) if s.strip()}

    try:
        rss_cfg = cfg.sources.rss
        if cfg.opml_url:
            try:
                opml_resp = http.get(cfg.opml_url, headers={"User-Agent": rss_cfg.user_agent})
                opml_resp.raise_for_status()
                extra_feeds = parse_opml(opml_resp.text)
                existing_urls = {f.url for f in rss_cfg.feeds}
                merged = list(rss_cfg.feeds) + [f for f in extra_feeds if f.url not in existing_urls]
                rss_cfg = RSSSourceConfig(
                    enabled=True,
                    user_agent=rss_cfg.user_agent,
                    per_feed_limit=rss_cfg.per_feed_limit,
                    feeds=merged,
                )
                logger.info("Loaded %d feeds from OPML_URL", len(extra_feeds))
            except Exception as exc:  # noqa: BLE001
                logger.warning("OPML_URL fetch/parse failed: %s", exc)
                errors["opml"] = type(exc).__name__

        tasks = []
        if cfg.sources.hacker_news.enabled:
            tasks.append(("hacker_news", lambda: fetch_hn(cfg.sources.hacker_news, http, current_time)))
        if cfg.sources.github.enabled:
            tasks.append(
                (
                    "github",
                    lambda: fetch_github_repos(cfg.sources.github, http, current_time, token=github_token),
                )
            )
        if cfg.sources.github_starred.enabled:
            tasks.append(
                (
                    "github_starred",
                    lambda: fetch_starred_releases(
                        cfg.sources.github_starred,
                        http,
                        username=github_username,
                        token=github_token,
                    ),
                )
            )
        if cfg.sources.reddit.enabled:
            tasks.append(
                (
                    "reddit",
                    lambda: fetch_reddit(
                        cfg.sources.reddit,
                        http,
                        client_id=reddit_client_id,
                        client_secret=reddit_client_secret,
                        feed_url=reddit_feed_url,
                    ),
                )
            )
        if cfg.sources.mastodon.enabled:
            tasks.append(("mastodon", lambda: fetch_mastodon(cfg.sources.mastodon, http)))
        if cfg.sources.x.enabled:
            tasks.append(("x", lambda: fetch_x(cfg.sources.x, http, current_time, bearer_token=x_bearer_token)))
        if cfg.sources.bluesky.enabled:
            tasks.append(("bluesky", lambda: fetch_bluesky(cfg.sources.bluesky, http, current_time)))
        if rss_cfg.enabled:
            tasks.append(("rss", lambda _cfg=rss_cfg: fetch_rss(_cfg, http)))
        if cfg.youtube_channel_ids:
            tasks.append(("youtube", lambda: fetch_youtube_channels(cfg.youtube_channel_ids, http)))
        if cfg.telegram_channels:
            tasks.append(("telegram", lambda: fetch_telegram_channels(cfg.telegram_channels, http)))

        for name, fn in tasks:
            try:
                items = fn()
                source_counts[name] = len(items)
                logger.info("Fetcher %s returned %d candidates", name, len(items))
                collected.extend(items)
            except Exception as exc:  # noqa: BLE001
                errors[name] = type(exc).__name__
                logger.warning("Fetcher %s failed: %s", name, exc)
    finally:
        if owns_client:
            http.close()

    deduped: dict[str, Candidate] = {}
    dropped_stale = 0
    dropped_muted = 0
    for item in collected:
        if not is_within_hours(item.published_at, current_time, max_age_hours):
            dropped_stale += 1
            continue
        if _is_muted(item, eff_muted_domains, eff_muted_sources):
            dropped_muted += 1
            continue
        if item.id not in deduped:
            clean_url = canonicalize_url(item.url)
            deduped[item.id] = item if clean_url == item.url else item.model_copy(update={"url": clean_url})
    if dropped_stale:
        logger.info("Dropped %d stale/undated candidates older than %dh", dropped_stale, max_age_hours)
    if dropped_muted:
        logger.info("Dropped %d muted domain/source candidates", dropped_muted)
    unique_url_items = list(deduped.values())
    clustered = deduplicate_stories(unique_url_items)
    collapsed = len(unique_url_items) - len(clustered)
    if collapsed:
        logger.info("Collapsed %d cross-source duplicate stories", collapsed)

    if stats_out is not None:
        stats_out.clear()
        stats_out.update(
            {
                "updated_at": current_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sources": source_counts,
                "errors": errors,
                "dropped_stale": dropped_stale,
                "dropped_muted": dropped_muted,
                "collapsed_dupes": collapsed,
                "kept_fresh": len(clustered),
            }
        )
    return clustered
