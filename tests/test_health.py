import io

import httpx
import respx
from rich.console import Console

from jev_reviewer import credentials
from jev_reviewer.cli import health_check
from jev_reviewer.config import load_settings

KEY_URL = "https://openrouter.ai/api/v1/key"


def _console() -> Console:
    return Console(file=io.StringIO())


def test_health_missing_key(monkeypatch):
    monkeypatch.delenv("JEV_REVIEWER_API_KEY", raising=False)
    monkeypatch.setattr(credentials, "load_api_key", lambda: None)
    monkeypatch.setattr("jev_reviewer.config.find_dotenv", lambda *a, **k: "")
    assert health_check(_console()) == 2


@respx.mock
def test_health_ok(monkeypatch):
    monkeypatch.setattr(credentials, "load_api_key", lambda: None)
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "sk-test")
    respx.get(KEY_URL).mock(return_value=httpx.Response(200, json={"data": []}))
    assert health_check(_console()) == 0


@respx.mock
def test_health_invalid_key(monkeypatch):
    monkeypatch.setattr(credentials, "load_api_key", lambda: None)
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "sk-bad")
    respx.get(KEY_URL).mock(return_value=httpx.Response(401, json={"error": {}}))
    assert health_check(_console()) == 2


@respx.mock
def test_health_unreachable(monkeypatch):
    monkeypatch.setattr(credentials, "load_api_key", lambda: None)
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "sk-test")
    respx.get(KEY_URL).mock(side_effect=httpx.ConnectError("boom"))
    assert health_check(_console()) == 2


def _local(monkeypatch):
    monkeypatch.setattr(credentials, "load_api_key", lambda: None)
    monkeypatch.delenv("JEV_REVIEWER_API_KEY", raising=False)
    monkeypatch.setattr("jev_reviewer.config.find_dotenv", lambda *a, **k: "")
    return load_settings(local_jev=True, local_reviewer=True)


@respx.mock
def test_health_local_ok_without_key(monkeypatch):
    settings = _local(monkeypatch)
    respx.get("http://127.0.0.1:11434/v1/models").mock(return_value=httpx.Response(200))
    assert health_check(_console(), settings) == 0


@respx.mock
def test_health_local_server_down(monkeypatch):
    settings = _local(monkeypatch)
    respx.get("http://127.0.0.1:11434/v1/models").mock(side_effect=httpx.ConnectError("down"))
    assert health_check(_console(), settings) == 2
