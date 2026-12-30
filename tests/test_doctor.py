from paperboy.doctor import run_doctor


def test_run_doctor_passes_without_leaking_secret(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("timezone: Europe/Warsaw\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "SUPER_SECRET_VALUE_DO_NOT_PRINT")
    code = run_doctor(config_path=cfg, data_dir=tmp_path / "data")
    out = capsys.readouterr().out
    assert code == 0
    assert "configured" in out
    assert "SUPER_SECRET_VALUE_DO_NOT_PRINT" not in out


def test_run_doctor_fails_on_invalid_config(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("digest:\n  min_items: 50\n  max_items: 5\n", encoding="utf-8")
    assert run_doctor(config_path=cfg, data_dir=tmp_path / "data") == 1


def test_run_doctor_fails_on_invalid_timezone(tmp_path, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("timezone: Mars/Olympus_Mons\n", encoding="utf-8")
    code = run_doctor(config_path=cfg, data_dir=tmp_path / "data")
    assert code == 1
    assert "[FAIL] Invalid timezone" in capsys.readouterr().out


def test_run_doctor_fails_on_invalid_rss_feeds_json(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("timezone: UTC\n", encoding="utf-8")
    monkeypatch.setenv("RSS_FEEDS_JSON", "{not valid json")
    code = run_doctor(config_path=cfg, data_dir=tmp_path / "data")
    assert code == 1
    assert "RSS_FEEDS_JSON is invalid JSON" in capsys.readouterr().out


def test_run_doctor_warns_on_enabled_sources_missing_creds(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "timezone: UTC\nsources:\n  reddit:\n    enabled: true\n  x:\n    enabled: true\n",
        encoding="utf-8",
    )
    for var in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_FEED_URL", "X_BEARER_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    code = run_doctor(config_path=cfg, data_dir=tmp_path / "data")
    out = capsys.readouterr().out
    assert code == 0
    assert "REDDIT_CLIENT_ID" in out
    assert "REDDIT_FEED_URL" in out
    assert "X_BEARER_TOKEN" in out
