import httpx

from paperboy.config import StarredReleasesConfig
from paperboy.fetchers.github_starred import fetch_starred_releases

RELEASE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Release notes</title>
  <entry>
    <title>v2.4.0</title>
    <link href="https://github.com/esphome/esphome/releases/tag/v2.4.0" />
    <updated>2026-12-28T10:00:00Z</updated>
    <content type="html">&lt;p&gt;Faster ESP32 builds.&lt;/p&gt;</content>
  </entry>
</feed>
"""


def test_fetch_starred_releases_lists_starred_and_prefixes_repo_name():
    def handler(request: httpx.Request) -> httpx.Response:
        if "/users/bbbenji/starred" in str(request.url):
            assert request.headers.get("Authorization") == "Bearer ghp_tok"
            return httpx.Response(200, json=[{"full_name": "esphome/esphome"}, {"full_name": "empty/norel"}])
        if "empty/norel" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(200, text=RELEASE_ATOM)

    cfg = StarredReleasesConfig(enabled=True, max_repos=10)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_starred_releases(cfg, client, username="bbbenji", token="ghp_tok")

    assert len(items) == 1
    assert items[0].source == "github_release"
    assert items[0].title == "esphome/esphome: v2.4.0"
    assert "Faster ESP32 builds." in items[0].summary
    assert "starred" in items[0].tags
