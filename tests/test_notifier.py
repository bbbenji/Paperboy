from datetime import date

import httpx

from paperboy.models import Candidate, DigestItem
from paperboy.notifier import send_ntfy_digest


def _items() -> list[DigestItem]:
    c = Candidate(id="a1", title="Cool Release", url="https://example.com", source="github")
    return [DigestItem(candidate=c, rank=1, score=95, description="desc", reason="r")]


def test_send_ntfy_digest_noop_without_topic():
    assert send_ntfy_digest("https://ntfy.sh", None, date(2026, 12, 28), _items()) is False


def test_send_ntfy_digest_posts_headers_and_body():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["title"] = request.headers.get("Title")
        captured["click"] = request.headers.get("Click")
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = request.content.decode("utf-8")
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        ok = send_ntfy_digest(
            "https://ntfy.sh",
            "paperboy-test",
            date(2026, 12, 28),
            _items(),
            reader_url="https://bbbenji.github.io/Paperboy/",
            token="tk_123",
            client=client,
        )
    assert ok is True
    assert captured["url"] == "https://ntfy.sh/paperboy-test"
    assert "Cool Release" in captured["body"]
    assert captured["click"] == "https://bbbenji.github.io/Paperboy/"
    assert captured["auth"] == "Bearer tk_123"
