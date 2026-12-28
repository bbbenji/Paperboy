"""Multi-provider LLM curation, ranking, and taste-profile evolution."""

from __future__ import annotations

import logging
import math
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from paperboy.llm import ProviderName, default_model_for, generate_text, strip_json_fence
from paperboy.models import Candidate, DigestItem, FeedbackEvent

logger = logging.getLogger(__name__)


class CuratedEntry(BaseModel):
    id: str
    score: int = Field(ge=0, le=100)
    description: str
    reason: str
    tags: list[str] = Field(default_factory=list)
    exploration: bool = False


class CuratedBatch(BaseModel):
    items: list[CuratedEntry] = Field(default_factory=list)


def select_digest_items(
    scored: list[CuratedEntry],
    candidates_by_id: dict[str, Candidate],
    min_items: int,
    max_items: int,
    exploration_ratio: float,
) -> list[DigestItem]:
    """Validate IDs, dedup keeping highest score, apply exploration quota, and rank."""
    best_by_id: dict[str, CuratedEntry] = {}
    for entry in scored:
        if entry.id not in candidates_by_id:
            logger.warning("Discarding unknown/hallucinated candidate ID from LLM: %s", entry.id)
            continue
        prev = best_by_id.get(entry.id)
        if prev is None or entry.score > prev.score:
            best_by_id[entry.id] = entry

    valid_entries = sorted(best_by_id.values(), key=lambda e: e.score, reverse=True)
    target = min(max_items, len(valid_entries))
    if target == 0:
        return []

    exploration_pool = [e for e in valid_entries if e.exploration]
    main_pool = [e for e in valid_entries if not e.exploration]

    exploration_quota = min(len(exploration_pool), math.floor(target * exploration_ratio))
    chosen_exploration = exploration_pool[:exploration_quota]
    chosen_main = main_pool[: target - len(chosen_exploration)]

    # If main pool was smaller than needed, backfill from remaining exploration items.
    combined = chosen_main + chosen_exploration
    if len(combined) < target:
        used_ids = {e.id for e in combined}
        for entry in valid_entries:
            if entry.id not in used_ids:
                combined.append(entry)
                used_ids.add(entry.id)
                if len(combined) >= target:
                    break

    combined.sort(key=lambda e: e.score, reverse=True)
    if len(combined) < min_items and len(valid_entries) >= min_items:
        logger.warning("Selected %d items below min_items=%d", len(combined), min_items)

    return [
        DigestItem(
            candidate=candidates_by_id[entry.id],
            rank=idx,
            score=entry.score,
            description=entry.description,
            reason=entry.reason,
            tags=entry.tags or list(candidates_by_id[entry.id].tags),
            exploration=entry.exploration,
        )
        for idx, entry in enumerate(combined, start=1)
    ]


def _format_feedback_examples(events: list[FeedbackEvent], limit_per_side: int = 50) -> str:
    stars = [e for e in events if e.sentiment == "star"][-limit_per_side:]
    likes = [e for e in events if e.sentiment == "like"][-limit_per_side:]
    dislikes = [e for e in events if e.sentiment == "dislike"][-limit_per_side:]
    lines: list[str] = []
    if stars:
        lines.append("STARRED (very high interest — prioritize similar content):")
        for e in stars:
            lines.append(f"- [{e.source}] {e.title} ({', '.join(e.tags)}) — {e.description[:120]}")
    if likes:
        lines.append("Recent LIKES:")
        for e in likes:
            lines.append(f"- [{e.source}] {e.title} ({', '.join(e.tags)}) — {e.description[:120]}")
    if dislikes:
        lines.append("Recent DISLIKES:")
        for e in dislikes:
            lines.append(f"- [{e.source}] {e.title} ({', '.join(e.tags)}) — {e.description[:120]}")
    return "\n".join(lines) if lines else "No feedback examples recorded yet."


