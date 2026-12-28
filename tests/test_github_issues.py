from datetime import date

import httpx

from paperboy.formatter import render_issue_body
from paperboy.github_issues import (
    GitHubIssuesClient,
    diff_feedback,
    parse_issue_feedback,
)
from paperboy.models import Candidate, DigestItem, FeedbackEvent


def _sample_items() -> list[DigestItem]:
    c1 = Candidate(
        id="aaa11111",
        title="ESPHome Matter Sensors",
        url="https://example.com/esphome-matter",
        source="rss:esphome",
        tags=["esphome"],
    )
    c2 = Candidate(
        id="bbb22222",
        title="Generic Crypto News",
        url="https://example.com/crypto",
        source="hacker_news",
        tags=["general-tech"],
    )
    return [
        DigestItem(
            candidate=c1,
            rank=1,
            score=95,
            description="Practical ESPHome sensor guide.",
            reason="Matches ESPHome.",
            tags=["esphome", "home-assistant"],
        ),
        DigestItem(
            candidate=c2,
            rank=2,
            score=50,
            description="Unrelated crypto article.",
            reason="Exploration.",
            tags=["general-tech"],
        ),
    ]


def test_parse_issue_feedback_roundtrip_single_like_and_dislike():
    body = render_issue_body(date(2026, 12, 28), _sample_items(), "digests/2026-12-28.md")
    body = body.replace(
        "- [ ] 👍 Like <!-- paperboy:item:aaa11111:like -->",
        "- [x] 👍 Like <!-- paperboy:item:aaa11111:like -->",
    )
    body = body.replace(
        "- [ ] 👎 Dislike <!-- paperboy:item:bbb22222:dislike -->",
        "- [X] 👎 Dislike <!-- paperboy:item:bbb22222:dislike -->",
    )

    events = parse_issue_feedback(issue_number=7, body=body, recorded_at="2026-12-28T06:00:00Z")
    assert len(events) == 2
    by_id = {ev.item_id: ev for ev in events}

    liked = by_id["aaa11111"]
    assert liked.sentiment == "like"
    assert liked.title == "ESPHome Matter Sensors"
    assert liked.url == "https://example.com/esphome-matter"
    assert liked.source == "rss:esphome"
    assert liked.tags == ["esphome", "home-assistant"]
    assert liked.description == "Practical ESPHome sensor guide."

    disliked = by_id["bbb22222"]
    assert disliked.sentiment == "dislike"
    assert disliked.source == "hacker_news"


def test_parse_issue_feedback_star_wins_over_like():
    body = render_issue_body(date(2026, 12, 28), _sample_items(), "digests/2026-12-28.md")
    body = body.replace(
        "- [ ] ⭐ Star <!-- paperboy:item:aaa11111:star -->",
        "- [x] ⭐ Star <!-- paperboy:item:aaa11111:star -->",
    )
    body = body.replace(
        "- [ ] 👍 Like <!-- paperboy:item:aaa11111:like -->",
        "- [x] 👍 Like <!-- paperboy:item:aaa11111:like -->",
    )
    events = parse_issue_feedback(issue_number=7, body=body, recorded_at="2026-12-28T06:00:00Z")
    by_id = {ev.item_id: ev for ev in events}
    assert by_id["aaa11111"].sentiment == "star"


def test_parse_issue_feedback_star_alone():
    body = render_issue_body(date(2026, 12, 28), _sample_items(), "digests/2026-12-28.md")
    body = body.replace(
        "- [ ] ⭐ Star <!-- paperboy:item:aaa11111:star -->",
        "- [x] ⭐ Star <!-- paperboy:item:aaa11111:star -->",
    )
    events = parse_issue_feedback(issue_number=7, body=body, recorded_at="2026-12-28T06:00:00Z")
    assert len(events) == 1
    assert events[0].sentiment == "star"
    assert events[0].title == "ESPHome Matter Sensors"


def test_parse_issue_feedback_ignores_both_checked():
    body = render_issue_body(date(2026, 12, 28), _sample_items(), "digests/2026-12-28.md")
    body = body.replace(
        "- [ ] 👍 Like <!-- paperboy:item:aaa11111:like -->",
        "- [x] 👍 Like <!-- paperboy:item:aaa11111:like -->",
    )
    body = body.replace(
        "- [ ] 👎 Dislike <!-- paperboy:item:aaa11111:dislike -->",
        "- [x] 👎 Dislike <!-- paperboy:item:aaa11111:dislike -->",
    )
    events = parse_issue_feedback(issue_number=7, body=body, recorded_at="2026-12-28T06:00:00Z")
    assert events == []


