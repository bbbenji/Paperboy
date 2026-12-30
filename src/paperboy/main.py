"""CLI orchestrator for Paperboy's daily curation pipeline."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from paperboy.config import PaperboyConfig, load_config
from paperboy.curator import Curator
from paperboy.discovery import (
    fetch_web_search_candidates,
    generate_search_queries,
    merge_dynamic_queries,
)
from paperboy.doctor import run_doctor
from paperboy.fetchers import fetch_all_candidates
from paperboy.formatter import (
    render_archive_index,
    render_digest_markdown,
    render_issue_body,
    render_job_summary,
)
from paperboy.github_issues import (
    GitHubIssuesClient,
    diff_feedback,
    parse_issue_feedback,
    parse_mute_directives,
    parse_saved_directives,
)
from paperboy.llm import default_base_url_for, default_model_for, resolve_provider
from paperboy.models import Candidate, FeedbackEvent
from paperboy.notifier import send_ntfy_digest
from paperboy.pages import build_site, load_digest_history, update_digest_history
from paperboy.research import run_research_issue
from paperboy.state import (
    append_feedback_events,
    load_effective_feedback,
    load_feedback_events,
    load_health,
    load_mutes,
    load_saved,
    load_seen,
    load_taste,
    prune_seen,
    save_health,
    save_mutes,
    save_saved,
    save_seen,
    save_taste,
)
from paperboy.weekly import render_weekly_recap, select_weekly_highlights, week_label_for

logger = logging.getLogger(__name__)


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _ingest_feedback_and_close_old(
    issues_client: Any,
    cfg: PaperboyConfig,
    today: date,
    now_iso: str,
    existing_events: list[FeedbackEvent],
    allowed_authors: set[str] | None = None,
    saved_changes: dict[str, list] | None = None,
) -> tuple[list[FeedbackEvent], list[int], list[str], list[str]]:
    since_iso = (
        datetime(today.year, today.month, today.day, tzinfo=UTC)
        - timedelta(days=cfg.issues.lookback_days)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    issues_client.ensure_label(cfg.issues.label)
    issues_client.ensure_label(cfg.issues.feedback_label, color="0e8a16", description="Paperboy reader feedback")
    recent_digest = issues_client.list_recent_digest_issues(cfg.issues.label, since_iso)
    recent_feedback = issues_client.list_recent_digest_issues(cfg.issues.feedback_label, since_iso)
    recent_issues = recent_digest + recent_feedback
    feedback_issue_numbers = {int(i["number"]) for i in recent_feedback}
    effective = load_effective_feedback(existing_events)
    new_events: list[FeedbackEvent] = []
    muted_domains: list[str] = []
    muted_sources: list[str] = []
    close_cutoff = today - timedelta(days=cfg.issues.auto_close_after_days)
    closed_numbers: list[int] = []

    for issue in recent_issues:
        number = int(issue["number"])
        is_feedback = number in feedback_issue_numbers
        author = ((issue.get("user") or {}).get("login") or "").lower()
        if is_feedback and allowed_authors and author and author not in allowed_authors:
            logger.warning(
                "Ignoring feedback issue #%d from unauthorized user %r (only repo owner allowed).",
                number,
                author,
            )
            continue

        body = issue.get("body") or ""
        parsed = parse_issue_feedback(number, body, now_iso)
        changed = diff_feedback(parsed, effective)
        if changed:
            new_events.extend(changed)
            for ev in changed:
                effective[(ev.issue_number, ev.item_id)] = ev

        doms, srcs = parse_mute_directives(body)
        muted_domains.extend(doms)
        muted_sources.extend(srcs)

        if saved_changes is not None:
            saves, unsaves = parse_saved_directives(body)
            saved_changes.setdefault("save", []).extend(saves)
            saved_changes.setdefault("unsave", []).extend(unsaves)

        created_date = _parse_iso_date(issue.get("created_at"))
        is_processed_feedback = is_feedback and issue.get("state") == "open"
        if is_processed_feedback or (
            issue.get("state") == "open"
            and created_date is not None
            and created_date < close_cutoff
            and created_date < today
        ):
            issues_client.close_issue(number)
            closed_numbers.append(number)

    return new_events, closed_numbers, list(dict.fromkeys(muted_domains)), list(dict.fromkeys(muted_sources))


def _apply_saved_changes(saved: dict[str, dict], saved_changes: dict[str, list]) -> bool:
    """Apply parsed save/unsave directives to the saved map. Returns True if changed."""
    changed = False
    for entry in saved_changes.get("save", []):
        item_id = str(entry.get("id") or "").strip()
        if not item_id:
            continue
        if saved.get(item_id) != entry:
            saved[item_id] = entry
            changed = True
    for item_id in saved_changes.get("unsave", []):
        clean = str(item_id).strip()
        if clean in saved:
            del saved[clean]
            changed = True
    return changed


def _build_curator(cfg: PaperboyConfig, provider: str, llm_api_key: str) -> Curator:
    selected_model = cfg.llm.model
    if provider != "gemini" and selected_model == default_model_for("gemini") and not os.environ.get("LLM_MODEL"):
        selected_model = default_model_for(provider)
    fallback_models = (
        cfg.llm.fallback_models if provider == "gemini" or os.environ.get("LLM_FALLBACK_MODELS") else []
    )
    base_url = cfg.llm.base_url or default_base_url_for(cfg.llm.provider or os.environ.get("LLM_PROVIDER"))
    return Curator(
        api_key=llm_api_key,
        model=selected_model,
        fallback_models=fallback_models,
        temperature=cfg.llm.temperature,
        max_candidates_per_batch=cfg.llm.max_candidates_per_batch,
        provider=provider,
        base_url=base_url,
    )


def _write_onboarding_summary() -> None:
    """Write a first-run setup checklist to GITHUB_STEP_SUMMARY when LLM config is missing."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    checklist = (
        "## Paperboy setup needed\n\n"
        "No LLM API key was found for this run. Complete these steps once:\n\n"
        "1. Add a secret in **Settings -> Secrets and variables -> Actions -> Secrets**:\n"
        "   - `GEMINI_API_KEY` (default model: `gemini-3.5-flash-lite`), or\n"
        "   - `OPENAI_API_KEY`, or\n"
        "   - `ANTHROPIC_API_KEY`, or\n"
        "   - Set repository variable `LLM_PROVIDER=github` to use GitHub Models with `GITHUB_TOKEN`.\n"
        "2. Enable GitHub Pages: **Settings -> Pages -> Source -> GitHub Actions**.\n"
        "3. Re-run **Actions -> Paperboy Daily Digest -> Run workflow** with `force` checked.\n"
    )
    try:
        with Path(summary_path).open("a", encoding="utf-8") as fh:
            fh.write(checklist + "\n")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to write onboarding summary: %s", exc)


