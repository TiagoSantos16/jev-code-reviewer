from types import SimpleNamespace

from jev_reviewer.chunker import numbered
from jev_reviewer.models import Chunk, FileInfo, JevVerdict
from jev_reviewer.reviewer_client import _usage_counts, _user_message, parse_review


def _chunk() -> Chunk:
    file = FileInfo(path="a.py", rel_path="a.py", language="py", content="x = 1\n", size=6)
    return Chunk(file=file, index=1, total=1, text="x = 1\n")


def test_usage_reads_cost_from_extra():
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, model_extra={"cost": 0.0012})
    assert _usage_counts(usage) == (10, 5, 0.0012)


def test_usage_without_cost_returns_none():
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
    assert _usage_counts(usage) == (10, 5, None)


def test_usage_none():
    assert _usage_counts(None) == (0, 0, None)


def test_user_message_includes_classifier_context():
    verdict = JevVerdict(
        rel_path="a.py",
        chunk=_chunk(),
        needs_review=True,
        probability=0.72,
        categories={
            "security": 0.15,
            "performance": 0.15,
            "robustness": 0.55,
            "architecture": 0.23,
        },
    )

    message = _user_message(verdict)

    assert "needs_review: 0.72" in message
    assert "robustness: 0.55" in message
    assert "weak hints, not findings" in message
    assert "Error-handling defect" in message
    assert "x = 1" in message


def test_parse_review_nothing_to_report():
    assert parse_review("NOTHING_TO_REPORT") == (False, "")
    assert parse_review("`NOTHING_TO_REPORT`\n") == (False, "")


def test_parse_review_findings_body_kept():
    reportable, body = parse_review("FINDINGS\n- a.py:1 - bug")
    assert reportable is True
    assert body == "- a.py:1 - bug"


def test_parse_review_considerations_kept():
    reportable, body = parse_review("CONSIDERATIONS\n- verify the timeout")
    assert reportable is True
    assert body == "- verify the timeout"


def test_parse_review_unknown_shows_full_text():
    assert parse_review("Some prose\nmore") == (True, "Some prose\nmore")


def test_reviewer_sees_file_line_numbers():
    file = FileInfo(path="a.py", rel_path="a.py", language="py", content="", size=0)
    chunk = Chunk(
        file=file, index=2, total=2, text="# chunk 2/2 of a.py\nx = 1\ny = 2\n", start_line=9
    )

    assert numbered(chunk) == " 9 | x = 1\n10 | y = 2"


def test_parse_review_drops_an_unclosed_markdown_fence():
    assert parse_review("```markdown\nFINDINGS\n- L3 bug") == (True, "- L3 bug")
    assert parse_review("```md\nNOTHING_TO_REPORT\n```") == (False, "")


def test_user_message_passes_the_filter_hints():
    verdict = JevVerdict(
        rel_path="a.py",
        chunk=_chunk(),
        needs_review=True,
        probability=1.0,
        hints=["L1 security: md5 for passwords"],
    )

    assert "- L1 security: md5 for passwords" in _user_message(verdict)
