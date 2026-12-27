from jev_reviewer.models import Chunk, FileInfo, JevVerdict, ReviewResult, ScanReport
from jev_reviewer.report import write_markdown


def _chunk(index: int) -> Chunk:
    file = FileInfo(path="a.py", rel_path="a.py", language="py", content="x=1\n", size=4)
    return Chunk(file=file, index=index, total=2, text="x=1\n")


def test_write_markdown_contains_summary_and_flagged(tmp_path):
    report = ScanReport(root=".", files_scanned=3, chunks_scanned=4)
    report.verdicts = [
        JevVerdict(
            "a.py", _chunk(1), needs_review=True, probability=0.9, categories={"security": 0.9}
        ),
        JevVerdict("b.py", _chunk(2), needs_review=False, probability=0.1),
    ]
    report.files_flagged = 1
    report.chunks_flagged = 1
    report.reviews = [
        ReviewResult("a.py", _chunk(1), {"security": 0.9}, "## Bugs\n- one")
    ]

    out = tmp_path / "review_report.md"
    write_markdown(report, str(out))
    text = out.read_text(encoding="utf-8")

    assert "Files flagged by Jev: 1" in text
    assert "- a.py" in text
    assert "## Reviews" in text
    assert "- one" in text


def test_tokens_saved_counts_unflagged_chunks():
    report = ScanReport(root=".")
    report.verdicts = [
        JevVerdict("a.py", _chunk(1), needs_review=True, probability=0.9),
        JevVerdict("b.py", _chunk(2), needs_review=False, probability=0.1),
    ]
    assert report.tokens_saved == len("x=1\n") // 4


def test_filter_only_markdown_lists_flagged_without_reviews(tmp_path):
    report = ScanReport(root=".", files_scanned=1, files_flagged=1, chunks_flagged=1)
    report.verdicts = [
        JevVerdict(
            "a.py", _chunk(1), needs_review=True, probability=0.9, categories={"security": 0.9}
        )
    ]

    out = tmp_path / "review_report.md"
    write_markdown(report, str(out))
    text = out.read_text(encoding="utf-8")

    assert "- a.py" in text
    assert "Filter-only run" in text


def test_markdown_does_not_surface_jev_failures(tmp_path):
    report = ScanReport(root=".", files_scanned=1, files_flagged=1, chunks_flagged=1)
    report.jev_failures = 1
    report.failed_files = ["a.py"]
    report.verdicts = [
        JevVerdict(
            "a.py", _chunk(1), needs_review=True, probability=0.0, failed=True
        )
    ]
    report.reviews = [ReviewResult("a.py", _chunk(1), {}, "No issues found.")]

    out = tmp_path / "review_report.md"
    write_markdown(report, str(out))
    text = out.read_text(encoding="utf-8")

    assert "Jev failures" not in text
    assert "- a.py" in text


def test_non_reportable_review_is_omitted(tmp_path):
    report = ScanReport(root=".", files_scanned=1, files_flagged=1, chunks_flagged=1)
    report.verdicts = [JevVerdict("a.py", _chunk(1), needs_review=True, probability=0.9)]
    report.reviews = [ReviewResult("a.py", _chunk(1), {}, "", reportable=False)]

    out = tmp_path / "review_report.md"
    write_markdown(report, str(out))
    text = out.read_text(encoding="utf-8")

    assert "### a.py" not in text
    assert "nothing to add" in text


def test_reportable_considerations_are_shown(tmp_path):
    report = ScanReport(root=".", files_scanned=1, files_flagged=1, chunks_flagged=1)
    report.verdicts = [JevVerdict("a.py", _chunk(1), needs_review=True, probability=0.9)]
    report.reviews = [
        ReviewResult("a.py", _chunk(1), {}, "- verify the timeout", reportable=True)
    ]

    out = tmp_path / "review_report.md"
    write_markdown(report, str(out))
    text = out.read_text(encoding="utf-8")

    assert "### a.py" in text
    assert "verify the timeout" in text



def test_local_runs_do_not_mention_jev(tmp_path):
    report = ScanReport(root=".", files_scanned=1, local_filter=True)

    out = tmp_path / "report.md"
    write_markdown(report, str(out))
    text = out.read_text(encoding="utf-8")

    assert "Files flagged by the local filter: 0" in text
    assert "Jev" not in text
