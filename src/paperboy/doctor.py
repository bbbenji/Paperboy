"""Self-check diagnostics command (paperboy --check)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from paperboy.config import load_config
from paperboy.llm import resolve_provider
from paperboy.state import load_feedback_events, load_mutes, load_seen


def run_doctor(config_path: Path = Path("config.yaml"), data_dir: Path = Path("data")) -> int:
    """Validate configuration, LLM provider setup, and state file integrity without leaking secrets."""
    ok = True
    print("Paperboy Self-Check")
    print("=" * 40)

    raw_rss_feeds = os.environ.get("RSS_FEEDS_JSON", "").strip()
    if raw_rss_feeds:
        try:
            parsed = json.loads(raw_rss_feeds)
            if not isinstance(parsed, list):
                print("[FAIL] RSS_FEEDS_JSON must be a JSON array of feed objects")
                return 1
        except json.JSONDecodeError as exc:
            print(f"[FAIL] RSS_FEEDS_JSON is invalid JSON: {exc}")
            return 1

    try:
        cfg = load_config(config_path)
        print(f"[OK]   Config loaded ({config_path}) — timezone={cfg.timezone}, view={cfg.digest.view}")
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] Config error: {exc}")
        return 1

    try:
        ZoneInfo(cfg.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        print(f"[FAIL] Invalid timezone '{cfg.timezone}': {exc}")
        ok = False

    try:
        provider, api_key = resolve_provider(cfg.llm.provider)
        key_state = "configured" if api_key else ("base_url only" if cfg.llm.base_url else "MISSING")
        level = "OK" if (api_key or cfg.llm.base_url) else "WARN"
        print(f"[{level:4s}] LLM provider={provider}, model={cfg.llm.model}, key={key_state}")
        if provider == "github" and not os.environ.get("GITHUB_TOKEN"):
            print("[WARN] LLM provider=github requires GITHUB_TOKEN")
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] LLM config error: {exc}")
        ok = False

    if cfg.sources.reddit.enabled:
        has_oauth = bool(os.environ.get("REDDIT_CLIENT_ID") and os.environ.get("REDDIT_CLIENT_SECRET"))
        has_rss = bool(os.environ.get("REDDIT_FEED_URL"))
        if not (has_oauth or has_rss):
            print(
                "[WARN] Reddit source is enabled without credentials "
                "(set REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET, or REDDIT_FEED_URL)"
            )

    if cfg.sources.x.enabled and not os.environ.get("X_BEARER_TOKEN"):
        print("[WARN] X source is enabled without X_BEARER_TOKEN")

    # State integrity checks
    for label, fn in (
        ("seen.json", lambda: f"{len(load_seen(data_dir / 'seen.json'))} entries"),
        ("feedback.jsonl", lambda: f"{len(load_feedback_events(data_dir / 'feedback.jsonl'))} events"),
        ("mutes.json", lambda: f"{len(load_mutes(data_dir / 'mutes.json')['domains'])} domains"),
        (
            "digests.json",
            lambda: f"{len(json.loads((data_dir / 'digests.json').read_text(encoding='utf-8')))} days"
            if (data_dir / "digests.json").exists()
            else "not created yet",
        ),
    ):
        try:
            detail = fn()
            print(f"[OK]   data/{label}: {detail}")
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] data/{label} corrupt: {exc}")
            ok = False

    enabled_sources = [
        name
        for name, flag in (
            ("hacker_news", cfg.sources.hacker_news.enabled),
            ("github", cfg.sources.github.enabled),
            ("github_starred", cfg.sources.github_starred.enabled),
            ("mastodon", cfg.sources.mastodon.enabled),
            ("rss", cfg.sources.rss.enabled),
            ("reddit", cfg.sources.reddit.enabled),
            ("x", cfg.sources.x.enabled),
            ("bluesky", cfg.sources.bluesky.enabled),
            ("youtube", bool(cfg.youtube_channel_ids)),
            ("telegram", bool(cfg.telegram_channels)),
            ("opml", bool(cfg.opml_url)),
        )
        if flag
    ]
    print(f"[OK]   Enabled sources ({len(enabled_sources)}): {', '.join(enabled_sources)}")

    if cfg.notifications.ntfy_topic:
        print(f"[OK]   ntfy notifications: enabled ({cfg.notifications.ntfy_url})")
    else:
        print("[INFO] ntfy notifications: disabled (set NTFY_TOPIC to enable)")

    return 0 if ok else 1
