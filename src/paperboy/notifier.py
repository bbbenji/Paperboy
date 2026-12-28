"""Optional ntfy push notification sender (zero extra dependencies)."""

from __future__ import annotations

import logging
from datetime import date

import httpx

from paperboy.models import DigestItem

logger = logging.getLogger(__name__)


def send_ntfy_digest(
    ntfy_url: str,
    topic: str | None,
    digest_date: date,
    items: list[DigestItem],
    reader_url: str | None = None,
    token: str | None = None,
    client: httpx.Client | None = None,
) -> bool:
    """Send a concise Top 5 notification via ntfy. Returns True on success."""
    clean_topic = (topic or "").strip().strip("/")
    if not clean_topic or not items:
        return False

    endpoint = f"{ntfy_url.rstrip('/')}/{clean_topic}"
    top_lines = [f"{item.rank}. {item.candidate.title} ({item.score})" for item in items[:5]]
    body = "\n".join(top_lines)
    if reader_url:
        body += f"\n\nOpen: {reader_url}"

    headers = {
        "Title": f"Paperboy - {digest_date.isoformat()} ({len(items)} items)",
        "Tags": "newspaper",
    }
    if reader_url:
        headers["Click"] = reader_url
    if token:
        headers["Authorization"] = f"Bearer {token}"

    owns_client = client is None
    http = client or httpx.Client(timeout=15.0)
    try:
        resp = http.post(endpoint, content=body.encode("utf-8"), headers=headers)
        resp.raise_for_status()
        logger.info("Sent ntfy digest notification to topic %r", clean_topic)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("ntfy notification failed: %s", exc)
        return False
    finally:
        if owns_client:
            http.close()
