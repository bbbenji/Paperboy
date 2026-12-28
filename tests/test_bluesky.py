from datetime import UTC, datetime

import httpx

from paperboy.fetchers.bluesky import _post_to_candidate, fetch_bluesky
from paperboy.config import BlueskySourceConfig


def _make_post(
    handle="alice.bsky.social",
    text="Hello world",
    rkey="abc123",
    did="did:plc:abc",
    external_uri=None,
    created_at="2026-12-28T10:00:00Z",
    likes=5,
):
    post = {
        "uri": f"at://{did}/app.bsky.feed.post/{rkey}",
        "author": {"did": did, "handle": handle, "displayName": "Alice"},
        "record": {"text": text, "createdAt": created_at},
        "likeCount": likes,
        "repostCount": 0,
        "replyCount": 0,
    }
    if external_uri:
        post["embed"] = {
            "$type": "app.bsky.embed.external#view",
            "external": {"uri": external_uri, "title": "Link", "description": ""},
        }
    return post


def test_post_to_candidate_basic():
    post = _make_post(text="Check this out")
    cand = _post_to_candidate(post, ["test"])
    assert cand is not None
    assert cand.source == "bluesky"
    assert "@alice.bsky.social:" in cand.title
    assert "bsky.app/profile/alice.bsky.social/post/abc123" in cand.url
    assert cand.discussion_url is None
    assert cand.tags == ["test"]


def test_post_to_candidate_with_external_link():
    post = _make_post(external_uri="https://example.com/article")
    cand = _post_to_candidate(post, ["news"])
    assert cand is not None
    assert cand.url == "https://example.com/article"
    assert "bsky.app" in cand.discussion_url


def test_post_to_candidate_ignores_bsky_links():
    post = _make_post(external_uri="https://bsky.app/profile/someone/post/xyz")
    cand = _post_to_candidate(post, [])
    assert cand is not None
    assert "bsky.app" in cand.url
    assert cand.discussion_url is None


def test_post_to_candidate_skips_empty():
    post = _make_post(text="")
    assert _post_to_candidate(post, []) is None


def test_post_to_candidate_facet_link():
    post = _make_post(text="Read this article")
    post["record"]["facets"] = [
        {
            "index": {"byteStart": 10, "byteEnd": 17},
            "features": [
                {"$type": "app.bsky.richtext.facet#link", "uri": "https://example.com/story"}
            ],
        }
    ]
    cand = _post_to_candidate(post, [])
    assert cand is not None
    assert cand.url == "https://example.com/story"
    assert "bsky.app" in cand.discussion_url


def test_fetch_bluesky_search_queries():
    def handler(request: httpx.Request) -> httpx.Response:
        if "searchPosts" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "posts": [
                        _make_post(text="Result one"),
                        _make_post(text="Result two", rkey="def456"),
                    ]
                },
            )
        return httpx.Response(404)

    cfg = BlueskySourceConfig(queries=["open source"], handles=[])
    client = httpx.Client(transport=httpx.MockTransport(handler))
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    results = fetch_bluesky(cfg, client, now)
    assert len(results) == 2
    assert all(c.source == "bluesky" for c in results)


def test_fetch_bluesky_author_feeds():
    def handler(request: httpx.Request) -> httpx.Response:
        if "getAuthorFeed" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "feed": [
                        {"post": _make_post(text="Author post", handle="bob.bsky.social", rkey="ghi789")},
                    ]
                },
            )
        return httpx.Response(404)

    cfg = BlueskySourceConfig(queries=[], handles=["bob.bsky.social"])
    client = httpx.Client(transport=httpx.MockTransport(handler))
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    results = fetch_bluesky(cfg, client, now)
    assert len(results) == 1
    assert results[0].meta["handle"] == "bob.bsky.social"


def test_fetch_bluesky_isolates_search_errors():
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return httpx.Response(500)
        return httpx.Response(200, json={"posts": [_make_post(rkey=f"r{call_count}")]})

    cfg = BlueskySourceConfig(queries=["fail-query", "ok-query"], handles=[])
    client = httpx.Client(transport=httpx.MockTransport(handler))
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    results = fetch_bluesky(cfg, client, now)
    assert len(results) == 1


def test_fetch_bluesky_isolates_author_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        if "alice" in str(request.url):
            return httpx.Response(500)
        return httpx.Response(200, json={"feed": [{"post": _make_post(handle="bob.bsky.social", rkey="ok1")}]})

    cfg = BlueskySourceConfig(queries=[], handles=["alice.bsky.social", "bob.bsky.social"])
    client = httpx.Client(transport=httpx.MockTransport(handler))
    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    results = fetch_bluesky(cfg, client, now)
    assert len(results) == 1
