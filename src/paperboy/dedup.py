"""Cross-source story deduplication using normalized title token similarity."""

from __future__ import annotations

import re

from paperboy.models import Candidate

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_PREFIX_RE = re.compile(r"^(?:show hn|ask hn|tell hn|launch hn|release|update)\s*:\s*", re.IGNORECASE)
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "with",
        "your",
    }
)


def normalize_title_tokens(title: str) -> set[str]:
    """Return meaningful lowercase alphanumeric tokens from a headline."""
    cleaned = _PREFIX_RE.sub("", title.strip())
    return {
        tok
        for tok in _TOKEN_RE.findall(cleaned.lower())
        if len(tok) >= 2 and tok not in _STOPWORDS
    }


def _candidate_richness(cand: Candidate) -> tuple[int, int, int]:
    """Higher tuple wins when two candidates cover the same underlying story."""
    engagement = int(cand.meta.get("points") or 0) + int(cand.meta.get("stars") or 0) + int(
        cand.meta.get("favourites") or 0
    )
    has_summary = 1 if len(cand.summary.strip()) >= 40 else 0
    return (engagement, has_summary, len(cand.summary))


def _are_same_story(tokens_a: set[str], tokens_b: set[str], threshold: float) -> bool:
    if len(tokens_a) < 4 or len(tokens_b) < 4:
        return False
    overlap = len(tokens_a & tokens_b)
    if overlap < 4:
        return False
    union = len(tokens_a | tokens_b)
    return (overlap / union) >= threshold


def deduplicate_stories(
    candidates: list[Candidate],
    similarity_threshold: float = 0.65,
) -> list[Candidate]:
    """Collapse cross-source duplicate headlines into the single richest candidate."""
    kept: list[tuple[Candidate, set[str]]] = []

    for cand in candidates:
        tokens = normalize_title_tokens(cand.title)
        match_idx: int | None = None
        for idx, (_existing, existing_tokens) in enumerate(kept):
            if _are_same_story(tokens, existing_tokens, similarity_threshold):
                match_idx = idx
                break

        if match_idx is None:
            kept.append((cand, tokens))
            continue

        existing, existing_tokens = kept[match_idx]
        if _candidate_richness(cand) > _candidate_richness(existing):
            winner, loser = cand, existing
            winner_tokens = tokens
        else:
            winner, loser = existing, cand
            winner_tokens = existing_tokens

        merged_tags = list(dict.fromkeys([*winner.tags, *loser.tags]))
        kept[match_idx] = (winner.model_copy(update={"tags": merged_tags}), winner_tokens)

    return [cand for cand, _ in kept]