class Curator:
    """Wrapper around Gemini for batch scoring and taste profile evolution."""

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        fallback_models: list[str] | None = None,
        temperature: float = 0.2,
        max_candidates_per_batch: int = 120,
        provider: ProviderName = "gemini",
        base_url: str | None = None,
        client: Any | None = None,
    ) -> None:
        self.provider: ProviderName = provider
        self.api_key = api_key
        self.base_url = base_url
        self.model = model or default_model_for(provider)
        self.fallback_models = list(fallback_models or [])
        self.temperature = temperature
        self.max_candidates_per_batch = max_candidates_per_batch
        self._client = client if client is not None else (genai.Client(api_key=api_key) if provider == "gemini" else None)

    def _call_with_retry(self, *, contents: str, config: types.GenerateContentConfig) -> Any:
        models_to_try = [self.model, *[m for m in self.fallback_models if m != self.model]]
        last_exc: Exception | None = None
        delays = (3, 6)
        json_schema = CuratedBatch.model_json_schema() if config.response_mime_type == "application/json" else None
        for model_name in models_to_try:
            for attempt in range(3):
                try:
                    if self.provider == "gemini" and self._client is not None:
                        return self._client.models.generate_content(
                            model=model_name,
                            contents=contents,
                            config=config,
                        )
                    text = generate_text(
                        provider=self.provider,
                        api_key=self.api_key,
                        model=model_name,
                        prompt=contents,
                        temperature=self.temperature,
                        json_schema=json_schema,
                        base_url=self.base_url,
                    )
                    return type("_Resp", (), {"text": text})()
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    status_msg = str(exc)
                    # Don't waste retries on 404/invalid model; move straight to fallback.
                    if "404" in status_msg or "NOT_FOUND" in status_msg:
                        logger.warning("LLM model %s unavailable (%s); trying fallback", model_name, status_msg[:120])
                        break
                    if attempt < len(delays):
                        delay = delays[attempt]
                        logger.warning(
                            "LLM call failed on %s/%s (attempt %d/3): %s; retrying in %ds",
                            self.provider,
                            model_name,
                            attempt + 1,
                            exc,
                            delay,
                        )
                        time.sleep(delay)
                    else:
                        logger.warning("LLM model %s/%s exhausted retries: %s", self.provider, model_name, exc)
        assert last_exc is not None
        raise last_exc

    def curate(
        self,
        candidates: list[Candidate],
        taste_md: str,
        topics: list[str],
        recent_feedback: list[FeedbackEvent],
        min_items: int,
        max_items: int,
        exploration_ratio: float,
    ) -> list[DigestItem]:
        """Score candidates in batches via Gemini and return ranked DigestItems."""
        if not candidates:
            return []

        candidates_by_id = {c.id: c for c in candidates}
        feedback_text = _format_feedback_examples(recent_feedback)
        all_scored: list[CuratedEntry] = []

        for start in range(0, len(candidates), self.max_candidates_per_batch):
            batch = candidates[start : start + self.max_candidates_per_batch]
            payload_lines = [
                f"- id={c.id} | source={c.source} | tags={','.join(c.tags)} | "
                f"title={c.title} | meta={c.meta} | summary={c.summary[:240]}"
                for c in batch
            ]
            prompt = (
                "You are Paperboy, a personal news, project, and repository curator.\n"
                "Score EVERY candidate below for how likely it is to genuinely interest the user.\n\n"
                f"Configured topics: {', '.join(topics)}\n\n"
                f"User taste profile:\n{taste_md.strip()}\n\n"
                f"{feedback_text}\n\n"
                "Instructions:\n"
                "- Return JSON matching the schema with an entry for EVERY candidate in the list (or at least all relevant ones if the batch is large).\n"
                "- Copy `id` verbatim from the candidate list. NEVER invent new IDs or URLs.\n"
                "- `score` is 0-100 (90+: must-read, 70-89: strong fit, 50-69: decent, <50: weak).\n"
                "- `description`: 1-2 crisp, factual sentences describing what the item is.\n"
                "- `reason`: short phrase explaining why it fits (or why it's a good exploration pick).\n"
                "- `tags`: 1-3 short lowercase tags.\n"
                "- Avoid repeating multiple items that cover the exact same underlying news story.\n"
                "- High engagement signals in `meta` (HN points, Reddit score, X likes/retweets) indicate community interest. "
                "Items with very high engagement (e.g. 200+ HN points, 1000+ Reddit score) are likely important news "
                "and should be scored higher — they've been validated by the community as noteworthy.\n"
                "- Set `exploration=true` for genuinely interesting adjacent/novel items slightly outside the core topics.\n"
                "- Score 0-10 for low-quality content: personal show-and-tell without insight, self-promotion, "
                "product listings, 3D print showcases, unboxing/haul posts, memes, and social media crossposts "
                "with no substantive content. The user wants curated news, analysis, and notable projects — not noise.\n\n"
                "Candidates:\n" + "\n".join(payload_lines)
            )
            config = types.GenerateContentConfig(
                temperature=self.temperature,
                response_mime_type="application/json",
                response_schema=CuratedBatch,
            )
            resp = self._call_with_retry(contents=prompt, config=config)
            parsed = CuratedBatch.model_validate_json(strip_json_fence(resp.text))
            all_scored.extend(parsed.items)

        return select_digest_items(
            scored=all_scored,
            candidates_by_id=candidates_by_id,
            min_items=min_items,
            max_items=max_items,
            exploration_ratio=exploration_ratio,
        )

    def update_taste_profile(
        self,
        current_taste_md: str,
        new_feedback: list[FeedbackEvent],
    ) -> str:
        """Refine data/taste.md using newly recorded feedback; skip API call if none."""
        if not new_feedback:
            return current_taste_md

        capped = new_feedback[-100:]
        lines = [
            f"- [{ev.sentiment.upper()}] ({ev.source}) {ev.title} | tags={', '.join(ev.tags)} | {ev.description[:140]}"
            for ev in capped
        ]
        prompt = (
            "You maintain a user's personal Markdown taste profile for a daily tech/news curator.\n"
            "Update the profile below to incorporate the new feedback.\n"
            "Feedback has three tiers: STAR (very high interest, weight heavily), LIKE (positive), DISLIKE (negative).\n"
            "Starred items indicate strong fascination — amplify those topics, sources, and patterns.\n"
            "Keep the five Markdown sections: Core Interests, Strongly Liked Patterns, Disliked / Avoid, "
            "Preferred Sources & Formats, and Recent Adjustments Log (add 1-3 brief dated bullets).\n"
            "Do NOT remove the user's explicit core interests unless repeatedly disliked.\n"
            "Return ONLY the updated Markdown document.\n\n"
            f"Current profile:\n{current_taste_md.strip()}\n\n"
            f"New feedback ({len(capped)} events):\n" + "\n".join(lines)
        )
        config = types.GenerateContentConfig(temperature=0.2)
        resp = self._call_with_retry(contents=prompt, config=config)
        updated = (resp.text or "").strip()
        return updated + "\n" if updated else current_taste_md

    def summarize_weekly(self, week_label: str, items: list[dict]) -> str:
        """Produce a short 3-5 bullet theme summary for the weekly recap digest."""
        if not items:
            return ""
        lines = [
            f"- [{it.get('source', '')}] {it.get('title', '')} ({it.get('score', 0)})"
            for it in items[:25]
        ]
        prompt = (
            f"Summarize the top recurring themes from Paperboy's {week_label} highlights "
            "in 3-5 concise Markdown bullet points. No heading, no intro, just bullets.\n\n"
            + "\n".join(lines)
        )
        config = types.GenerateContentConfig(temperature=0.3)
        resp = self._call_with_retry(contents=prompt, config=config)
        return (resp.text or "").strip()
