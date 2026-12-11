from jev_reviewer import config, credentials


def _isolate(monkeypatch):
    monkeypatch.delenv("JEV_REVIEWER_API_KEY", raising=False)
    monkeypatch.setattr(credentials, "load_api_key", lambda: None)
    monkeypatch.setattr(config, "find_dotenv", lambda *a, **k: "")


def test_global_config_wins_over_env(monkeypatch):
    _isolate(monkeypatch)
    monkeypatch.setattr(credentials, "load_api_key", lambda: "from-file")
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "from-env")
    assert config.load_settings().api_key == "from-file"


def test_env_used_when_no_file(monkeypatch):
    _isolate(monkeypatch)
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "from-env")
    assert config.load_settings().api_key == "from-env"


def test_dotenv_fallback_used_when_no_file_or_env(monkeypatch):
    _isolate(monkeypatch)
    monkeypatch.setattr(config, "find_dotenv", lambda *a, **k: "dummy.env")
    monkeypatch.setattr(
        config,
        "load_dotenv",
        lambda path: monkeypatch.setenv("JEV_REVIEWER_API_KEY", "from-dotenv"),
    )
    assert config.load_settings().api_key == "from-dotenv"


def test_no_key_returns_empty(monkeypatch):
    _isolate(monkeypatch)
    assert config.load_settings().api_key == ""


def test_local_swaps_defaults(monkeypatch):
    _isolate(monkeypatch)
    settings = config.load_settings(local_jev=True, local_reviewer=True)
    assert settings.decisions_url == config.LOCAL_URL
    assert settings.reviewer_url == config.LOCAL_URL
    assert settings.chunk_chars == config.LOCAL_CHUNK_CHARS
    assert settings.reviewer_model == config.LOCAL_REVIEWER_MODEL
    assert not settings.needs_key


def test_local_jev_still_needs_key(monkeypatch):
    _isolate(monkeypatch)
    settings = config.load_settings(local_jev=True)
    assert settings.jev_model == config.LOCAL_JEV_MODEL
    assert settings.reviewer_url == config.DEFAULT_OPENROUTER_BASE_URL
    assert settings.needs_key


def test_env_model_wins_over_local_default(monkeypatch):
    _isolate(monkeypatch)
    monkeypatch.setenv("JEV_LOCAL", "1")
    monkeypatch.setenv("JEV_MODEL", "llama3.2:3b")
    settings = config.load_settings()
    assert settings.local_jev
    assert settings.jev_model == "llama3.2:3b"
