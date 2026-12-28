from datetime import date
from pathlib import Path

from paperboy.main import _report_source_errors, run_feedback_only, run_pages_only, run_pipeline
from paperboy.models import Candidate, DigestItem


def _sample_candidates() -> list[Candidate]:
    return [
        Candidate(
            id="aaa11111",
            title="ESPHome 2026",
            url="https://example.com/esphome",
            source="rss:esphome",
            summary="New features.",
            tags=["esphome"],
        ),
        Candidate(
            id="bbb22222",
            title="Unused Old Seen",
            url="https://example.com/seen",
            source="hacker_news",
            summary="Already seen.",
            tags=["webdev"],
        ),
    ]


class _FakeCurator:
    def __init__(self) -> None:
        self.curate_calls = 0
        self.taste_calls = 0

    def curate(self, candidates, taste_md, topics, recent_feedback, min_items, max_items, exploration_ratio):
        self.curate_calls += 1
        return [
            DigestItem(
                candidate=c,
                rank=idx,
                score=90 - idx,
                description=f"Desc for {c.title}",
                reason="Matches interests.",
                tags=c.tags,
            )
            for idx, c in enumerate(candidates, start=1)
        ]

    def update_taste_profile(self, current_taste_md, new_feedback):
        self.taste_calls += 1
        return current_taste_md + "\n- Updated from feedback\n"


class _FakeIssues:
    def __init__(self, recent: list[dict] | None = None, feedback: list[dict] | None = None) -> None:
        self.recent = recent or []
        self.feedback = feedback or []
        self.created: list[dict] = []
        self.closed: list[int] = []
        self.labels: list[str] = []

    def ensure_label(self, name: str, color: str = "1d76db", description: str = "") -> None:
        self.labels.append(name)

    def list_recent_digest_issues(self, label: str, since_iso: str) -> list[dict]:
        if label == "paperboy-feedback":
            return self.feedback
        if label == "source-health":
            return self.recent
        return self.recent

    def create_issue(self, title: str, body: str, label: str) -> dict:
        issue = {"number": 42, "title": title, "body": body, "html_url": "https://github.com/o/r/issues/42"}
        self.created.append(issue)
        return issue

    def close_issue(self, issue_number: int) -> None:
        self.closed.append(issue_number)


def _write_min_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "timezone: Europe/Warsaw\n"
        "digest:\n  min_items: 1\n  max_items: 10\n  exploration_ratio: 0.1\n  seen_retention_days: 45\n"
        "issues:\n  label: paperboy-digest\n  lookback_days: 14\n  auto_close_after_days: 7\n"
        "topics:\n  - esphome\n  - webdev\n",
        encoding="utf-8",
    )
    return cfg


def test_run_pipeline_skips_when_digest_exists_and_not_forced(tmp_path):
    cfg = _write_min_config(tmp_path)
    digests = tmp_path / "digests"
    digests.mkdir()
    (digests / "2026-12-28.md").write_text("existing", encoding="utf-8")

    called = False

    def fetcher(_cfg, **_kw):
        nonlocal called
        called = True
        return _sample_candidates()

    curator = _FakeCurator()
    issues = _FakeIssues()
    code = run_pipeline(
        config_path=cfg,
        data_dir=tmp_path / "data",
        digests_dir=digests,
        today=date(2026, 12, 28),
        fetcher=fetcher,
        curator=curator,
        issues_client=issues,
    )
    assert code == 0
    assert not called
    assert curator.curate_calls == 0
    assert issues.created == []


