from jev_reviewer import credentials


def test_save_load_clear_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(credentials, "config_file", lambda: tmp_path / "config.json")

    assert credentials.load_api_key() is None

    path = credentials.save_api_key("sk-123")
    assert path.exists()
    assert credentials.load_api_key() == "sk-123"

    assert credentials.clear_api_key() is True
    assert credentials.load_api_key() is None
    assert credentials.clear_api_key() is False


def test_load_ignores_malformed_file(monkeypatch, tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{ not json", encoding="utf-8")
    monkeypatch.setattr(credentials, "config_file", lambda: config)
    assert credentials.load_api_key() is None
