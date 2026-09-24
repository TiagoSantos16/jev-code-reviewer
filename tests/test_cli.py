import io

import httpx
from rich.console import Console

from jev_reviewer import cli, credentials
from jev_reviewer.cli import build_parser, default_report_path


def test_default_report_path_under_dated_folder():
    path = default_report_path().replace("\\", "/")
    assert path.startswith("jev-review/review_report_")
    assert path.endswith(".md")


def test_parser_defaults():
    args = build_parser().parse_args([])
    assert args.path == "."
    assert args.filter_only is False
    assert args.jev_model is None
    assert args.reviewer_model is None


def test_parser_accepts_model_and_filter_flags():
    args = build_parser().parse_args(
        [
            "src",
            "--filter-only",
            "--reviewer-model",
            "qwen/qwen3-coder",
            "--jev-model",
            "typesafe/jev-1.13",
        ]
    )
    assert args.path == "src"
    assert args.filter_only is True
    assert args.reviewer_model == "qwen/qwen3-coder"
    assert args.jev_model == "typesafe/jev-1.13"


def _console() -> Console:
    return Console(file=io.StringIO())


def test_auth_saves_validated_key(monkeypatch, tmp_path):
    monkeypatch.setattr(credentials, "config_file", lambda: tmp_path / "config.json")
    monkeypatch.setattr(cli.httpx, "get", lambda *a, **k: httpx.Response(200))
    assert cli.auth_command(["sk-good"], _console()) == 0
    assert credentials.load_api_key() == "sk-good"


def test_auth_rejects_invalid_key(monkeypatch, tmp_path):
    monkeypatch.setattr(credentials, "config_file", lambda: tmp_path / "config.json")
    monkeypatch.setattr(cli.httpx, "get", lambda *a, **k: httpx.Response(401))
    assert cli.auth_command(["sk-bad"], _console()) == 2
    assert credentials.load_api_key() is None


def test_auth_clear(monkeypatch, tmp_path):
    monkeypatch.setattr(credentials, "config_file", lambda: tmp_path / "config.json")
    credentials.save_api_key("sk-good")
    assert cli.auth_command(["--clear"], _console()) == 0
    assert credentials.load_api_key() is None


def test_auth_requires_argument():
    assert cli.auth_command([], _console()) == 2