def test_run_pipeline_dry_run_does_not_mutate_state_or_create_issue(tmp_path):
    cfg = _write_min_config(tmp_path)
    data = tmp_path / "data"
    digests = tmp_path / "digests"
    preview = tmp_path / "preview.md"
    curator = _FakeCurator()
    issues = _FakeIssues()

    code = run_pipeline(
        config_path=cfg,
        data_dir=data,
        digests_dir=digests,
        site_dir=tmp_path / "site",
        today=date(2026, 12, 28),
        dry_run=True,
        output_path=preview,
        fetcher=lambda _cfg, **_kw: _sample_candidates(),
        curator=curator,
        issues_client=issues,
    )
    assert code == 0
    assert preview.exists()
    assert "ESPHome 2026" in preview.read_text(encoding="utf-8")
    assert not (digests / "2026-12-28.md").exists()
    assert not (data / "seen.json").exists()
    assert not (tmp_path / "site" / "index.html").exists()
    assert issues.created == []


def test_run_pipeline_full_flow_ingests_feedback_updates_taste_and_publishes(tmp_path):
    cfg = _write_min_config(tmp_path)
    data = tmp_path / "data"
    digests = tmp_path / "digests"
    site = tmp_path / "site"
    data.mkdir()
    (data / "taste.md").write_text("# Taste\n", encoding="utf-8")
    (data / "seen.json").write_text('{"bbb22222": "2026-12-25"}\n', encoding="utf-8")

    old_issue = {
        "number": 3,
        "state": "open",
        "created_at": "2026-12-18T05:00:00Z",
        "body": (
            "### 1. [Nice HA Tool](https://example.com/ha)\n"
            "`github` · `home-assistant` · score 91 — Great tool.\n"
            "- [x] 👍 Like <!-- paperboy:item:ccc33333:like -->\n"
            "- [ ] 👎 Dislike <!-- paperboy:item:ccc33333:dislike -->\n"
        ),
    }
    reader_feedback_issue = {
        "number": 12,
        "state": "open",
        "created_at": "2026-12-28T05:00:00Z",
        "body": (
            "### 1. [Bad Ad](https://example.com/ad)\n"
            "`rss:news` · score 40 — Spammy.\n"
            "- [x] 👎 Dislike <!-- paperboy:item:ddd44444:dislike -->\n"
        ),
    }
    curator = _FakeCurator()
    issues = _FakeIssues(recent=[old_issue], feedback=[reader_feedback_issue])

    code = run_pipeline(
        config_path=cfg,
        data_dir=data,
        digests_dir=digests,
        site_dir=site,
        today=date(2026, 12, 28),
        fetcher=lambda _cfg, **_kw: _sample_candidates(),
        curator=curator,
        issues_client=issues,
    )
    assert code == 0
    assert curator.taste_calls == 1
    assert "Updated from feedback" in (data / "taste.md").read_text(encoding="utf-8")
    fb_text = (data / "feedback.jsonl").read_text(encoding="utf-8")
    assert "ccc33333" in fb_text
    assert "ddd44444" in fb_text
    assert 3 in issues.closed
    assert 12 in issues.closed
    assert issues.created == []  # No daily empty issue spam by default!
    digest_text = (digests / "2026-12-28.md").read_text(encoding="utf-8")
    assert "ESPHome 2026" in digest_text
    assert "Unused Old Seen" not in digest_text
    assert (site / "index.html").exists()
    assert (site / "digests.json").exists()
    seen_text = (data / "seen.json").read_text(encoding="utf-8")
    assert '"aaa11111": "2026-12-28"' in seen_text


def test_run_pipeline_ignores_feedback_from_non_owner(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "bbbenji/Paperboy")
    cfg = _write_min_config(tmp_path)
    data = tmp_path / "data"
    digests = tmp_path / "digests"
    site = tmp_path / "site"
    data.mkdir()
    (data / "taste.md").write_text("# Taste\n", encoding="utf-8")

    stranger_issue = {
        "number": 99,
        "state": "open",
        "user": {"login": "random_stranger"},
        "created_at": "2026-12-28T05:00:00Z",
        "body": (
            "### 1. [Spam](https://example.com/spam)\n"
            "`rss:news` · score 10 — Spam.\n"
            "- [x] ▲ Like <!-- paperboy:item:eee55555:like -->\n"
        ),
    }
    curator = _FakeCurator()
    issues = _FakeIssues(feedback=[stranger_issue])

    code = run_pipeline(
        config_path=cfg,
        data_dir=data,
        digests_dir=digests,
        site_dir=site,
        today=date(2026, 12, 28),
        fetcher=lambda _cfg, **_kw: _sample_candidates(),
        curator=curator,
        issues_client=issues,
    )
    assert code == 0
    assert curator.taste_calls == 0
    assert not (data / "feedback.jsonl").exists()
    assert 99 not in issues.closed


