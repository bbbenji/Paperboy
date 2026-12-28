import json
from types import SimpleNamespace

from paperboy.curator import CuratedEntry, Curator, select_digest_items
from paperboy.models import Candidate, FeedbackEvent


def _make_candidates(count: int) -> list[Candidate]:
    return [
        Candidate(
            id=f"id{i:06d}",
            title=f"Item {i}",
            url=f"https://example.com/{i}",
            source="hacker_news",
            summary=f"Summary {i}",
            tags=["webdev"],
        )
        for i in range(count)
    ]


class _FakeModels:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[dict] = []

    def generate_content(self, *, model, contents, config=None):
        self.calls.append({"model": model, "contents": contents, "config": config})
        text = self._responses.pop(0)
        return SimpleNamespace(text=text)


class _FakeClient:
    def __init__(self, responses: list[str]) -> None:
        self.models = _FakeModels(responses)


def test_select_digest_items_discards_unknown_ids_and_preserves_candidate_url():
    cands = _make_candidates(2)
    by_id = {c.id: c for c in cands}
    scored = [
        CuratedEntry(id="id000000", score=90, description="Good", reason="Matches", tags=["webdev"]),
        CuratedEntry(id="hallucin", score=99, description="Fake", reason="Fake", tags=["ai"]),
    ]
    selected = select_digest_items(scored, by_id, min_items=1, max_items=10, exploration_ratio=0.0)
    assert len(selected) == 1
    assert selected[0].candidate.url == "https://example.com/0"
    assert selected[0].rank == 1


def test_select_digest_items_deduplicates_keeping_highest_score():
    cands = _make_candidates(1)
    by_id = {c.id: c for c in cands}
    scored = [
        CuratedEntry(id="id000000", score=60, description="Lower", reason="r1", tags=["webdev"]),
        CuratedEntry(id="id000000", score=92, description="Higher", reason="r2", tags=["webdev"]),
    ]
    selected = select_digest_items(scored, by_id, min_items=1, max_items=10, exploration_ratio=0.0)
    assert len(selected) == 1
    assert selected[0].score == 92
    assert selected[0].description == "Higher"


def test_select_digest_items_promotes_exploration_slots():
    cands = _make_candidates(12)
    by_id = {c.id: c for c in cands}
    scored = [
        CuratedEntry(id=f"id{i:06d}", score=90 - i, description=f"Main {i}", reason="main", tags=["webdev"])
        for i in range(10)
    ] + [
        CuratedEntry(
            id="id000010", score=55, description="Exp 1", reason="exp", tags=["general-tech"], exploration=True
        ),
        CuratedEntry(
            id="id000011", score=50, description="Exp 2", reason="exp", tags=["general-tech"], exploration=True
        ),
    ]
    selected = select_digest_items(scored, by_id, min_items=1, max_items=10, exploration_ratio=0.2)
    assert len(selected) == 10
    ids = {item.candidate.id for item in selected}
    assert "id000010" in ids
    assert "id000011" in ids
    assert [item.rank for item in selected] == list(range(1, 11))


def test_curate_batches_candidates_and_merges_results():
    cands = _make_candidates(5)
    r1 = json.dumps({"items": [{"id": "id000000", "score": 70, "description": "d0", "reason": "r", "tags": ["webdev"]}, {"id": "id000001", "score": 95, "description": "d1", "reason": "r", "tags": ["webdev"]}]})
    r2 = json.dumps({"items": [{"id": "id000002", "score": 80, "description": "d2", "reason": "r", "tags": ["webdev"]}, {"id": "id000003", "score": 60, "description": "d3", "reason": "r", "tags": ["webdev"]}]})
    r3 = json.dumps({"items": [{"id": "id000004", "score": 88, "description": "d4", "reason": "r", "tags": ["webdev"]}]})
    fake = _FakeClient([r1, r2, r3])

    curator = Curator(api_key="test", max_candidates_per_batch=2, client=fake)
    items = curator.curate(
        candidates=cands,
        taste_md="# Taste",
        topics=["webdev"],
        recent_feedback=[],
        min_items=3,
        max_items=5,
        exploration_ratio=0.0,
    )
    assert len(fake.models.calls) == 3
    assert [i.candidate.id for i in items] == ["id000001", "id000004", "id000002", "id000000", "id000003"]


def test_update_taste_profile_returns_unchanged_when_no_new_feedback():
    fake = _FakeClient([])
    curator = Curator(api_key="test", client=fake)
    result = curator.update_taste_profile("# Existing Taste", [])
    assert result == "# Existing Taste"
    assert fake.models.calls == []


def test_update_taste_profile_calls_gemini_when_new_feedback_exists():
    fake = _FakeClient(["# Updated Taste\n- Likes ESPHome Matter guides."])
    curator = Curator(api_key="test", client=fake)
    ev = FeedbackEvent(
        recorded_at="2026-12-28T06:00:00Z",
        issue_number=1,
        item_id="abc12345",
        title="ESPHome Matter",
        url="https://example.com/1",
        source="rss:esphome",
        tags=["esphome"],
        sentiment="like",
        description="Guide to Matter sensors.",
    )
    result = curator.update_taste_profile("# Existing Taste", [ev])
    assert result.strip() == "# Updated Taste\n- Likes ESPHome Matter guides."
    assert len(fake.models.calls) == 1


def test_curator_falls_back_to_secondary_model_on_404():
    class _FallbackModels:
        def __init__(self) -> None:
            self.models_called: list[str] = []

        def generate_content(self, *, model, contents, config=None):
            self.models_called.append(model)
            if model == "missing-model":
                raise RuntimeError("404 NOT_FOUND")
            return SimpleNamespace(text="# Updated")

    fake = SimpleNamespace(models=_FallbackModels())
    curator = Curator(
        api_key="test",
        model="missing-model",
        fallback_models=["backup-model"],
        client=fake,
    )
    ev = FeedbackEvent(
        recorded_at="2026-12-28T06:00:00Z",
        issue_number=1,
        item_id="abc12345",
        title="t",
        url="https://example.com",
        source="hn",
        tags=[],
        sentiment="like",
        description="d",
    )
    assert curator.update_taste_profile("# Old", [ev]).strip() == "# Updated"
    assert fake.models.models_called == ["missing-model", "backup-model"]
