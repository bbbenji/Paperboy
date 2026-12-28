from datetime import date

from paperboy.models import FeedbackEvent
from paperboy.state import (
    append_feedback_events,
    load_effective_feedback,
    load_feedback_events,
    load_seen,
    load_taste,
    prune_seen,
    save_seen,
    save_taste,
)


def test_seen_roundtrip_and_pruning(tmp_path):
    p = tmp_path / "seen.json"
    data = {"old11111": "2026-10-01", "new22222": "2026-12-20"}
    save_seen(p, data)
    loaded = load_seen(p)
    pruned = prune_seen(loaded, today=date(2026, 12, 28), retention_days=45)
    assert pruned == {"new22222": "2026-12-20"}


def test_load_missing_state_files_returns_empty(tmp_path):
    assert load_seen(tmp_path / "missing.json") == {}
    assert load_feedback_events(tmp_path / "missing.jsonl") == []
    assert load_taste(tmp_path / "missing.md") == ""


def test_load_taste_seeds_from_topics_when_missing(tmp_path):
    taste = load_taste(tmp_path / "missing.md", topics=["webdev", "ai", "linux"])
    assert "webdev, ai, linux" in taste
    assert "Core Interests" in taste
    assert "Disliked / Avoid" in taste


def test_load_taste_ignores_topics_when_file_exists(tmp_path):
    p = tmp_path / "taste.md"
    save_taste(p, "# My custom taste")
    taste = load_taste(p, topics=["webdev"])
    assert taste == "# My custom taste"


def test_feedback_append_and_latest_wins_effective_map(tmp_path):
    p = tmp_path / "feedback.jsonl"
    e1 = FeedbackEvent(
        recorded_at="2026-12-27T06:00:00Z",
        issue_number=10,
        item_id="abc12345",
        title="Post",
        url="https://example.com",
        source="hacker_news",
        tags=["webdev"],
        sentiment="like",
        description="desc",
    )
    e2 = e1.model_copy(
        update={"recorded_at": "2026-12-28T06:00:00Z", "sentiment": "dislike"}
    )
    append_feedback_events(p, [e1])
    append_feedback_events(p, [e2])
    loaded = load_feedback_events(p)
    assert len(loaded) == 2
    effective = load_effective_feedback(loaded)
    assert effective[(10, "abc12345")].sentiment == "dislike"


def test_taste_roundtrip(tmp_path):
    p = tmp_path / "taste.md"
    save_taste(p, "# Taste\n- Likes ESPHome")
    assert load_taste(p) == "# Taste\n- Likes ESPHome"


def test_mutes_and_health_roundtrip(tmp_path):
    from paperboy.state import load_health, load_mutes, save_health, save_mutes

    mp = tmp_path / "mutes.json"
    assert load_mutes(mp) == {"domains": [], "sources": []}
    save_mutes(mp, {"domains": [" Spam.com ", "spam.com"], "sources": ["RSS:Bad"]})
    assert load_mutes(mp) == {"domains": ["spam.com"], "sources": ["rss:bad"]}

    hp = tmp_path / "health.json"
    assert load_health(hp) == {}
    save_health(hp, {"sources": {"hn": 40}, "dropped_stale": 12})
    assert load_health(hp) == {"sources": {"hn": 40}, "dropped_stale": 12}


def test_saved_roundtrip(tmp_path):
    from paperboy.state import load_saved, save_saved

    sp = tmp_path / "saved.json"
    assert load_saved(sp) == {}
    data = {"abc12345": {"id": "abc12345", "title": "Saved Story", "url": "https://example.com", "source": "hn"}}
    save_saved(sp, data)
    assert load_saved(sp) == data
