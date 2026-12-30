from datetime import UTC, datetime
from types import SimpleNamespace

from paperboy.config import PaperboyConfig
from paperboy.discovery import (
    fetch_web_search_candidates,
    generate_search_queries,
    merge_dynamic_queries,
)
from paperboy.models import FeedbackEvent


def _like(title: str) -> FeedbackEvent:
    return FeedbackEvent(
        recorded_at="2026-12-29T06:00:00Z",
        issue_number=1,
        item_id="aaa11111",
        title=title,
        url="https://example.com",
        source="hn",
        sentiment="like",
    )


def test_generate_search_queries_deduplicates_and_caps():
    def fake_llm(**_kwargs) -> str:
        return '```json\n{"queries": ["existing query", "ESP32 Zigbee", "esp32 zigbee", "Local LLM quantization", "Extra One"]}\n```'

    out = generate_search_queries(
        taste_md="Likes ESP32 and local LLMs.",
        topics=["hardware", "ai-local"],
        recent_feedback=[_like("ESP32 Thread Border Router")],
        existing_queries=["Existing Query"],
        max_queries=2,
        llm_fn=fake_llm,
    )
    assert out == ["ESP32 Zigbee", "Local LLM quantization"]


def test_generate_search_queries_returns_empty_on_error():
    def broken_llm(**_kwargs) -> str:
        raise RuntimeError("boom")

    assert (
        generate_search_queries(
            taste_md="x",
            topics=[],
            recent_feedback=[],
            existing_queries=[],
            llm_fn=broken_llm,
        )
        == []
    )


def test_merge_dynamic_queries_appends_without_dupes():
    cfg = PaperboyConfig.model_validate(
        {
            "sources": {
                "hacker_news": {"queries": ["home assistant"]},
                "bluesky": {"queries": ["self-hosted"]},
            }
        }
    )
    merged = merge_dynamic_queries(cfg, ["Home Assistant", "esphome matter"])
    assert merged.sources.hacker_news.queries == ["home assistant", "esphome matter"]
    assert merged.sources.bluesky.queries == ["self-hosted", "Home Assistant", "esphome matter"]


def test_fetch_web_search_candidates_reads_grounding_chunks_only():
    class _FakeModels:
        def generate_content(self, **_kwargs):
            chunks = [
                SimpleNamespace(web=SimpleNamespace(uri="https://example.com/news-1", title="News 1")),
                SimpleNamespace(web=SimpleNamespace(uri="https://example.com/news-1", title="Dup")),
                SimpleNamespace(web=SimpleNamespace(uri="javascript:alert(1)", title="Bad")),
                SimpleNamespace(web=SimpleNamespace(uri="https://example.com/news-2", title="News 2")),
            ]
            return SimpleNamespace(
                candidates=[SimpleNamespace(grounding_metadata=SimpleNamespace(grounding_chunks=chunks))]
            )

    fake_client = SimpleNamespace(models=_FakeModels())
    now = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
    cands = fetch_web_search_candidates(
        ["esphome release"],
        api_key="test",
        now=now,
        gemini_client=fake_client,
    )
    assert [c.url for c in cands] == ["https://example.com/news-1", "https://example.com/news-2"]
    assert all(c.source == "web_search" for c in cands)
    assert all(c.published_at == "2026-12-30T08:00:00Z" for c in cands)
