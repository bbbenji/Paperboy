"""Tests for the X (Twitter) fetcher."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from paperboy.fetchers.x import _build_author_map, _tweet_to_candidate, fetch_x
from paperboy.config import XSourceConfig


def _make_tweet(
    tweet_id: str = "123",
    text: str = "hello world",
    author_id: str = "u1",
    created_at: str = "2026-12-28T10:00:00Z",
    likes: int = 5,
    retweets: int = 2,
    urls: list | None = None,
) -> dict:
    tweet: dict = {
        "id": tweet_id,
        "text": text,
        "author_id": author_id,
        "created_at": created_at,
        "public_metrics": {"like_count": likes, "retweet_count": retweets, "reply_count": 0},
    }
    if urls:
        tweet["entities"] = {"urls": urls}
    return tweet


def test_tweet_to_candidate_basic():
    author_map = {"u1": {"username": "alice", "name": "Alice"}}
    tweet = _make_tweet(text="Check out this cool project for developers")
    cand = _tweet_to_candidate(tweet, author_map, ["tech"])
    assert cand is not None
    assert cand.source == "x"
    assert "@alice" in cand.title
    assert cand.tags == ["tech"]
    assert cand.meta["likes"] == 5
    assert cand.meta["username"] == "alice"
    assert "x.com/alice/status/123" in cand.url
    assert cand.discussion_url is None


def test_tweet_to_candidate_with_external_link():
    author_map = {"u1": {"username": "bob", "name": "Bob"}}
    tweet = _make_tweet(
        text="Great article https://t.co/abc",
        urls=[{"expanded_url": "https://example.com/article"}],
    )
    cand = _tweet_to_candidate(tweet, author_map, ["webdev"])
    assert cand is not None
    assert cand.url == "https://example.com/article"
    assert "x.com/bob/status/123" in cand.discussion_url


def test_tweet_to_candidate_skips_empty():
    assert _tweet_to_candidate({"id": "1", "text": ""}, {}, []) is None
    assert _tweet_to_candidate({"id": "", "text": "hi"}, {}, []) is None


def test_tweet_to_candidate_ignores_x_links_in_entities():
    author_map = {"u1": {"username": "eve", "name": "Eve"}}
    tweet = _make_tweet(
        text="Replying to a thread",
        urls=[
            {"expanded_url": "https://x.com/someone/status/999"},
            {"expanded_url": "https://example.org/real"},
        ],
    )
    cand = _tweet_to_candidate(tweet, author_map, ["misc"])
    assert cand.url == "https://example.org/real"


def test_build_author_map():
    includes = {
        "users": [
            {"id": "1", "username": "alice", "name": "Alice A"},
            {"id": "2", "username": "bob", "name": "Bob B"},
        ]
    }
    result = _build_author_map(includes)
    assert result["1"]["username"] == "alice"
    assert result["2"]["name"] == "Bob B"
    assert _build_author_map({}) == {}


def test_fetch_x_skips_without_token():
    cfg = XSourceConfig(enabled=True, queries=["test"])
    result = fetch_x(cfg, httpx.Client(), datetime.now(tz=UTC), bearer_token=None)
    assert result == []


def test_fetch_x_search_queries():
    cfg = XSourceConfig(enabled=True, queries=["open source", "webdev"], per_query_limit=10)
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)

    search_response = {
        "data": [
            _make_tweet(tweet_id="t1", text="Open source rocks", author_id="u1"),
            _make_tweet(tweet_id="t2", text="New webdev framework", author_id="u2"),
        ],
        "includes": {
            "users": [
                {"id": "u1", "username": "dev1", "name": "Dev One"},
                {"id": "u2", "username": "dev2", "name": "Dev Two"},
            ]
        },
    }

    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=search_response))
    client = httpx.Client(transport=transport)

    results = fetch_x(cfg, client, now, bearer_token="test-token")
    assert len(results) == 4  # 2 tweets x 2 queries
    assert all(c.source == "x" for c in results)
    assert results[0].meta["username"] == "dev1"


def test_fetch_x_user_timelines():
    cfg = XSourceConfig(enabled=True, queries=[], usernames=["@techguru", "newsbot"], per_user_limit=5)
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)

    users_response = {
        "data": [
            {"id": "u10", "username": "techguru", "name": "Tech Guru"},
            {"id": "u20", "username": "newsbot", "name": "News Bot"},
        ]
    }

    timeline_response = {
        "data": [
            _make_tweet(tweet_id="t100", text="Breaking: new tech released", author_id="u10"),
        ]
    }

    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if "/users/by" in str(request.url):
            return httpx.Response(200, json=users_response)
        return httpx.Response(200, json=timeline_response)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    results = fetch_x(cfg, client, now, bearer_token="test-token")
    assert len(results) == 2  # 1 tweet per user (same response reused)
    assert all(c.source == "x" for c in results)


def test_fetch_x_isolates_search_errors():
    cfg = XSourceConfig(enabled=True, queries=["broken"], usernames=[])
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)

    transport = httpx.MockTransport(lambda req: httpx.Response(429, json={"detail": "rate limited"}))
    client = httpx.Client(transport=transport)

    results = fetch_x(cfg, client, now, bearer_token="test-token")
    assert results == []


def test_fetch_x_isolates_user_resolution_errors():
    cfg = XSourceConfig(enabled=True, queries=[], usernames=["baduser"])
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)

    transport = httpx.MockTransport(lambda req: httpx.Response(403, json={"detail": "forbidden"}))
    client = httpx.Client(transport=transport)

    results = fetch_x(cfg, client, now, bearer_token="test-token")
    assert results == []
