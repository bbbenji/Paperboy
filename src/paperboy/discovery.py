"""Taste-driven discovery: dynamic LLM search queries and Gemini Google Search grounding."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Callable

from google import genai
from google.genai import types

from paperboy.config import PaperboyConfig
from paperboy.llm import ProviderName, generate_text, strip_json_fence
from paperboy.models import Candidate, FeedbackEvent, candidate_id_for_url

logger = logging.getLogger(__name__)

_QUERY_SCHEMA = {
    "type": "object",
    "properties": {
        "queries": {
            "type": "array",
            "items": {"type": "string"},
        }
    },
    "required": ["queries"],
}


def generate_search_queries(
    *,
    taste_md: str,
    topics: list[str],
    recent_feedback: list[FeedbackEvent],
    existing_queries: list[str],
    max_queries: int = 4,
    provider: ProviderName = "gemini",
    api_key: str = "",
    model: str = "gemini-3.5-flash-lite",
    base_url: str | None = None,
    llm_fn: Callable[..., str] | None = None,
) -> list[str]:
    """Ask the LLM to propose fresh, concise search queries aligned with the user's taste."""
    if max_queries <= 0:
        return []

    positives = [ev.title for ev in recent_feedback if ev.sentiment in {"like", "star"}][-15:]
    existing_block = ", ".join(existing_queries[:20]) or "(none)"
    likes_block = "\n".join(f"- {t}" for t in positives) or "(none yet)"

    prompt = (
        f"Generate up to {max_queries} fresh, specific search queries (2-4 words each) "
        "to discover recent news, blog posts, or open-source projects matching this reader's taste.\n"
        "Avoid repeating the existing queries listed below. Return ONLY valid JSON with key 'queries'.\n\n"
        f"Topics: {', '.join(topics)}\n"
        f"Existing queries to avoid: {existing_block}\n\n"
        f"Recent likes/stars:\n{likes_block}\n\n"
        f"Taste profile:\n{taste_md[:2500]}\n"
    )

    caller = llm_fn or generate_text
    try:
        raw = caller(
            provider=provider,
            api_key=api_key,
            model=model,
            prompt=prompt,
            temperature=0.4,
            json_schema=_QUERY_SCHEMA,
            base_url=base_url,
        )
        data = json.loads(strip_json_fence(raw))
        raw_queries = data.get("queries") if isinstance(data, dict) else []
    except Exception as exc:  # noqa: BLE001
        logger.warning("Dynamic query generation failed: %s", exc)
        return []

    existing_lower = {q.strip().lower() for q in existing_queries if q.strip()}
    result: list[str] = []
    seen_lower: set[str] = set()
    for item in raw_queries or []:
        q = str(item).strip()
        ql = q.lower()
        if not q or ql in existing_lower or ql in seen_lower:
            continue
        seen_lower.add(ql)
        result.append(q)
        if len(result) >= max_queries:
            break
    return result


def merge_dynamic_queries(cfg: PaperboyConfig, extra_queries: list[str]) -> PaperboyConfig:
    """Return a copy of cfg with extra_queries appended to HN and Bluesky queries."""
    if not extra_queries:
        return cfg

    def _extend(base: list[str]) -> list[str]:
        seen = {q.strip().lower() for q in base if q.strip()}
        out = list(base)
        for q in extra_queries:
            ql = q.strip().lower()
            if ql and ql not in seen:
                seen.add(ql)
                out.append(q.strip())
        return out

    data = cfg.model_dump()
    data["sources"]["hacker_news"]["queries"] = _extend(data["sources"]["hacker_news"]["queries"])
    data["sources"]["bluesky"]["queries"] = _extend(data["sources"]["bluesky"]["queries"])
    return PaperboyConfig.model_validate(data)


def fetch_web_search_candidates(
    queries: list[str],
    *,
    api_key: str,
    model: str = "gemini-3.5-flash-lite",
    now: datetime | None = None,
    gemini_client: genai.Client | None = None,
) -> list[Candidate]:
    """Use Gemini Google Search grounding to return verified URLs from grounding metadata."""
    if not queries or (not api_key and gemini_client is None):
        return []

    current_time = now or datetime.now(tz=UTC)
    client = gemini_client if gemini_client is not None else genai.Client(api_key=api_key)
    candidates: list[Candidate] = []
    seen_urls: set[str] = set()

    for query in queries:
        prompt = (
            f"Find recent news articles, release notes, or technical blog posts about: {query}. "
            "Focus on content published in the last 48 hours."
        )
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                ),
            )
            resp_candidates = getattr(resp, "candidates", None) or []
            if not resp_candidates:
                continue
            grounding = getattr(resp_candidates[0], "grounding_metadata", None)
            chunks = getattr(grounding, "grounding_chunks", None) or []
            for chunk in chunks:
                web = getattr(chunk, "web", None)
                uri = (getattr(web, "uri", None) or "").strip()
                title = (getattr(web, "title", None) or "").strip()
                if not uri or not uri.startswith(("http://", "https://")) or uri in seen_urls:
                    continue
                seen_urls.add(uri)
                candidates.append(
                    Candidate(
                        id=candidate_id_for_url(uri),
                        title=title or uri,
                        url=uri,
                        source="web_search",
                        published_at=current_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        summary=f"Found via web search query: {query}",
                        tags=["web-search"],
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Web search grounding failed for query %r: %s", query, exc)

    return candidates