def _emit_health_annotations(run_health: dict | None) -> None:
    """Emit GitHub Actions ::warning:: annotations for quiet source failures."""
    if os.environ.get("GITHUB_ACTIONS") != "true" or not run_health:
        return
    errors: dict[str, str] = run_health.get("errors") or {}
    for source_name, err_name in sorted(errors.items()):
        print(f"::warning title=Paperboy source error::{source_name} failed ({err_name})")
    sources: dict[str, int] = run_health.get("sources") or {}
    for source_name, count in sorted(sources.items()):
        if count == 0 and source_name not in errors:
            print(f"::warning title=Paperboy empty source::{source_name} returned 0 items")


def _write_job_summary(digest_date: date, health: dict | None, items: list) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    try:
        content = render_job_summary(digest_date, health, items)
        with Path(summary_path).open("a", encoding="utf-8") as fh:
            fh.write(content + "\n")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to write GITHUB_STEP_SUMMARY: %s", exc)


def _report_source_errors(
    issues_client: Any,
    run_health: dict | None,
    run_date: date,
    label: str = "source-health",
) -> list[str]:
    """Open deduplicated GitHub issues for failing source fetchers."""
    errors: dict[str, str] = (run_health or {}).get("errors") or {}
    if not errors or issues_client is None:
        return []
    created_sources: list[str] = []
    try:
        issues_client.ensure_label(label, color="d93f0b", description="Paperboy fetcher error")
        since_iso = (
            datetime(run_date.year, run_date.month, run_date.day, tzinfo=UTC) - timedelta(days=30)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        existing = issues_client.list_recent_digest_issues(label, since_iso)
        open_titles = [
            (issue.get("title") or "").lower()
            for issue in existing
            if issue.get("state") == "open"
        ]
        for source_name, err_name in sorted(errors.items()):
            marker = f"[source-health] {source_name}".lower()
            if any(marker in title for title in open_titles):
                continue
            title = f"[source-health] {source_name} failed ({err_name})"
            body = (
                f"Paperboy hit a fetcher error on **{run_date.isoformat()}**.\n\n"
                f"- **Source:** `{source_name}`\n"
                f"- **Error:** `{err_name}`\n\n"
                f"Please inspect the corresponding fetcher in `src/paperboy/fetchers/`, "
                f"identify the root cause, and propose a fix with tests."
            )
            issues_client.create_issue(title, body, label)
            created_sources.append(source_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to report source-health issues: %s", exc)
    return created_sources


def run_pages_only(
    config_path: Path = Path("config.yaml"),
    data_dir: Path = Path("data"),
    site_dir: Path = Path("site"),
) -> int:
    """Rebuild the static Pages reader from existing data/digests.json without fetching or calling an LLM."""
    cfg = load_config(config_path)
    digests_json = data_dir / "digests.json"
    if not digests_json.exists():
        logger.info("No %s found; skipping Pages build.", digests_json)
        return 0
    history = load_digest_history(digests_json)
    if not history:
        logger.info("%s is empty; skipping Pages build.", digests_json)
        return 0
    env_view = (os.environ.get("DIGEST_VIEW") or "").strip().lower()
    active_view = env_view if env_view in {"compact", "balanced", "detailed"} else cfg.digest.view
    build_site(
        site_dir=site_dir,
        history=history,
        repo=os.environ.get("GITHUB_REPOSITORY", "") or "bbbenji/Paperboy",
        feedback_label=cfg.issues.feedback_label,
        default_view=active_view,
        health=load_health(data_dir / "health.json"),
        weather_city=cfg.weather_city,
        saved=load_saved(data_dir / "saved.json"),
    )
    logger.info("Rebuilt Pages site in %s from %s.", site_dir, digests_json)
    return 0


def run_feedback_only(
    config_path: Path = Path("config.yaml"),
    data_dir: Path = Path("data"),
    today: date | None = None,
    curator: Any | None = None,
    issues_client: Any | None = None,
) -> int:
    """Ingest owner feedback issues, update taste/mutes, and close processed issues."""
    cfg = load_config(config_path)
    run_date = today or datetime.now(tz=ZoneInfo(cfg.timezone)).date()
    now_iso = datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    feedback_path = data_dir / "feedback.jsonl"
    taste_path = data_dir / "taste.md"
    mutes_path = data_dir / "mutes.json"
    saved_path = data_dir / "saved.json"

    existing_events = load_feedback_events(feedback_path)
    mutes = load_mutes(mutes_path)
    saved = load_saved(saved_path)
    taste_md = os.environ.get("PAPERBOY_TASTE") or load_taste(taste_path, topics=cfg.topics)

    github_token = os.environ.get("GITHUB_TOKEN") or None
    github_repo = os.environ.get("GITHUB_REPOSITORY", "")

    owns_issues = False
    if issues_client is None:
        if not github_token or not github_repo:
            logger.error("GITHUB_TOKEN and GITHUB_REPOSITORY are required for --feedback-only.")
            return 1
        issues_client = GitHubIssuesClient(repo=github_repo, token=github_token)
        owns_issues = True

    try:
        allowed_authors = {github_repo.split("/", 1)[0].lower()} if "/" in github_repo else None
        saved_changes: dict[str, list] = {}
        new_feedback, closed, new_muted_domains, new_muted_sources = _ingest_feedback_and_close_old(
            issues_client=issues_client,
            cfg=cfg,
            today=run_date,
            now_iso=now_iso,
            existing_events=existing_events,
            allowed_authors=allowed_authors,
            saved_changes=saved_changes,
        )
        if new_feedback:
            if curator is None:
                provider, llm_api_key = resolve_provider(cfg.llm.provider)
                if not llm_api_key and not cfg.llm.base_url and not default_base_url_for(cfg.llm.provider):
                    logger.error("No LLM API key found for taste profile rewrite.")
                    return 1
                curator = _build_curator(cfg, provider, llm_api_key)
            logger.info("Recorded %d new/changed feedback events.", len(new_feedback))
            taste_md = curator.update_taste_profile(taste_md, new_feedback)
            append_feedback_events(feedback_path, new_feedback)
            save_taste(taste_path, taste_md)
        if new_muted_domains or new_muted_sources:
            mutes = {
                "domains": sorted(set(mutes["domains"]) | set(new_muted_domains)),
                "sources": sorted(set(mutes["sources"]) | set(new_muted_sources)),
            }
            save_mutes(mutes_path, mutes)
            logger.info("Updated mutes: %d domains, %d sources", len(mutes["domains"]), len(mutes["sources"]))
        if _apply_saved_changes(saved, saved_changes):
            save_saved(saved_path, saved)
            logger.info("Updated saved bookmarks: %d total", len(saved))
        if closed:
            logger.info("Closed %d processed feedback issues: %s", len(closed), closed)
        return 0
    finally:
        if owns_issues and hasattr(issues_client, "close"):
            issues_client.close()


def run_pipeline(
    config_path: Path = Path("config.yaml"),
    data_dir: Path = Path("data"),
    digests_dir: Path = Path("digests"),
    site_dir: Path = Path("site"),
    today: date | None = None,
    dry_run: bool = False,
    force: bool = False,
    force_weekly: bool = False,
    output_path: Path | None = None,
    fetcher: Callable[..., list[Candidate]] = fetch_all_candidates,
    curator: Any | None = None,
    issues_client: Any | None = None,
    notifier: Callable[..., bool] = send_ntfy_digest,
) -> int:
    """Execute the full Paperboy daily pipeline."""
    cfg = load_config(config_path)
    run_date = today or datetime.now(tz=ZoneInfo(cfg.timezone)).date()
    now_iso = datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    digest_file = digests_dir / f"{run_date.isoformat()}.md"
    if not dry_run and not force and not force_weekly and digest_file.exists():
        digests_json = data_dir / "digests.json"
        if digests_json.exists():
            history = load_digest_history(digests_json)
            if history:
                active_view = os.environ.get("DIGEST_VIEW") or cfg.digest.view
                build_site(
                    site_dir=site_dir,
                    history=history,
                    repo=os.environ.get("GITHUB_REPOSITORY", "") or "bbbenji/Paperboy",
                    feedback_label=cfg.issues.feedback_label,
                    default_view=active_view,
                    health=load_health(data_dir / "health.json"),
                    weather_city=cfg.weather_city,
                )
                logger.info("Rebuilt Pages site from %s.", digests_json)
        logger.info("Digest %s already exists; skipping (use --force to regenerate).", digest_file)
        return 0

    seen_path = data_dir / "seen.json"
    feedback_path = data_dir / "feedback.jsonl"
    taste_path = data_dir / "taste.md"
    mutes_path = data_dir / "mutes.json"
    health_path = data_dir / "health.json"
    saved_path = data_dir / "saved.json"

    seen = prune_seen(load_seen(seen_path), today=run_date, retention_days=cfg.digest.seen_retention_days)
    existing_events = load_feedback_events(feedback_path)
    mutes = load_mutes(mutes_path)
    saved = load_saved(saved_path)
    taste_md = os.environ.get("PAPERBOY_TASTE") or load_taste(taste_path, topics=cfg.topics)

    provider, llm_api_key = resolve_provider(cfg.llm.provider)
    github_token = os.environ.get("GITHUB_TOKEN") or None
    github_repo = os.environ.get("GITHUB_REPOSITORY", "")
    reddit_client_id = os.environ.get("REDDIT_CLIENT_ID") or None
    reddit_client_secret = os.environ.get("REDDIT_CLIENT_SECRET") or None
    reddit_feed_url = os.environ.get("REDDIT_FEED_URL") or None
    x_bearer_token = os.environ.get("X_BEARER_TOKEN") or None

    owns_issues = False
    if issues_client is None and not dry_run and github_token and github_repo:
        issues_client = GitHubIssuesClient(repo=github_repo, token=github_token)
        owns_issues = True

    if curator is None:
        if not llm_api_key and not cfg.llm.base_url and not default_base_url_for(cfg.llm.provider or os.environ.get("LLM_PROVIDER")):
            logger.error(
                "No LLM API key found. Set GEMINI_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, or LLM_API_KEY."
            )
            _write_onboarding_summary()
            return 1
        curator = _build_curator(cfg, provider, llm_api_key)

    new_feedback: list[FeedbackEvent] = []
    new_muted_domains: list[str] = []
    new_muted_sources: list[str] = []
    saved_changed = False
    run_health: dict = load_health(health_path)
    try:
        if not dry_run and issues_client is not None:
            allowed_authors = (
                {github_repo.split("/", 1)[0].lower()} if "/" in github_repo else None
            )
            saved_changes: dict[str, list] = {}
            new_feedback, closed, new_muted_domains, new_muted_sources = _ingest_feedback_and_close_old(
                issues_client=issues_client,
                cfg=cfg,
                today=run_date,
                now_iso=now_iso,
                existing_events=existing_events,
                allowed_authors=allowed_authors,
                saved_changes=saved_changes,
            )
            saved_changed = _apply_saved_changes(saved, saved_changes)
            if new_feedback:
                logger.info("Recorded %d new/changed feedback events.", len(new_feedback))
                taste_md = curator.update_taste_profile(taste_md, new_feedback)
            if new_muted_domains or new_muted_sources:
                mutes = {
                    "domains": sorted(set(mutes["domains"]) | set(new_muted_domains)),
                    "sources": sorted(set(mutes["sources"]) | set(new_muted_sources)),
                }
                logger.info("Updated mutes: %d domains, %d sources", len(mutes["domains"]), len(mutes["sources"]))
            if closed:
                logger.info("Closed %d processed/old issues: %s", len(closed), closed)

        eff_muted_domains = set(mutes["domains"]) | {d.lower() for d in cfg.muted_domains}
        eff_muted_sources = set(mutes["sources"]) | {s.lower() for s in cfg.muted_sources}
        github_owner = github_repo.split("/", 1)[0] if "/" in github_repo else None
        stats_out: dict = {}

        effective_events = list(load_effective_feedback(existing_events + new_feedback).values())
        dynamic_queries: list[str] = []
        fetch_cfg = cfg
        if cfg.dynamic_queries_enabled:
            existing_q = (
                list(cfg.sources.hacker_news.queries)
                + list(cfg.sources.bluesky.queries)
                + list(cfg.sources.github.queries)
            )
            selected_model = cfg.llm.model
            if provider != "gemini" and selected_model == default_model_for("gemini") and not os.environ.get("LLM_MODEL"):
                selected_model = default_model_for(provider)
            base_url = cfg.llm.base_url or default_base_url_for(cfg.llm.provider or os.environ.get("LLM_PROVIDER"))
            dynamic_queries = generate_search_queries(
                taste_md=taste_md,
                topics=cfg.topics,
                recent_feedback=effective_events,
                existing_queries=existing_q,
                max_queries=cfg.dynamic_queries_max,
                provider=provider,
                api_key=llm_api_key,
                model=selected_model,
                base_url=base_url,
            )
            if dynamic_queries:
                logger.info("Generated %d dynamic search queries: %s", len(dynamic_queries), dynamic_queries)
                fetch_cfg = merge_dynamic_queries(cfg, dynamic_queries)

        all_candidates = fetcher(
            fetch_cfg,
            github_token=github_token,
            github_username=github_owner,
            reddit_client_id=reddit_client_id,
            reddit_client_secret=reddit_client_secret,
            reddit_feed_url=reddit_feed_url,
            x_bearer_token=x_bearer_token,
            muted_domains=eff_muted_domains,
            muted_sources=eff_muted_sources,
            stats_out=stats_out,
        )
        if stats_out:
            run_health = stats_out

        if cfg.web_search_enabled and provider == "gemini" and llm_api_key:
            web_queries = (dynamic_queries or cfg.topics)[: cfg.web_search_max_queries]
            if web_queries and "web_search" not in eff_muted_sources:
                web_cands = fetch_web_search_candidates(
                    web_queries,
                    api_key=llm_api_key,
                    model=cfg.llm.model,
                )
                existing_ids = {c.id for c in all_candidates}
                added_web = [c for c in web_cands if c.id not in existing_ids]
                if added_web:
                    all_candidates.extend(added_web)
                    run_health.setdefault("sources", {})["web_search"] = len(added_web)
                    logger.info("Added %d candidates from Gemini web search grounding.", len(added_web))

        fresh_candidates = [c for c in all_candidates if c.id not in seen]
        logger.info(
            "Fetched %d candidates (%d unseen after dedup).",
            len(all_candidates),
            len(fresh_candidates),
        )
        if not fresh_candidates:
            logger.error("Zero unseen candidates remaining; aborting without modifying state.")
            return 1

        digest_items = curator.curate(
            candidates=fresh_candidates,
            taste_md=taste_md,
            topics=cfg.topics,
            recent_feedback=effective_events,
            min_items=cfg.digest.min_items,
            max_items=cfg.digest.max_items,
            exploration_ratio=cfg.digest.exploration_ratio,
        )
        if not digest_items:
            logger.error("Curator returned zero items; aborting without modifying state.")
            return 1

        env_view = (os.environ.get("DIGEST_VIEW") or "").strip().lower()
        active_view = env_view if env_view in {"compact", "balanced", "detailed"} else cfg.digest.view
        reader_url: str | None = None
        if "/" in github_repo:
            owner, repo_name = github_repo.split("/", 1)
            reader_url = f"https://{owner.lower()}.github.io/{repo_name}/"

        if dry_run:
            preview = render_digest_markdown(run_date, digest_items, issue_url=None, view=active_view)
            if output_path is not None:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(preview, encoding="utf-8")
                logger.info("Wrote dry-run preview to %s", output_path)
            else:
                sys.stdout.write(preview)
            return 0

        rel_digest_path = f"digests/{run_date.isoformat()}.md"
        issue_url: str | None = None
        if issues_client is not None and cfg.issues.create_daily_issue:
            issue_title = f"Paperboy Digest — {run_date.isoformat()}"
            issue_body = render_issue_body(run_date, digest_items, digest_path=rel_digest_path)
            created = issues_client.create_issue(issue_title, issue_body, cfg.issues.label)
            issue_url = created.get("html_url")
            logger.info("Created daily feedback issue: %s", issue_url)

        digest_md = render_digest_markdown(
            run_date,
            digest_items,
            issue_url=issue_url,
            view=active_view,
            reader_url=reader_url,
        )
        digests_dir.mkdir(parents=True, exist_ok=True)
        digest_file.write_text(digest_md, encoding="utf-8")

        history = update_digest_history(data_dir / "digests.json", run_date, digest_items)

        should_weekly = force_weekly or (
            cfg.weekly_recap_enabled and run_date.weekday() == cfg.weekly_recap_day
        )
        if should_weekly:
            label = week_label_for(run_date)
            highlights = select_weekly_highlights(history, run_date, limit=20)
            if highlights:
                summary = ""
                if hasattr(curator, "summarize_weekly"):
                    try:
                        summary = curator.summarize_weekly(label, highlights)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Weekly summary generation failed: %s", exc)
                weekly_path = digests_dir / f"weekly-{label}.md"
                weekly_path.write_text(render_weekly_recap(label, highlights, summary), encoding="utf-8")
                logger.info("Wrote weekly recap %s", weekly_path)

        (digests_dir / "README.md").write_text(render_archive_index(digests_dir), encoding="utf-8")

        if stats_out:
            save_health(health_path, run_health)

        build_site(
            site_dir=site_dir,
            history=history,
            repo=github_repo or "bbbenji/Paperboy",
            feedback_label=cfg.issues.feedback_label,
            default_view=active_view,
            health=run_health,
            weather_city=cfg.weather_city,
            saved=saved,
        )

        for item in digest_items:
            seen[item.candidate.id] = run_date.isoformat()
        save_seen(seen_path, seen)

        if new_feedback or not taste_path.exists():
            if new_feedback:
                append_feedback_events(feedback_path, new_feedback)
            save_taste(taste_path, taste_md)
        if new_muted_domains or new_muted_sources:
            save_mutes(mutes_path, mutes)
        if saved_changed:
            save_saved(saved_path, saved)

        if cfg.notifications.ntfy_topic:
            notifier(
                ntfy_url=cfg.notifications.ntfy_url,
                topic=cfg.notifications.ntfy_topic,
                digest_date=run_date,
                items=digest_items,
                reader_url=reader_url,
                token=cfg.notifications.ntfy_token,
            )

        if issues_client is not None:
            _report_source_errors(issues_client, run_health, run_date)

        _emit_health_annotations(run_health)
        _write_job_summary(run_date, run_health, digest_items)

        logger.info("Wrote %s with %d curated items.", digest_file, len(digest_items))
        return 0
    finally:
        if owns_issues and hasattr(issues_client, "close"):
            issues_client.close()


def cli(argv: list[str] | None = None) -> int:
    """Command-line entrypoint for Paperboy."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Paperboy daily news & repo curator")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"), help="Path to config.yaml")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Directory for state files")
    parser.add_argument("--digests-dir", type=Path, default=Path("digests"), help="Directory for daily digests")
    parser.add_argument("--date", type=date.fromisoformat, default=None, help="Override digest date (YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and curate without mutating state or issues")
    parser.add_argument("--force", action="store_true", help="Regenerate even if today's digest already exists")
    parser.add_argument("--weekly", action="store_true", help="Generate weekly recap digest for current ISO week")
    parser.add_argument("--check", action="store_true", help="Validate config, LLM setup, and state files")
    parser.add_argument("--pages-only", action="store_true", help="Rebuild site/ from data/digests.json only")
    parser.add_argument("--feedback-only", action="store_true", help="Ingest feedback issues and update taste/mutes only")
    parser.add_argument("--research-issue", type=int, default=None, help="Post an LLM research summary comment on the given issue number")
    parser.add_argument("--output", type=Path, default=None, help="Optional output file for --dry-run preview")
    args = parser.parse_args(argv)

    if args.check:
        return run_doctor(config_path=args.config, data_dir=args.data_dir)
    if args.pages_only:
        return run_pages_only(config_path=args.config, data_dir=args.data_dir)
    if args.feedback_only:
        return run_feedback_only(config_path=args.config, data_dir=args.data_dir, today=args.date)
    if args.research_issue is not None:
        return run_research_issue(issue_number=args.research_issue, config_path=args.config)

    return run_pipeline(
        config_path=args.config,
        data_dir=args.data_dir,
        digests_dir=args.digests_dir,
        today=args.date,
        dry_run=args.dry_run,
        force=args.force,
        force_weekly=args.weekly,
        output_path=args.output,
    )


if __name__ == "__main__":
    raise SystemExit(cli())
