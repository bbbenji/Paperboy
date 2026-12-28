import httpx

from paperboy.fetchers.telegram import fetch_telegram_channels, parse_telegram_preview_html

SAMPLE_TG = """
<div class="tgme_widget_message" data-post="homelabnews/123">
  <div class="tgme_widget_message_text js-message_text">New <b>ESPHome</b> release adds faster builds!</div>
  <time datetime="2026-12-28T10:00:00+00:00"></time>
</div>
"""


def test_parse_telegram_preview_html():
    items = parse_telegram_preview_html(SAMPLE_TG, "@homelabnews")
    assert len(items) == 1
    assert items[0].source == "telegram"
    assert items[0].url == "https://t.me/homelabnews/123"
    assert "ESPHome" in items[0].title
    assert "<b>" not in items[0].summary


def test_fetch_telegram_channels_isolates_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        if "broken" in str(request.url):
            return httpx.Response(500)
        return httpx.Response(200, text=SAMPLE_TG)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = fetch_telegram_channels(["broken", "homelabnews"], client)
    assert len(items) == 1
    assert items[0].url == "https://t.me/homelabnews/123"
