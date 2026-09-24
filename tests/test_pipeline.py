from jev_reviewer import pipeline
from jev_reviewer.config import Settings
from jev_reviewer.models import JevVerdict


async def test_filter_pass_escalates_failed_verdicts(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")

    async def fake_classify_all(chunks, settings):
        return [
            JevVerdict(
                rel_path=chunk.file.rel_path,
                chunk=chunk,
                needs_review=False,
                probability=0.0,
                failed=True,
            )
            for chunk in chunks
        ]

    monkeypatch.setattr(pipeline, "_classify_all", fake_classify_all)

    report = await pipeline.filter_pass(Settings(api_key="sk-test"), str(tmp_path))

    assert report.jev_failures == 1
    assert report.chunks_flagged == 1
    assert report.verdicts[0].needs_review is True


async def test_filter_pass_keeps_low_risk_verdicts_unflagged(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")

    async def fake_classify_all(chunks, settings):
        return [
            JevVerdict(
                rel_path=chunk.file.rel_path,
                chunk=chunk,
                needs_review=False,
                probability=0.1,
            )
            for chunk in chunks
        ]

    monkeypatch.setattr(pipeline, "_classify_all", fake_classify_all)

    report = await pipeline.filter_pass(Settings(api_key="sk-test"), str(tmp_path))

    assert report.chunks_flagged == 0
    assert report.verdicts[0].needs_review is False
