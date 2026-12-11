import httpx
import pytest
import respx

from jev_reviewer import local

OLLAMA = "http://127.0.0.1:11434"
URL = f"{OLLAMA}/v1"
MODEL = "qwen2.5-coder:7b"


@respx.mock
def test_model_pulled_once():
    respx.get(f"{OLLAMA}/api/tags").mock(
        return_value=httpx.Response(200, json={"models": [{"name": "llama3:latest"}]})
    )
    pull = respx.post(f"{OLLAMA}/api/pull").mock(return_value=httpx.Response(200))
    local.pull_model(URL, MODEL)
    assert pull.called


@respx.mock
def test_model_already_there():
    respx.get(f"{OLLAMA}/api/tags").mock(
        return_value=httpx.Response(200, json={"models": [{"name": MODEL}]})
    )
    pull = respx.post(f"{OLLAMA}/api/pull")
    local.pull_model(URL, MODEL)
    assert not pull.called


@respx.mock
def test_other_servers_are_left_alone():
    respx.get("http://127.0.0.1:1234/api/tags").mock(return_value=httpx.Response(404))
    local.pull_model("http://127.0.0.1:1234/v1", MODEL)


@respx.mock
def test_ollama_not_running():
    respx.get(f"{OLLAMA}/api/tags").mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(local.LocalSetupError, match="ollama.com"):
        local.pull_model(URL, MODEL)