def test_parse_issue_feedback_ignores_unchecked():
    body = render_issue_body(date(2026, 12, 28), _sample_items(), "digests/2026-12-28.md")
    events = parse_issue_feedback(issue_number=7, body=body, recorded_at="2026-12-28T06:00:00Z")
    assert events == []


def test_diff_feedback_emits_only_new_or_changed():
    e_same = FeedbackEvent(
        recorded_at="2026-12-28T06:00:00Z",
        issue_number=7,
        item_id="aaa11111",
        title="ESPHome",
        url="https://example.com/1",
        source="rss:esphome",
        tags=["esphome"],
        sentiment="like",
        description="desc",
    )
    e_changed = e_same.model_copy(update={"item_id": "bbb22222", "sentiment": "dislike"})
    e_new = e_same.model_copy(update={"item_id": "ccc33333", "sentiment": "like"})
    existing = {
        (7, "aaa11111"): e_same.model_copy(update={"recorded_at": "2026-12-27T06:00:00Z"}),
        (7, "bbb22222"): e_same.model_copy(
            update={"item_id": "bbb22222", "sentiment": "like", "recorded_at": "2026-12-27T06:00:00Z"}
        ),
    }

    diff = diff_feedback([e_same, e_changed, e_new], existing)
    assert [(ev.item_id, ev.sentiment) for ev in diff] == [
        ("bbb22222", "dislike"),
        ("ccc33333", "like"),
    ]


def test_github_issues_client_ensure_label_list_create_close():
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        assert request.headers.get("Authorization") == "Bearer ghp_tok"
        if request.method == "POST" and request.url.path.endswith("/labels"):
            return httpx.Response(422, json={"message": "already exists"})
        if request.method == "GET" and request.url.path.endswith("/issues"):
            return httpx.Response(
                200,
                json=[{"number": 5, "state": "open", "created_at": "2026-12-19T05:00:00Z", "body": ""}],
            )
        if request.method == "POST" and request.url.path.endswith("/issues"):
            return httpx.Response(201, json={"number": 9, "html_url": "https://github.com/o/r/issues/9"})
        if request.method == "PATCH" and request.url.path.endswith("/issues/5"):
            return httpx.Response(200, json={"number": 5, "state": "closed"})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        gh = GitHubIssuesClient(repo="o/r", token="ghp_tok", client=http)
        gh.ensure_label("paperboy-digest")
        issues = gh.list_recent_digest_issues("paperboy-digest", since_iso="2026-12-14T00:00:00Z")
        created = gh.create_issue("Paperboy Digest — 2026-12-28", "body", "paperboy-digest")
        gh.close_issue(5)

    assert len(issues) == 1
    assert created["number"] == 9
    assert calls == [
        ("POST", "/repos/o/r/labels"),
        ("GET", "/repos/o/r/issues"),
        ("POST", "/repos/o/r/issues"),
        ("PATCH", "/repos/o/r/issues/5"),
    ]


def test_parse_mute_directives():
    from paperboy.github_issues import parse_mute_directives

    body = (
        "- [x] Mute domain `spam.example` <!-- paperboy:mute:domain:spam.example -->\n"
        "- [x] Mute source `rss:bad` <!-- paperboy:mute:source:rss:bad -->\n"
    )
    domains, sources = parse_mute_directives(body)
    assert domains == ["spam.example"]
    assert sources == ["rss:bad"]


def test_parse_saved_directives():
    from paperboy.github_issues import parse_saved_directives

    body = (
        "- [x] Save [Great Article](https://example.com/a) `hacker_news` <!-- paperboy:save:aaa11111 -->\n"
        "- [x] Unsave <!-- paperboy:unsave:bbb22222 -->\n"
    )
    saves, unsaves = parse_saved_directives(body)
    assert saves == [
        {
            "id": "aaa11111",
            "title": "Great Article",
            "url": "https://example.com/a",
            "source": "hacker_news",
        }
    ]
    assert unsaves == ["bbb22222"]
