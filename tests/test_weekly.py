from datetime import date

from paperboy.weekly import render_weekly_recap, select_weekly_highlights, week_label_for


def test_select_weekly_highlights_dedupes_and_filters_window():
    history = [
        {"date": "2026-12-28", "items": [{"id": "a", "title": "A", "url": "https://a", "score": 90, "source": "hn"}]},
        {"date": "2026-12-26", "items": [{"id": "a", "title": "A old", "url": "https://a", "score": 70, "source": "hn"}, {"id": "b", "title": "B", "url": "https://b", "score": 85, "source": "github"}]},
        {"date": "2026-12-10", "items": [{"id": "old", "title": "Too old", "url": "https://old", "score": 99, "source": "hn"}]},
    ]
    highlights = select_weekly_highlights(history, date(2026, 12, 28), limit=10)
    assert [it["id"] for it in highlights] == ["a", "b"]
    assert highlights[0]["score"] == 90


def test_render_weekly_recap_contains_summary_and_items():
    label = week_label_for(date(2026, 12, 28))
    md = render_weekly_recap(
        label,
        [{"title": "Item 1", "url": "https://x", "source": "hn", "score": 92, "digest_date": "2026-12-28", "description": "Desc"}],
        summary="- Big week for ESPHome",
    )
    assert f"Paperboy Weekly Recap — {label}" in md
    assert "Big week for ESPHome" in md
    assert "[Item 1](https://x)" in md
