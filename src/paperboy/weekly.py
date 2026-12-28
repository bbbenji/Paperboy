"""Weekly recap digest selection and Markdown rendering."""

from __future__ import annotations

from datetime import date, timedelta


def week_label_for(today: date) -> str:
    """Return ISO week label like '2026-W52'."""
    iso_year, iso_week, _ = today.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def select_weekly_highlights(
    history: list[dict],
    today: date,
    limit: int = 20,
) -> list[dict]:
    """Select the highest-scoring unique items from the last 7 days of digest history."""
    cutoff = today - timedelta(days=6)
    best_by_id: dict[str, dict] = {}
    for digest in history:
        raw_date = str(digest.get("date") or "")
        try:
            d = date.fromisoformat(raw_date)
        except ValueError:
            continue
        if d < cutoff or d > today:
            continue
        for item in digest.get("items") or []:
            item_id = str(item.get("id") or item.get("url") or "")
            if not item_id:
                continue
            prev = best_by_id.get(item_id)
            if prev is None or int(item.get("score") or 0) > int(prev.get("score") or 0):
                best_by_id[item_id] = {**item, "digest_date": raw_date}

    ranked = sorted(best_by_id.values(), key=lambda it: int(it.get("score") or 0), reverse=True)
    return ranked[:limit]


def render_weekly_recap(
    week_label: str,
    items: list[dict],
    summary: str | None = None,
) -> str:
    """Render a clean weekly recap Markdown file."""
    lines = [
        f"# Paperboy Weekly Recap — {week_label}",
        "",
        f"**Highlights:** {len(items)} top items from the past 7 days.",
        "",
    ]
    if summary and summary.strip():
        lines.extend(["## Key Themes", "", summary.strip(), ""])

    lines.extend(["## Top Items", ""])
    for idx, item in enumerate(items, start=1):
        title = str(item.get("title") or "").replace("[", r"\[").replace("]", r"\]").strip()
        url = str(item.get("url") or "")
        source = str(item.get("source") or "unknown")
        score = item.get("score", 0)
        d = item.get("digest_date", "")
        desc = str(item.get("description") or "").replace("\n", " ").strip()
        lines.append(f"**{idx}. [{title}]({url})** · `{source}` · **{score}** · {d}  ")
        if desc:
            lines.append(desc)
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
