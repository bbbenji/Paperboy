"""Configuration loading and validation for Paperboy."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator


class DigestConfig(BaseModel):
    min_items: int = 30
    max_items: int = 50
    exploration_ratio: float = 0.10
    seen_retention_days: int = 45
    max_age_hours: int = 24
    view: Literal["compact", "balanced", "detailed"] = "balanced"

    @model_validator(mode="after")
    def _validate_bounds(self) -> DigestConfig:
        if not (1 <= self.min_items <= self.max_items):
            raise ValueError(
                f"digest bounds must satisfy 1 <= min_items <= max_items "
                f"(got min_items={self.min_items}, max_items={self.max_items})"
            )
        if not (0.0 <= self.exploration_ratio <= 0.5):
            raise ValueError(
                f"exploration_ratio must be in [0.0, 0.5] (got {self.exploration_ratio})"
            )
        if self.seen_retention_days < 1:
            raise ValueError("seen_retention_days must be >= 1")
        if self.max_age_hours < 1:
            raise ValueError("max_age_hours must be >= 1")
        return self


class IssuesConfig(BaseModel):
    label: str = "paperboy-digest"
    feedback_label: str = "paperboy-feedback"
    create_daily_issue: bool = False
    lookback_days: int = 14
    auto_close_after_days: int = 7


class LLMConfig(BaseModel):
    provider: str | None = None
    model: str = "gemini-3.5-flash-lite"
    fallback_models: list[str] = Field(default_factory=lambda: ["gemini-3.5-flash", "gemini-2.5-flash-lite"])
    base_url: str | None = None
    max_candidates_per_batch: int = 120
    temperature: float = 0.2


class HackerNewsConfig(BaseModel):
    enabled: bool = True
    front_page_limit: int = 30
    lookback_hours: int = 48
    per_query_limit: int = 15
    queries: list[str] = Field(default_factory=list)


class GitHubSourceConfig(BaseModel):
    enabled: bool = True
    lookback_days: int = 7
    min_stars: int = 5
    per_query_limit: int = 20
    queries: list[str] = Field(default_factory=list)


class RedditSourceConfig(BaseModel):
    enabled: bool = False
    user_agent: str = "paperboy-curator/0.1 (personal GitHub Actions digest)"
    per_subreddit_limit: int = 25
    subreddits: list[str] = Field(default_factory=list)


class RSSFeedConfig(BaseModel):
    name: str
    url: str
    tags: list[str] = Field(default_factory=list)


class RSSSourceConfig(BaseModel):
    enabled: bool = True
    user_agent: str = "paperboy-curator/0.1 (personal GitHub Actions digest)"
    per_feed_limit: int = 20
    feeds: list[RSSFeedConfig] = Field(default_factory=list)


class MastodonSourceConfig(BaseModel):
    enabled: bool = True
    instance_url: str = "https://mastodon.social"
    per_tag_limit: int = 15
    languages: list[str] = Field(default_factory=lambda: ["en", "pl"])
    hashtags: list[str] = Field(default_factory=list)


class StarredReleasesConfig(BaseModel):
    enabled: bool = True
    username: str | None = None
    max_repos: int = 40


class XSourceConfig(BaseModel):
    enabled: bool = False
    per_query_limit: int = 20
    per_user_limit: int = 10
    queries: list[str] = Field(default_factory=list)
    usernames: list[str] = Field(default_factory=list)


class BlueskySourceConfig(BaseModel):
    enabled: bool = True
    per_query_limit: int = 20
    per_handle_limit: int = 10
    queries: list[str] = Field(default_factory=list)
    handles: list[str] = Field(default_factory=list)


class SourcesConfig(BaseModel):
    hacker_news: HackerNewsConfig = Field(default_factory=HackerNewsConfig)
    github: GitHubSourceConfig = Field(default_factory=GitHubSourceConfig)
    github_starred: StarredReleasesConfig = Field(default_factory=StarredReleasesConfig)
    reddit: RedditSourceConfig = Field(default_factory=RedditSourceConfig)
    mastodon: MastodonSourceConfig = Field(default_factory=MastodonSourceConfig)
    rss: RSSSourceConfig = Field(default_factory=RSSSourceConfig)
    x: XSourceConfig = Field(default_factory=XSourceConfig)
    bluesky: BlueskySourceConfig = Field(default_factory=BlueskySourceConfig)


class NotificationsConfig(BaseModel):
    ntfy_url: str = "https://ntfy.sh"
    ntfy_topic: str | None = None
    ntfy_token: str | None = None


class PaperboyConfig(BaseModel):
    timezone: str = "UTC"
    digest: DigestConfig = Field(default_factory=DigestConfig)
    issues: IssuesConfig = Field(default_factory=IssuesConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)
    topics: list[str] = Field(default_factory=list)
    youtube_channel_ids: list[str] = Field(default_factory=list)
    telegram_channels: list[str] = Field(default_factory=list)
    opml_url: str | None = None
    muted_domains: list[str] = Field(default_factory=list)
    muted_sources: list[str] = Field(default_factory=list)
    weekly_recap_enabled: bool = True
    weekly_recap_day: int = 6  # Sunday (Monday=0 .. Sunday=6)
    weather_city: str | None = None
    dynamic_queries_enabled: bool = False
    dynamic_queries_max: int = 4
    web_search_enabled: bool = False
    web_search_max_queries: int = 3
    sources: SourcesConfig = Field(default_factory=SourcesConfig)


def _parse_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def apply_env_overrides(cfg: PaperboyConfig, env: dict[str, str] | None = None) -> PaperboyConfig:
    """Apply optional environment-variable overrides so forks can rebase config.yaml cleanly."""
    source = env if env is not None else dict(os.environ)
    data = cfg.model_dump()

    def _get(key: str) -> str | None:
        val = source.get(key)
        return val.strip() if val is not None and val.strip() != "" else None

    if tz := (_get("PAPERBOY_TIMEZONE") or _get("TIMEZONE")):
        data["timezone"] = tz
    if topics := _get("PAPERBOY_TOPICS"):
        data["topics"] = _parse_csv(topics)

    # Digest options
    if (view := _get("DIGEST_VIEW")) and view.lower() in {"compact", "balanced", "detailed"}:
        data["digest"]["view"] = view.lower()
    if val := _get("DIGEST_MIN_ITEMS"):
        data["digest"]["min_items"] = int(val)
    if val := _get("DIGEST_MAX_ITEMS"):
        data["digest"]["max_items"] = int(val)
    if val := _get("DIGEST_MAX_AGE_HOURS"):
        data["digest"]["max_age_hours"] = int(val)
    if val := _get("DIGEST_EXPLORATION_RATIO"):
        data["digest"]["exploration_ratio"] = float(val)
    if val := _get("DIGEST_SEEN_RETENTION_DAYS"):
        data["digest"]["seen_retention_days"] = int(val)

    # Issues options
    if val := _get("CREATE_DAILY_ISSUE"):
        data["issues"]["create_daily_issue"] = _parse_bool(val)
    if val := _get("ISSUE_LABEL"):
        data["issues"]["label"] = val
    if val := _get("FEEDBACK_LABEL"):
        data["issues"]["feedback_label"] = val

    # LLM options
    if val := _get("LLM_PROVIDER"):
        data["llm"]["provider"] = val.lower()
    if val := _get("LLM_MODEL"):
        data["llm"]["model"] = val
    if val := _get("LLM_FALLBACK_MODELS"):
        data["llm"]["fallback_models"] = _parse_csv(val)
    if val := _get("LLM_BASE_URL"):
        data["llm"]["base_url"] = val
    if val := _get("LLM_TEMPERATURE"):
        data["llm"]["temperature"] = float(val)

    # Source overrides
    if val := _get("HN_ENABLED"):
        data["sources"]["hacker_news"]["enabled"] = _parse_bool(val)
    if val := _get("HN_QUERIES"):
        data["sources"]["hacker_news"]["queries"] = _parse_csv(val)

    if val := _get("GH_SOURCE_ENABLED"):
        data["sources"]["github"]["enabled"] = _parse_bool(val)
    if val := _get("GH_QUERIES"):
        data["sources"]["github"]["queries"] = _parse_csv(val)

    if val := _get("GH_STARRED_ENABLED"):
        data["sources"]["github_starred"]["enabled"] = _parse_bool(val)
    if val := _get("GH_STARRED_USERNAME"):
        data["sources"]["github_starred"]["username"] = val
    if val := _get("GH_STARRED_MAX_REPOS"):
        data["sources"]["github_starred"]["max_repos"] = int(val)

    if val := _get("MASTODON_ENABLED"):
        data["sources"]["mastodon"]["enabled"] = _parse_bool(val)
    if val := _get("MASTODON_INSTANCE_URL"):
        data["sources"]["mastodon"]["instance_url"] = val
    if val := _get("MASTODON_HASHTAGS"):
        data["sources"]["mastodon"]["hashtags"] = _parse_csv(val)
    if val := _get("MASTODON_LANGUAGES"):
        data["sources"]["mastodon"]["languages"] = _parse_csv(val)

    if val := _get("REDDIT_ENABLED"):
        data["sources"]["reddit"]["enabled"] = _parse_bool(val)
    if val := _get("REDDIT_SUBREDDITS"):
        data["sources"]["reddit"]["subreddits"] = _parse_csv(val)

    if val := _get("RSS_ENABLED"):
        data["sources"]["rss"]["enabled"] = _parse_bool(val)
    if val := _get("RSS_FEEDS_JSON"):
        parsed_feeds = json.loads(val)
        if isinstance(parsed_feeds, list):
            data["sources"]["rss"]["feeds"] = parsed_feeds

    if val := _get("X_ENABLED"):
        data["sources"]["x"]["enabled"] = _parse_bool(val)
    if val := _get("X_QUERIES"):
        data["sources"]["x"]["queries"] = _parse_csv(val)
    if val := _get("X_USERNAMES"):
        data["sources"]["x"]["usernames"] = _parse_csv(val)

    if val := _get("BLUESKY_ENABLED"):
        data["sources"]["bluesky"]["enabled"] = _parse_bool(val)
    if val := _get("BLUESKY_QUERIES"):
        data["sources"]["bluesky"]["queries"] = _parse_csv(val)
    if val := _get("BLUESKY_HANDLES"):
        data["sources"]["bluesky"]["handles"] = _parse_csv(val)

    # Notifications & v2 discovery/recap overrides
    if val := _get("NTFY_URL"):
        data["notifications"]["ntfy_url"] = val
    if val := _get("NTFY_TOPIC"):
        data["notifications"]["ntfy_topic"] = val
    if val := _get("NTFY_TOKEN"):
        data["notifications"]["ntfy_token"] = val
    if val := _get("YOUTUBE_CHANNEL_IDS"):
        data["youtube_channel_ids"] = _parse_csv(val)
    if val := _get("TELEGRAM_CHANNELS"):
        data["telegram_channels"] = _parse_csv(val)
    if val := _get("OPML_URL"):
        data["opml_url"] = val
    if val := _get("PAPERBOY_MUTED_DOMAINS"):
        data["muted_domains"] = [d.lower() for d in _parse_csv(val)]
    if val := _get("PAPERBOY_MUTED_SOURCES"):
        data["muted_sources"] = [s.lower() for s in _parse_csv(val)]
    if val := _get("WEEKLY_RECAP_ENABLED"):
        data["weekly_recap_enabled"] = _parse_bool(val)
    if val := _get("WEATHER_CITY"):
        data["weather_city"] = val.strip()
    if val := _get("DYNAMIC_QUERIES_ENABLED"):
        data["dynamic_queries_enabled"] = _parse_bool(val)
    if val := _get("DYNAMIC_QUERIES_MAX"):
        data["dynamic_queries_max"] = int(val)
    if val := _get("WEB_SEARCH_ENABLED"):
        data["web_search_enabled"] = _parse_bool(val)
    if val := _get("WEB_SEARCH_MAX_QUERIES"):
        data["web_search_max_queries"] = int(val)

    return PaperboyConfig.model_validate(data)


def load_config(path: Path | str = "config.yaml") -> PaperboyConfig:
    """Load and validate a Paperboy YAML configuration file with env-var overrides."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    cfg = PaperboyConfig.model_validate(raw)
    return apply_env_overrides(cfg)
