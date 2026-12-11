import httpx
import pytest
import respx

from jev_reviewer.config import Settings
from jev_reviewer.jev_client import classify
from jev_reviewer.models import Chunk, FileInfo

URL = "https://openrouter.ai/api/alpha/decisions"


def _chunk() -> Chunk:
    file = FileInfo(path="x.py", rel_path="x.py", language="py", content="x = 1\n", size=6)
    return Chunk(file=file, index=1, total=1, text="x = 1\n")


def _settings(**overrides) -> Settings:
    base = {"api_key": "sk-test", "jev_threshold": 0.5}
    base.update(overrides)
    return Settings(**base)


def _answers(needs_review: float, **categories: float) -> dict:
    answers = {"needs_review": {"type": "noul", "noul": needs_review}}
    for name, value in categories.items():
        answers[name] = {"type": "noul", "noul": value}
    return answers


@respx.mock
async def test_classify_flags_and_parses_categories():
    respx.post(URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "answers": _answers(
                    0.9, security=0.8, performance=0.1, robustness=0.2, architecture=0.3
                ),
                "usage": {"input_tokens": 476, "output_tokens": 0, "cost": 0.00002},
            },
        )
    )
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), _settings())

    assert verdict.needs_review is True
    assert verdict.probability == 0.9
    assert verdict.categories["security"] == 0.8
    assert verdict.cost == pytest.approx(0.00002)
    assert verdict.input_tokens == 476


@respx.mock
async def test_classify_threshold_boundary_not_flagged():
    respx.post(URL).mock(
        return_value=httpx.Response(200, json={"answers": _answers(0.49), "usage": {}})
    )
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), _settings(jev_threshold=0.5))

    assert verdict.needs_review is False


@respx.mock
async def test_classify_fails_open_on_client_error():
    respx.post(URL).mock(return_value=httpx.Response(400, json={"error": {"message": "bad"}}))
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), _settings())

    assert verdict.needs_review is False
    assert verdict.probability == 0.0
    assert verdict.failed is True


@respx.mock
async def test_classify_fails_open_on_non_numeric_noul():
    respx.post(URL).mock(
        return_value=httpx.Response(
            200, json={"answers": {"needs_review": {"type": "noul", "noul": None}}}
        )
    )
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), _settings())

    assert verdict.failed is True
    assert verdict.needs_review is False


@respx.mock
async def test_classify_fails_open_on_non_dict_body():
    respx.post(URL).mock(return_value=httpx.Response(200, json=[1, 2, 3]))
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), _settings())

    assert verdict.failed is True


@respx.mock
async def test_classify_fails_open_on_bad_usage():
    respx.post(URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "answers": _answers(0.9),
                "usage": {"cost": "n/a", "input_tokens": "x"},
            },
        )
    )
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), _settings())

    assert verdict.failed is True


@respx.mock
@pytest.mark.parametrize(
    ("reply", "flagged"),
    [
        ('{"needs_review": false, "security": true}', True),
        ('{"needs_review": false, "security": false}', False),
    ],
)
async def test_local_filter_asks_a_chat_model(reply, flagged):
    url = "http://127.0.0.1:11434/v1"
    route = respx.post(f"{url}/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})
    )
    settings = _settings(api_key="", decisions_url=url, local_jev=True)
    async with httpx.AsyncClient() as client:
        verdict = await classify(client, _chunk(), settings)

    assert route.called
    assert verdict.needs_review is flagged
    assert verdict.categories["security"] == float(flagged)
