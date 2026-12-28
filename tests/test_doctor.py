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
