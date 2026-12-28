"""OPML subscription list parser (zero external dependencies)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from paperboy.config import RSSFeedConfig


def _walk_outline(node: ET.Element, folder_tags: list[str], out: list[RSSFeedConfig]) -> None:
    xml_url = (node.attrib.get("xmlUrl") or node.attrib.get("xmlurl") or "").strip()
    label = (node.attrib.get("title") or node.attrib.get("text") or "").strip()
    if xml_url:
        name = (label or xml_url).lower().replace(" ", "-")[:48]
        tags = list(dict.fromkeys([t for t in folder_tags if t])) or ["rss"]
        out.append(RSSFeedConfig(name=name, url=xml_url, tags=tags))
        return

    next_tags = list(folder_tags)
    if label:
        next_tags.append(label.lower().replace(" ", "-"))
    for child in node:
        _walk_outline(child, next_tags, out)


def parse_opml(xml_text: str) -> list[RSSFeedConfig]:
    """Parse OPML XML text into RSSFeedConfig entries with folder names as tags."""
    root = ET.fromstring(xml_text)
    body = root.find("body")
    if body is None:
        return []
    feeds: list[RSSFeedConfig] = []
    for outline in body:
        _walk_outline(outline, [], feeds)
    return feeds
