import json

from jev_reviewer.models import Chunk, FileInfo, ReviewResult, ScanReport
from jev_reviewer.sarif import findings, write_sarif

REVIEW = """**Bugs**
- `L12`: `eval(data)` runs whatever the request sends.
  - Use `ast.literal_eval` instead.

**Considerations**
- L40-L44 the retry loop never backs off.
- The timeout might be too short.
  - Its note is skipped too.

```python
- L99 inside a code block is not a finding
```
"""


def _review(markdown: str = REVIEW) -> ReviewResult:
    file = FileInfo(path="app/a.py", rel_path="app/a.py", language="py", content="", size=0)
    chunk = Chunk(file=file, index=1, total=1, text="", start_line=5)
    return ReviewResult("app/a.py", chunk, {}, markdown)


def test_findings_keep_sections_lines_and_notes_but_skip_points_without_a_line():
    assert findings(_review()) == [
        (
            "bugs",
            12,
            12,
            "`eval(data)` runs whatever the request sends. Use `ast.literal_eval` instead.",
        ),
        ("considerations", 40, 44, "the retry loop never backs off."),
    ]


def test_write_sarif(tmp_path):
    skipped = ReviewResult("b.py", _review().chunk, {}, "", reportable=False)
    report = ScanReport(root=".", reviews=[_review(), skipped])
    out = tmp_path / "out.sarif"

    assert write_sarif(report, str(out)) == 2
    log = json.loads(out.read_text(encoding="utf-8"))
    first = log["runs"][0]["results"][0]
    assert first["ruleId"] == "bugs"
    assert first["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "app/a.py"
    assert first["locations"][0]["physicalLocation"]["region"] == {"startLine": 12, "endLine": 12}


def test_repeated_findings_on_the_same_line_are_merged():
    review = _review("**Bugs**\n- L42 SQL injection\n\n**Security**\n- L42 SQL injection again\n")

    assert findings(review) == [("bugs", 42, 42, "SQL injection")]


def test_headings_written_as_bullets_still_set_the_section():
    review = _review("- **Security**\n  - L261 SQL built from the search term\n")

    assert findings(review) == [("security", 261, 261, "SQL built from the search term")]
