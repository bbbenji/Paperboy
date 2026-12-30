from pathlib import Path

import pytest

from paperboy.config import load_config
from paperboy.models import candidate_id_for_url, canonicalize_url


def test_canonicalize_url_strips_tracking_params_and_trailing_slash():
    a = canonicalize_url("https://Example.com/post/?utm_source=hn&utm_medium=social&id=42#top")
    b = canonicalize_url("https://example.com/post?id=42")
    assert a == b
    assert candidate_id_for_url(a) == candidate_id_for_url(b)
    assert len(candidate_id_for_url(a)) == 8


def test_canonicalize_url_strips_ref_and_fbclid():
    a = canonicalize_url("https://example.com/article?fbclid=abc123&ref=reddit")
    assert a == "https://example.com/article"


def test_load_default_config_is_valid():
    cfg = load_config(Path("config.yaml"))
    assert cfg.timezone == "UTC"
    assert cfg.digest.min_items == 30
    assert cfg.digest.max_items == 50
    assert cfg.issues.label == "paperboy-digest"
    assert cfg.llm.model == "gemini-3.5-flash-lite"


def test_load_config_rejects_min_greater_than_max(tmp_path):
    bad = tmp_path / "config.yaml"
    bad.write_text("digest:\n  min_items: 60\n  max_items: 20\n")
    with pytest.raises(ValueError):
        load_config(bad)


def test_apply_env_overrides_configures_everything_without_editing_yaml():
    from paperboy.config import PaperboyConfig, apply_env_overrides

    base = PaperboyConfig()
    env = {
        "PAPERBOY_TIMEZONE": "America/New_York",
        "PAPERBOY_TOPICS": "rust, systems, ai",
        "DIGEST_VIEW": "compact",
        "DIGEST_MIN_ITEMS": "10",
        "DIGEST_MAX_ITEMS": "25",
        "LLM_PROVIDER": "anthropic",
        "LLM_MODEL": "claude-3-5-haiku-latest",
        "LLM_FALLBACK_MODELS": "claude-3-5-sonnet-latest",
        "MASTODON_HASHTAGS": "rust, linux",
        "MASTODON_LANGUAGES": "en",
        "GH_STARRED_ENABLED": "false",
        "RSS_FEEDS_JSON": '[{"name": "custom", "url": "https://example.com/rss", "tags": ["rust"]}]',
        "X_ENABLED": "true",
        "X_QUERIES": "open source, webdev",
        "X_USERNAMES": "@techguru, newsbot",
        "BLUESKY_ENABLED": "true",
        "BLUESKY_QUERIES": "rust, ai",
        "BLUESKY_HANDLES": "alice.bsky.social, bob.bsky.social",
    }
    updated = apply_env_overrides(base, env=env)
    assert updated.timezone == "America/New_York"
    assert updated.topics == ["rust", "systems", "ai"]
    assert updated.digest.view == "compact"
    assert updated.digest.min_items == 10
    assert updated.digest.max_items == 25
    assert updated.llm.provider == "anthropic"
    assert updated.llm.model == "claude-3-5-haiku-latest"
    assert updated.llm.fallback_models == ["claude-3-5-sonnet-latest"]
    assert updated.sources.mastodon.hashtags == ["rust", "linux"]
    assert updated.sources.mastodon.languages == ["en"]
    assert updated.sources.github_starred.enabled is False
    assert updated.sources.rss.feeds[0].name == "custom"
    assert updated.sources.x.enabled is True
    assert updated.sources.x.queries == ["open source", "webdev"]
    assert updated.sources.x.usernames == ["@techguru", "newsbot"]
    assert updated.sources.bluesky.enabled is True
    assert updated.sources.bluesky.queries == ["rust", "ai"]
    assert updated.sources.bluesky.handles == ["alice.bsky.social", "bob.bsky.social"]


def test_starter_config_has_no_personal_defaults():
    from pathlib import Path

    raw = Path("config.yaml").read_text(encoding="utf-8").lower()
    for token in (
        "chery-tiggo",
        "staffordshirebullterrier",
        "staffy",
        "staffordbullterriers",
        "jailbreak",
        "fpvdrone",
        "oscarliang",
    ):
        assert token not in raw, f"Personal default '{token}' found in starter config.yaml"
    cfg = load_config(Path("config.yaml"))
    assert cfg.topics