def test_run_pipeline_exits_nonzero_when_zero_candidates(tmp_path):
    cfg = _write_min_config(tmp_path)
    curator = _FakeCurator()
    issues = _FakeIssues()
    code = run_pipeline(
        config_path=cfg,
        data_dir=tmp_path / "data",
        digests_dir=tmp_path / "digests",
        today=date(2026, 12, 28),
        fetcher=lambda _cfg, **_kw: [],
        curator=curator,
        issues_client=issues,
    )
    assert code == 1
    assert issues.created == []
    assert not (tmp_path / "digests" / "2026-12-28.md").exists()


def test_run_pages_only_builds_site_and_handles_missing_history(tmp_path):
    cfg = _write_min_config(tmp_path)
    data = tmp_path / "data"
    site = tmp_path / "site"

    # Missing digests.json exits 0 cleanly without creating site/index.html.
    assert run_pages_only(config_path=cfg, data_dir=data, site_dir=site) == 0
    assert not (site / "index.html").exists()

    data.mkdir()
    (data / "digests.json").write_text(
        '[{"date": "2026-12-29", "items": [{"id": "aaa11111", "rank": 1, "title": "Hi", '
        '"url": "https://example.com", "source": "hn", "score": 90, "description": "d", '
        '"reason": "r", "tags": ["linux"]}]}]\n',
        encoding="utf-8",
    )
    assert run_pages_only(config_path=cfg, data_dir=data, site_dir=site) == 0
    assert (site / "index.html").exists()


