from pathlib import Path

import httpx

from paperboy.research import extract_research_url, fetch_page_excerpt, run_research_issue


class _FakeIssues:
    def __init__(self) -> None:
        self.comments: list[tuple[int, str]] = []

    def comment_issue(self, issue_number: int, body: str) -> dict:
        self.comments.append((issue_number, body))
        return {"id": 1}


def _write_min_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "config.yaml"
    cfg.write_text("timezone: Europe/Warsaw\ntopics:\n  - rust\n", encoding="utf-8")
    return cfg


def test_extract_research_url_prefers_url_field():
    body = "- **Title:** Demo\n- **URL:** https://github.com/owner/repo\n- **Discussion:** https://news.ycombinator.com/item?id=1"
    assert extract_research_url(body) == "https://github.com/owner/repo"
    assert extract_research_url("See https://example.com/post") == "https://example.com/post"
    assert extract_research_url("No links here") is None


def test_fetch_page_excerpt_github_readme_and_html():
    def handler(request: httpx.Request) -> httpx.Response:
        if "api.github.com/repos/owner/repo/readme" in str(request.url):
            return httpx.Response(200, text="# Repo README\nGreat tool.")
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text="<html><head><style>body{}</style></head><body><h1>Hello</h1><script>alert(1)</script><p>World</p></body></html>",
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert fetch_page_excerpt("https://github.com/owner/repo", http_client=client) == "# Repo README\nGreat tool."
        assert fetch_page_excerpt("https://example.com/post", http_client=client) == "Hello World"


def test_run_research_issue_posts_comment(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    cfg = _write_min_config(tmp_path)
    issues = _FakeIssues()
    captured = {}

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="# OceanLauncher\nRust launcher.")

    def fake_llm(**kwargs) -> str:
        captured["prompt"] = kwargs["prompt"]
        return "## Summary\nOceanLauncher is a Rust launcher."

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        code = run_research_issue(
            10,
            issue_title="Research: gavesh-uhh/OceanLauncher",
            issue_body="- **URL:** https://github.com/gavesh-uhh/OceanLauncher",
            config_path=cfg,
            issues_client=issues,
            http_client=client,
            llm_fn=fake_llm,
        )

    assert code == 0
    assert "OceanLauncher" in captured["prompt"]
    assert "Rust launcher." in captured["prompt"]
    assert issues.comments == [(10, "## Summary\nOceanLauncher is a Rust launcher.")]
