import json
from datetime import date

from paperboy.models import Candidate, DigestItem
from paperboy.pages import build_site, update_digest_history


def _item(idx: int) -> DigestItem:
    c = Candidate(
        id=f"abc0000{idx}",
        title=f"Item {idx}",
        url=f"https://example.com/{idx}",
        source="hacker_news",
        tags=["esphome"],
    )
    return DigestItem(
        candidate=c,
        rank=idx,
        score=95 - idx,
        description=f"Desc {idx}",
        reason=f"Reason {idx}",
        tags=["esphome"],
    )


def test_update_digest_history_upserts_and_keeps_newest_first(tmp_path):
    p = tmp_path / "digests.json"
    update_digest_history(p, date(2026, 12, 27), [_item(1)], max_days=2)
    update_digest_history(p, date(2026, 12, 28), [_item(2)], max_days=2)
    history = update_digest_history(p, date(2026, 12, 26), [_item(3)], max_days=2)
    assert [d["date"] for d in history] == ["2026-12-28", "2026-12-27"]


def test_build_site_writes_index_html_and_digests_json(tmp_path):
    history = [{"date": "2026-12-28", "items": [{"id": "abc12345", "rank": 1, "title": "Hi", "url": "https://x.com", "source": "hn", "score": 90, "description": "d", "reason": "r", "tags": ["linux"]}]}]
    site_dir = tmp_path / "site"
    build_site(
        site_dir,
        history,
        repo="bbbenji/Paperboy",
        feedback_label="paperboy-feedback",
        default_view="compact",
        health={"sources": {"hn": 10}, "dropped_stale": 5},
    )
    html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "bbbenji/Paperboy" in html
    assert "paperboy-feedback" in html
    assert 'content="light dark"' in html
    assert 'id="topic-pills"' in html
    assert 'id="search"' in html
    assert 'id="tab-saved"' in html
    assert 'id="theme-toggle"' in html
    assert 'id="feedback-modal"' in html
    assert 'id="shortcuts-modal"' in html
    assert 'id="weather-city-input"' in html
    assert 'id="weather-geo-btn"' in html
    assert "paperboy_weather_loc" in html
    assert "ipapi.co" not in html
    assert "ipwho.is" not in html
    assert 'data-fonts="google"' in html
    assert "paperboy-research" in html
    assert "Ask Agent" in html
    assert "innerHTML" not in html
    assert "cdn.tailwindcss.com" not in html
    assert '<link href="https://fonts.googleapis.com' not in html
    assert "▲" in html
    assert "▼" in html
    assert json.loads((site_dir / "digests.json").read_text(encoding="utf-8")) == {
        "digests": history,
        "health": {"sources": {"hn": 10}, "dropped_stale": 5},
    }


def test_build_site_includes_saved_bookmarks_when_provided(tmp_path):
    site_dir = tmp_path / "site"
    saved = {"abc12345": {"id": "abc12345", "title": "Hi", "url": "https://x.com", "source": "hn"}}
    build_site(site_dir, [], repo="bbbenji/Paperboy", saved=saved)
    data = json.loads((site_dir / "digests.json").read_text(encoding="utf-8"))
    assert data["saved"] == saved
    html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "paperboy:save:" in html
    assert "paperboy:unsave:" in html
    assert 'href="feed.xml"' in html
    assert 'href="manifest.json"' in html
    assert (site_dir / "feed.xml").exists()
    feed_xml = (site_dir / "feed.xml").read_text(encoding="utf-8")
    assert "<feed" in feed_xml
    manifest = json.loads((site_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "Paperboy"
    assert manifest["display"] == "standalone"


def test_render_atom_feed_escapes_and_includes_entries():
    from paperboy.pages import render_atom_feed

    history = [
        {
            "date": "2026-12-29",
            "items": [
                {
                    "id": "abc12345",
                    "title": "A & B <Demo>",
                    "url": "https://example.com/ab?x=1&y=2",
                    "source": "hn",
                    "score": 92,
                    "description": "Nice & clean",
                }
            ],
        }
    ]
    xml = render_atom_feed(history, repo="bbbenji/Paperboy")
    assert "<title>A &amp; B &lt;Demo&gt;</title>" in xml
    assert "https://bbbenji.github.io/Paperboy/feed.xml" in xml
    assert "https://example.com/ab?x=1&amp;y=2" in xml
