import httpx

from paperboy.config import MastodonSourceConfig
from paperboy.fetchers.mastodon import _extract_external_link, fetch_mastodon


def test_extract_external_link_from_html():
    html = '<p>Check out <a href="https://www.printables.com/model/123">this model</a></p>'
    assert _extract_external_link(html, "mastodon.social") == "https://www.printables.com/model/123"


def test_extract_external_link_skips_same_host():
    html = '<p><a href="https://mastodon.social/@user/456">link</a> and <a href="https://example.com">ext</a></p>'
    assert _extract_external_link(html, "mastodon.social") == "https://example.com"


def test_extract_external_link_skips_fedi_instances():
    html = '<p><a href="https://fosstodon.org/@user/789">fedi</a></p>'
    assert _extract_external_link(html, "mastodon.social") is None


def test_extract_external_link_returns_none_for_no_links():
    assert _extract_external_link("<p>No links here</p>", "mastodon.social") is None


def test_fetch_mastodon_uses_body_link_when_no_card():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "url": "https://mastodon.social/@printcostcalc/123",
                    "language": "en",
                    "content": '<p>Check out <a href="https://www.printables.com/model/1948371">my holders</a></p>',
                    "created_at": "2026-12-28T10:00:00.000Z",
                    "favourites_count": 2,
                    "reblogs_count": 0,
                },
            ],
        )

    cfg = MastodonSourceConfig(enabled=True, languages=["en"], hashtags=["3dprinting"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_mastodon(cfg, client)

    assert len(items) == 1
    assert items[0].url == "https://www.printables.com/model/1948371"
    assert items[0].discussion_url == "https://mastodon.social/@printcostcalc/123"


def test_fetch_mastodon_prefers_link_card_and_isolates_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        if "/tag/broken" in str(request.url):
            return httpx.Response(500, text="error")
        return httpx.Response(
            200,
            json=[
                {
                    "url": "https://mastodon.social/@user/123",
                    "content": "<p>Check out this cool <b>ESPHome</b> sensor build!</p>",
                    "created_at": "2026-12-28T10:00:00.000Z",
                    "favourites_count": 18,
                    "reblogs_count": 7,
                    "card": {
                        "url": "https://example.com/esphome-sensor",
                        "title": "DIY mmWave ESPHome Sensor",
                        "description": "Full PCB and YAML config.",
                    },
                }
            ],
        )

    cfg = MastodonSourceConfig(enabled=True, hashtags=["broken", "esphome"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_mastodon(cfg, client)

    assert len(items) == 1
    assert items[0].source == "mastodon"
    assert items[0].url == "https://example.com/esphome-sensor"
    assert items[0].title == "DIY mmWave ESPHome Sensor"
    assert items[0].meta["favourites"] == 18
    assert items[0].tags == ["esphome"]


def test_fetch_mastodon_filters_languages_and_strips_utm_params():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "url": "https://mastodon.social/@de/1",
                    "language": "de",
                    "content": "<p>Hallo Home Assistant!</p>",
                    "created_at": "2026-12-28T10:00:00.000Z",
                },
                {
                    "url": "https://mastodon.social/@en/2",
                    "language": "en",
                    "content": "<p>Nice ESPHome guide</p>",
                    "created_at": "2026-12-28T10:00:00.000Z",
                    "card": {
                        "url": "https://example.com/post/?utm_source=mastodon&utm_medium=social",
                        "title": "Nice ESPHome Guide",
                    },
                },
            ],
        )

    cfg = MastodonSourceConfig(enabled=True, languages=["en", "pl"], hashtags=["esphome"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_mastodon(cfg, client)

    assert len(items) == 1
    assert items[0].url == "https://example.com/post"
