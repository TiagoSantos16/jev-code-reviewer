"""SARIF output, so code scanning can show findings on the lines they point to."""

from __future__ import annotations

import json
import os
import re

from . import __version__
from .models import ReviewResult, ScanReport

RULES = {
    "bugs": ("Bug", "warning"),
    "security": ("Security issue", "error"),
    "performance": ("Performance issue", "warning"),
    "robustness": ("Robustness issue", "warning"),
    "refactor": ("Refactor suggestion", "note"),
    "considerations": ("Worth checking", "note"),
}

LINE_REF = re.compile(r"`?\bL(\d+)(?:\s*-\s*L?(\d+))?`?")
BULLET = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+(.*)")


def _section(line: str) -> str | None:
    words = re.sub(r"[#*_:`]", " ", line).lower().split()
    if not words or len(words) > 3:
        return None
    return words[0] if words[0] in RULES else None


def findings(result: ReviewResult) -> list[tuple[str, int, int, str]]:
    """Pull (rule, start line, end line, message) out of a review's markdown bullets."""
    found = []
    rule = "considerations"
    in_code = False
    attach = False
    for line in result.markdown.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        bullet = BULLET.match(line)
        ref = LINE_REF.search(line)
        # Indented lines without their own line number belong to the point above
        if attach and line[:1].isspace() and not ref and line.strip():
            last = found[-1]
            found[-1] = (*last[:3], f"{last[3]} {line.strip(' -*').replace('**', '')}")
            continue
        if not bullet:
            rule = _section(line) or rule
            continue
        text = bullet.group(1)
        ref = LINE_REF.search(text)
        # A point with no line would land on line 1, which helps nobody on a pull request
        attach = bool(ref)
        if not ref:
            # Some answers write the section heading itself as a bullet
            rule = _section(text) or rule
            continue
        start = int(ref.group(1))
        end = int(ref.group(2) or start)
        text = (text[: ref.start()] + text[ref.end() :]).strip(" *:-")
        message = text.replace("**", "").strip()
        if message:
            found.append((rule, max(start, 1), max(end, start, 1), message))
    # The same problem often repeats across sections, so keep its first mention
    unique: dict[tuple[int, int], tuple[str, int, int, str]] = {}
    for finding in found:
        unique.setdefault(finding[1:3], finding)
    return list(unique.values())


def write_sarif(report: ScanReport, path: str) -> int:
    """Write the reviews as a SARIF log and return how many results it holds."""
    results = []
    for review in report.reviews:
        if not review.reportable:
            continue
        uri = os.path.relpath(os.path.join(report.root, review.rel_path)).replace(os.sep, "/")
        for rule, start, end, message in findings(review):
            results.append(
                {
                    "ruleId": rule,
                    "level": RULES[rule][1],
                    "message": {"text": message},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": uri},
                                "region": {"startLine": start, "endLine": end},
                            }
                        }
                    ],
                }
            )

    log = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "jev-review",
                        "version": __version__,
                        "informationUri": "https://github.com/TiagoSantos16/jev-code-reviewer",
                        "rules": [
                            {"id": rule, "shortDescription": {"text": name}}
                            for rule, (name, _) in RULES.items()
                        ],
                    }
                },
                "results": results,
            }
        ],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(log, handle, indent=2)
    return len(results)
