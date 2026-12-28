from datetime import UTC, datetime

import httpx

from paperboy.config import (
    GitHubSourceConfig,
    HackerNewsConfig,
    MastodonSourceConfig,
    PaperboyConfig,
    RSSFeedConfig,
    RSSSourceConfig,
    RedditSourceConfig,
    SourcesConfig,
    StarredReleasesConfig,
)
from paperboy.fetchers import fetch_all_candidates
from paperboy.fetchers.github_repos import fetch_github_repos
from paperboy.fetchers.hn import fetch_hn
from paperboy.fetchers.reddit import fetch_reddit
from paperboy.fetchers.rss import fetch_rss

NOW = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)

ATOM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>New ESPHome Release</title>
    <link href="https://example.com/esphome?utm_source=reddit" />
    <updated>2026-12-27T12:00:00Z</updated>
    <content type="html">&lt;p&gt;Cool &lt;b&gt;sensors&lt;/b&gt; update.&lt;/p&gt;</content>
  </entry>
</feed>
"""

RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>WebDev Blog</title>
    <item>
      <title>Modern CSS Tips</title>
      <link>https://example.com/css-tips</link>
      <description><![CDATA[<p>Anchor positioning guide.</p>]]></description>
      <pubDate>Sun, 27 Dec 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


def test_fetch_hn_parses_hits_and_uses_hn_url_when_url_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        if "tags=front_page" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "objectID": "111",
                            "title": "Ask HN: Best Home Assistant setup?",
                            "url": None,
                            "points": 42,
                            "num_comments": 19,
                            "created_at": "2026-12-27T15:00:00Z",
                        },
                        {
                            "objectID": "222",
                            "title": "New ESPHome Release",
                            "url": "https://example.com/esphome?utm_source=hn",
                            "points": 120,
                            "num_comments": 35,
                            "created_at": "2026-12-27T16:00:00Z",
                        },
                    ]
                },
            )
        return httpx.Response(200, json={"hits": []})

    cfg = HackerNewsConfig(enabled=True, front_page_limit=10, queries=["esphome"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_hn(cfg, client, NOW)

    assert len(items) == 2
    assert items[0].url == "https://news.ycombinator.com/item?id=111"
    assert items[0].source == "hacker_news"
    assert items[0].meta["points"] == 42
    assert items[1].url == "https://example.com/esphome?utm_source=hn"


def test_fetch_github_repos_parses_items_and_passes_auth_header():
    seen_auth: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers.get("Authorization"))
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "full_name": "user/ha-solar",
                        "html_url": "https://github.com/user/ha-solar",
                        "description": "Local solar dashboard for Home Assistant",
                        "stargazers_count": 88,
                        "language": "Python",
                        "pushed_at": "2026-12-27T20:00:00Z",
                        "topics": ["home-assistant", "energy"],
                    }
                ]
            },
        )

    cfg = GitHubSourceConfig(enabled=True, queries=["topic:home-assistant"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_github_repos(cfg, client, NOW, token="ghp_test123")

    assert seen_auth == ["Bearer ghp_test123"]
    assert len(items) == 1
    assert items[0].title == "user/ha-solar"
    assert items[0].source == "github"
    assert items[0].meta["stars"] == 88
    assert "home-assistant" in items[0].tags


def test_fetch_reddit_oauth_parses_posts_and_skips_stickied():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path == "/api/v1/access_token":
            assert request.headers.get("Authorization", "").startswith("Basic ")
            return httpx.Response(200, json={"access_token": "tok_123"})
        assert request.headers.get("Authorization") == "Bearer tok_123"
        return httpx.Response(
            200,
            json={
                "data": {
                    "children": [
                        {
                            "data": {
                                "title": "Pinned FAQ",
                                "stickied": True,
                                "url": "https://example.com/pinned",
                                "created_utc": NOW.timestamp(),
                                "subreddit": "Esphome",
                            }
                        },
                        {
                            "data": {
                                "title": "New ESPHome Release",
                                "stickied": False,
                                "url": "https://example.com/esphome?utm_source=reddit",
                                "selftext": "Cool sensors update.",
                                "created_utc": (NOW.timestamp() - 3600),
                                "subreddit": "Esphome",
                                "score": 77,
                                "num_comments": 12,
                            }
                        },
                    ]
                }
            },
        )

    cfg = RedditSourceConfig(enabled=True, subreddits=["Esphome"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_reddit(cfg, client, client_id="cid", client_secret="csec")

    assert len(items) == 1
    assert items[0].source == "reddit"
    assert items[0].tags == ["esphome"]
    assert items[0].meta["score"] == 77
    assert "Cool sensors update." in items[0].summary
    assert len(calls) == 2


def test_fetch_rss_parses_xml_and_isolates_bad_feed():
    def handler(request: httpx.Request) -> httpx.Response:
        if "broken" in str(request.url):
            return httpx.Response(500, text="server error")
        return httpx.Response(200, text=RSS_XML)

    cfg = RSSSourceConfig(
        enabled=True,
        feeds=[
            RSSFeedConfig(name="broken", url="https://broken.example.com/feed.xml", tags=["x"]),
            RSSFeedConfig(name="webdev", url="https://good.example.com/feed.xml", tags=["webdev"]),
        ],
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_rss(cfg, client)

    assert len(items) == 1
    assert items[0].source == "rss:webdev"
    assert items[0].title == "Modern CSS Tips"
    assert "Anchor positioning guide." in items[0].summary


def test_fetch_all_candidates_deduplicates_across_sources_and_isolates_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "hn.algolia.com" in url:
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "objectID": "222",
                            "title": "New ESPHome Release",
                            "url": "https://example.com/esphome?utm_source=hn",
                            "points": 50,
                            "num_comments": 10,
                            "created_at": "2026-12-27T12:00:00Z",
                        }
                    ]
                },
            )
        if "api.github.com" in url:
            return httpx.Response(403, json={"message": "rate limit"})
        if "reddit.com/api/v1/access_token" in url:
            return httpx.Response(200, json={"access_token": "tok_abc"})
        if "oauth.reddit.com" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "children": [
                            {
                                "data": {
                                    "title": "New ESPHome Release",
                                    "url": "https://example.com/esphome?utm_source=reddit",
                                    "created_utc": NOW.timestamp() - 3600,
                                    "subreddit": "Esphome",
                                    "score": 10,
                                    "num_comments": 2,
                                }
                            }
                        ]
                    }
                },
            )
        return httpx.Response(200, text=RSS_XML)

    cfg = PaperboyConfig(
        sources=SourcesConfig(
            hacker_news=HackerNewsConfig(enabled=True, queries=[]),
            github=GitHubSourceConfig(enabled=True, queries=["topic:esphome"]),
            github_starred=StarredReleasesConfig(enabled=False),
            reddit=RedditSourceConfig(enabled=True, subreddits=["Esphome"]),
            mastodon=MastodonSourceConfig(enabled=False),
            rss=RSSSourceConfig(
                enabled=True,
                feeds=[RSSFeedConfig(name="blog", url="https://blog.example.com/rss", tags=["webdev"])],
            ),
        )
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_all_candidates(
            cfg,
            client=client,
            now=NOW,
            reddit_client_id="cid",
            reddit_client_secret="csec",
        )

    urls = [item.title for item in items]
    assert len(items) == 2  # ESPHome deduped between HN and Reddit; RSS kept; GH error isolated
    assert "New ESPHome Release" in urls
    assert "Modern CSS Tips" in urls


def test_fetch_all_candidates_drops_items_older_than_max_age_hours():
    stale_rss = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Old Blog</title>
    <item>
      <title>Old November Post</title>
      <link>https://example.com/old</link>
      <pubDate>Wed, 11 Nov 2026 10:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Fresh Today Post</title>
      <link>https://example.com/fresh</link>
      <pubDate>Sun, 27 Dec 2026 12:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=stale_rss)

    cfg = PaperboyConfig(
        sources=SourcesConfig(
            hacker_news=HackerNewsConfig(enabled=False),
            github=GitHubSourceConfig(enabled=False),
            github_starred=StarredReleasesConfig(enabled=False),
            reddit=RedditSourceConfig(enabled=False),
            mastodon=MastodonSourceConfig(enabled=False),
            rss=RSSSourceConfig(
                enabled=True,
                feeds=[RSSFeedConfig(name="blog", url="https://blog.example.com/rss", tags=["webdev"])],
            ),
        )
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_all_candidates(
            cfg,
            client=client,
            now=NOW,
            reddit_client_id="cid",
            reddit_client_secret="csec",
        )

    assert [item.title for item in items] == ["Fresh Today Post"]


def test_fetch_reddit_skips_cleanly_without_credentials():
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200)

    cfg = RedditSourceConfig(enabled=True, subreddits=["webdev", "Esphome", "homeassistant"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_reddit(cfg, client)

    assert items == []
    assert requested == []


def test_fetch_reddit_private_feed_url_parses_atom():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "feed=secret" in str(request.url)
        return httpx.Response(200, text=ATOM_XML)

    cfg = RedditSourceConfig(enabled=True, subreddits=["Esphome"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_reddit(cfg, client, feed_url="https://www.reddit.com/.rss?feed=secret&user=me")

    assert len(items) == 1
    assert items[0].source == "reddit"
    assert "Cool sensors update." in items[0].summary