def test_run_feedback_only_processes_owner_and_ignores_stranger(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "bbbenji/Paperboy")
    cfg = _write_min_config(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    (data / "taste.md").write_text("# Taste\n", encoding="utf-8")

    owner_issue = {
        "number": 10,
        "state": "open",
        "user": {"login": "bbbenji"},
        "created_at": "2026-12-29T08:00:00Z",
        "body": (
            "### 1. [Nice Tool](https://example.com/tool)\n"
            "`github` · score 90 — Great.\n"
            "- [x] Like <!-- paperboy:item:aaa11111:like -->\n"
            "- [x] Mute domain `spam.example` <!-- paperboy:mute:domain:spam.example -->\n"
        ),
    }
    stranger_issue = {
        "number": 11,
        "state": "open",
        "user": {"login": "stranger"},
        "created_at": "2026-12-29T08:05:00Z",
        "body": (
            "### 1. [Bad](https://example.com/bad)\n"
            "`rss` · score 10 — Bad.\n"
            "- [x] Dislike <!-- paperboy:item:bbb22222:dislike -->\n"
        ),
    }
    curator = _FakeCurator()
    issues = _FakeIssues(feedback=[owner_issue, stranger_issue])
    code = run_feedback_only(
        config_path=cfg,
        data_dir=data,
        today=date(2026, 12, 29),
        curator=curator,
        issues_client=issues,
    )
    assert code == 0
    assert curator.taste_calls == 1
    assert "aaa11111" in (data / "feedback.jsonl").read_text(encoding="utf-8")
    assert "bbb22222" not in (data / "feedback.jsonl").read_text(encoding="utf-8")
    assert "spam.example" in (data / "mutes.json").read_text(encoding="utf-8")
    assert 10 in issues.closed
    assert 11 not in issues.closed


def test_report_source_errors_deduplicates_open_issues():
    existing = [{"number": 5, "state": "open", "title": "[source-health] rss failed (TimeoutError)"}]
    issues = _FakeIssues(recent=existing)
    created = _report_source_errors(
        issues,
        {"errors": {"rss": "TimeoutError", "telegram": "HTTPError"}},
        date(2026, 12, 29),
    )
    assert created == ["telegram"]
    assert len(issues.created) == 1
    assert "[source-health] telegram failed (HTTPError)" == issues.created[0]["title"]


def test_run_pipeline_writes_github_step_summary(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    cfg = _write_min_config(tmp_path)
    curator = _FakeCurator()
    issues = _FakeIssues()

    def fetcher(_cfg, *, stats_out=None, **_kw):
        if stats_out is not None:
            stats_out.update(
                {
                    "kept_fresh": 2,
                    "dropped_stale": 4,
                    "dropped_muted": 1,
                    "collapsed_dupes": 0,
                    "sources": {"rss:esphome": 1, "hacker_news": 1},
                    "errors": {},
                }
            )
        return _sample_candidates()

    code = run_pipeline(
        config_path=cfg,
        data_dir=tmp_path / "data",
        digests_dir=tmp_path / "digests",
        site_dir=tmp_path / "site",
        today=date(2026, 12, 29),
        fetcher=fetcher,
        curator=curator,
        issues_client=issues,
    )
    assert code == 0
    text = summary_file.read_text(encoding="utf-8")
    assert "## Paperboy Daily Digest — 2026-12-29" in text
    assert "| Dropped stale | 4 |" in text


def test_run_feedback_only_syncs_saved_bookmarks_without_llm(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "bbbenji/Paperboy")
    cfg = _write_min_config(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    (data / "saved.json").write_text(
        '{"00011111": {"id": "00011111", "title": "Old", "url": "https://example.com/old", "source": "hn"}}\n',
        encoding="utf-8",
    )
    owner_issue = {
        "number": 20,
        "state": "open",
        "user": {"login": "bbbenji"},
        "created_at": "2026-12-29T09:00:00Z",
        "body": (
            "- [x] Save [New Story](https://example.com/new) `rss` <!-- paperboy:save:aaa11111 -->\n"
            "- [x] Unsave <!-- paperboy:unsave:00011111 -->\n"
        ),
    }
    issues = _FakeIssues(feedback=[owner_issue])
    # curator=None ensures no LLM key is required when only bookmarks change.
    code = run_feedback_only(
        config_path=cfg,
        data_dir=data,
        today=date(2026, 12, 29),
        curator=None,
        issues_client=issues,
    )
    assert code == 0
    saved_text = (data / "saved.json").read_text(encoding="utf-8")
    assert "aaa11111" in saved_text
    assert "00011111" not in saved_text
    assert 20 in issues.closed


def test_run_pipeline_writes_onboarding_summary_without_llm_key(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_API_KEY", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    cfg = _write_min_config(tmp_path)
    code = run_pipeline(
        config_path=cfg,
        data_dir=tmp_path / "data",
        digests_dir=tmp_path / "digests",
        site_dir=tmp_path / "site",
        today=date(2026, 12, 29),
        fetcher=lambda _cfg, **_kw: _sample_candidates(),
        curator=None,
        issues_client=_FakeIssues(),
    )
    assert code == 1
    assert "Paperboy setup needed" in summary_file.read_text(encoding="utf-8")


def test_emit_health_annotations_prints_warnings(monkeypatch, capsys):
    from paperboy.main import _emit_health_annotations

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    _emit_health_annotations({"errors": {"rss": "TimeoutError"}, "sources": {"hn": 0, "rss": 0}})
    out = capsys.readouterr().out
    assert "::warning title=Paperboy source error::rss failed (TimeoutError)" in out
    assert "::warning title=Paperboy empty source::hn returned 0 items" in out
    assert "rss returned 0 items" not in out
