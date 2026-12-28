"""Research assistant for paperboy-research GitHub issues."""

from __future__ import annotations

import html
import logging
import os
import re
from pathlib import Path
from typing import Any, Callable

import httpx

from paperboy.config import load_config
from paperboy.github_issues import GitHubIssuesClient
from paperboy.llm import default_base_url_for, default_model_for, generate_text, resolve_provider

logger = logging.getLogger(__name__)

_URL_FIELD_RE = re.compile(r"\*\*URL:\*\*\s*(https?://[^\s)>]+)")
_ANY_URL_RE = re.compile(r"https?://[^\s)>]+")
_GH_REPO_RE = re.compile(r"^https?://github\.com/([^/\s]+)/([^/\s#?]+)")
_STRIP_BLOCKS_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def extract_research_url(issue_body: str) -> str | None:
    """Extract the target URL from a paperboy-research issue body."""
    if not issue_body:
        return None
    m = _URL_FIELD_RE.search(issue_body)
    if m:
        return m.group(1).strip()
    m2 = _ANY_URL_RE.search(issue_body)
    return m2.group(0).strip() if m2 else None


def _html_to_text(raw_html: str) -> str:
    cleaned = _STRIP_BLOCKS_RE.sub(" ", raw_html)
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html.unescape(cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def fetch_page_excerpt(
    url: str,
    *,
    http_client: httpx.Client | None = None,
    github_token: str | None = None,
    max_chars: int = 8000,
) -> str:
    """Fetch a plain-text excerpt from a web page or GitHub repository README."""
    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=15.0, follow_redirects=True)
    try:
        gh_match = _GH_REPO_RE.match(url.strip())
        if gh_match:
            owner, repo = gh_match.group(1), gh_match.group(2).removesuffix(".git")
            headers = {"Accept": "application/vnd.github.raw+json"}
            if github_token:
                headers["Authorization"] = f"Bearer {github_token}"
            try:
                resp = client.get(f"https://api.github.com/repos/{owner}/{repo}/readme", headers=headers)
                if resp.status_code == 200 and resp.text.strip():
                    return resp.text.strip()[:max_chars]
            except Exception as exc:  # noqa: BLE001
                logger.warning("GitHub README fetch failed for %s/%s: %s", owner, repo, exc)

        resp = client.get(url, headers={"User-Agent": "PaperboyResearchBot/1.0"})
        resp.raise_for_status()
        content_type = (resp.headers.get("content-type") or "").lower()
        text = _html_to_text(resp.text) if "html" in content_type else resp.text.strip()
        return text[:max_chars]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch research URL %s: %s", url, exc)
        return ""
    finally:
        if owns_client:
            client.close()


def build_research_prompt(title: str, body: str, url: str | None, excerpt: str) -> str:
    """Build a concise prompt answering the research issue."""
    source_block = (
        f"Fetched source excerpt ({url}):\n\"\"\"\n{excerpt}\n\"\"\""
        if excerpt
        else f"No source text could be fetched from {url or 'the issue'}. Answer carefully from context and state clearly what you could not verify."
    )
    return (
        "You are Paperboy's research assistant. Write a concise, practical Markdown comment answering the issue below.\n"
        "Use short headings or bullet points. Do not invent facts not supported by the source excerpt.\n\n"
        f"Issue title: {title}\n\n"
        f"Issue body:\n{body}\n\n"
        f"{source_block}\n"
    )


def run_research_issue(
    issue_number: int,
    *,
    issue_title: str = "",
    issue_body: str = "",
    config_path: Path = Path("config.yaml"),
    issues_client: Any | None = None,
    http_client: httpx.Client | None = None,
    llm_fn: Callable[..., str] | None = None,
) -> int:
    """Fetch source context for a research issue, generate a summary, and post a comment."""
    cfg = load_config(config_path)
    title = issue_title or os.environ.get("PAPERBOY_RESEARCH_TITLE", "")
    body = issue_body or os.environ.get("PAPERBOY_RESEARCH_BODY", "")
    github_token = os.environ.get("GITHUB_TOKEN") or None
    github_repo = os.environ.get("GITHUB_REPOSITORY", "")

    owns_issues = False
    if issues_client is None:
        if not github_token or not github_repo:
            logger.error("GITHUB_TOKEN and GITHUB_REPOSITORY are required for --research-issue.")
            return 1
        issues_client = GitHubIssuesClient(repo=github_repo, token=github_token)
        owns_issues = True

    try:
        provider, api_key = resolve_provider(cfg.llm.provider)
        base_url = cfg.llm.base_url or default_base_url_for(cfg.llm.provider or os.environ.get("LLM_PROVIDER"))
        if llm_fn is None and not api_key and not base_url:
            logger.error("No LLM API key found for --research-issue.")
            return 1

        model = cfg.llm.model
        if provider != "gemini" and model == default_model_for("gemini") and not os.environ.get("LLM_MODEL"):
            model = default_model_for(provider)

        url = extract_research_url(body)
        excerpt = (
            fetch_page_excerpt(url, http_client=http_client, github_token=github_token)
            if url
            else ""
        )
        prompt = build_research_prompt(title, body, url, excerpt)
        caller = llm_fn or generate_text
        answer = caller(
            provider=provider,
            api_key=api_key,
            model=model,
            prompt=prompt,
            temperature=cfg.llm.temperature,
            base_url=base_url,
        ).strip()
        if not answer:
            logger.error("LLM returned an empty research response.")
            return 1

        issues_client.comment_issue(issue_number, answer)
        logger.info("Posted research comment on issue #%d.", issue_number)
        return 0
    finally:
        if owns_issues and hasattr(issues_client, "close"):
            issues_client.close()
