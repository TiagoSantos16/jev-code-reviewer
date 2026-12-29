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


def _fake_report(reportable: bool):
    from jev_reviewer.models import Chunk, FileInfo, ReviewResult, ScanReport

    file = FileInfo(path="a.py", rel_path="a.py", language="py", content="x", size=1)
    chunk = Chunk(file=file, index=1, total=1, text="x")
    report = ScanReport(root=".", files_scanned=1)
    report.reviews.append(
        ReviewResult(
            rel_path="a.py", chunk=chunk, categories={}, markdown="bug", reportable=reportable
        )
    )

    async def fake_filter(*args, **kwargs):
        return report

    return fake_filter


def test_fail_on_findings_exit_code(monkeypatch, tmp_path):
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "filter_pass", _fake_report(reportable=True))
    assert cli.main([str(tmp_path), "--no-report", "--fail-on-findings"]) == 1
    assert cli.main([str(tmp_path), "--no-report"]) == 0

    monkeypatch.setattr(cli, "filter_pass", _fake_report(reportable=False))
    assert cli.main([str(tmp_path), "--no-report", "--fail-on-findings"]) == 0


def test_sarif_flag_writes_file(monkeypatch, tmp_path):
    monkeypatch.setenv("JEV_REVIEWER_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "filter_pass", _fake_report(reportable=True))
    out = tmp_path / "out.sarif"

    assert cli.main([str(tmp_path), "--no-report", "--sarif", str(out)]) == 0
    assert '"version": "2.1.0"' in out.read_text(encoding="utf-8")
