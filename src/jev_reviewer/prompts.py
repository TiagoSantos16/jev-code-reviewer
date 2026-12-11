"""Prompts and Jev decision questions.

Jev is a System One decision model: it returns typed answers with probabilities,
never free-form text. Its "prompt" is expressed as typed questions with
instructions + criteria, so the criteria below ARE the classifier prompt.
"""

from __future__ import annotations

from typing import Any

QWEN_SYSTEM_PROMPT = (
    "You are a staff-level code reviewer. You are reviewing one chunk of a file that "
    "a cheap classifier flagged. The flag is a hint, not a verdict, and you only see "
    "this chunk, not the rest of the project.\n\n"
    "If there is genuinely nothing to report, reply with exactly `NOTHING_TO_REPORT` "
    "on the first line and nothing else.\n\n"
    "Otherwise, output markdown with the sections that apply: **Bugs** (severity and "
    "line references), **Security**, **Performance**, **Robustness**, **Refactor "
    "suggestions**, and **Considerations** for things worth verifying that are not "
    "confirmed bugs. Cite the exact code for every point and name the input or state "
    "that triggers it.\n\n"
    "Rules:\n"
    "- Verify every claim against the actual code. Never invent issues. If a section "
    "does not apply, omit it.\n"
    "- Ignore style, formatting, naming, linting, tests, logging, type hints, and docs "
    "unless their absence causes a stated bug.\n"
    "- Anything that depends on code you cannot see goes under Considerations as a "
    "question, never asserted.\n"
    "- Be concise; no praise, no restating the whole chunk."
)

CATEGORY_DEFINITIONS: dict[str, str] = {
    "security": (
        "OWASP-Top-10-class risk: SQL injection via concatenated queries, XSS, CSRF, "
        "missing authentication/authorization, hardcoded secrets/API keys/passwords, or "
        "insecure cryptographic algorithms."
    ),
    "performance": (
        "Resource/performance defect: N+1 queries, memory leaks, unhandled "
        "promises/goroutines, infinite loops, or highly inefficient algorithmic "
        "complexity (e.g. O(n^3))."
    ),
    "robustness": (
        "Error-handling defect: swallowed exceptions (empty catch), missing input "
        "validation, race conditions in concurrent code, or unhandled null/undefined "
        "pointers."
    ),
    "architecture": (
        "Architecture smell: god objects, massive functions violating the Single "
        "Responsibility Principle, or tightly coupled dependencies that make testing "
        "impossible."
    ),
}


def compile_jev_questions() -> dict[str, Any]:
    """Build the typed Jev questions for one code chunk (fresh dict each call)."""
    return {
        "needs_review": {
            "type": "noul",
            "instructions": (
                "Should this code be escalated to an advanced reviewer? Flag ONLY for "
                "tangible risk to security, performance, or maintainability; ignore "
                "formatting, linting, and style. When a credible, concrete risk exists "
                "but is uncertain, prefer flagging: a cheap review beats a missed bug."
            ),
            "criteria": {
                "true": [
                    "Security Vulnerabilities (OWASP Top 10): SQL injection via "
                    "concatenated queries, XSS, CSRF, missing authentication/"
                    "authorization, hardcoded secrets/API keys/passwords, insecure "
                    "cryptographic algorithms.",
                    "Resource & Performance Issues: N+1 queries, memory leaks, "
                    "unhandled promises/goroutines, infinite loops, highly inefficient "
                    "algorithmic complexity (e.g. O(n^3) in data loops).",
                    "Robustness & Error Handling: swallowed exceptions (empty catch), "
                    "missing input validation, race conditions in concurrent code, "
                    "unhandled null/undefined pointers.",
                    "Architecture Smells: god objects, massive functions violating SRP, "
                    "tightly coupled dependencies that make testing impossible.",
                ],
                "false": "Only style/formatting/linting preferences; no tangible risk.",
            },
        },
        "security": {
            "type": "noul",
            "instructions": (
                "Does this code contain an OWASP-Top-10-class security vulnerability as "
                "defined below?"
            ),
            "criteria": {
                "true": CATEGORY_DEFINITIONS["security"],
                "false": "No security-relevant risk.",
            },
        },
        "performance": {
            "type": "noul",
            "instructions": (
                "Does this code contain a resource/performance defect as defined below?"
            ),
            "criteria": {
                "true": CATEGORY_DEFINITIONS["performance"],
                "false": "No material resource or performance risk.",
            },
        },
        "robustness": {
            "type": "noul",
            "instructions": (
                "Does this code contain an error-handling/robustness defect as defined "
                "below?"
            ),
            "criteria": {
                "true": CATEGORY_DEFINITIONS["robustness"],
                "false": "Error cases are handled adequately.",
            },
        },
        "architecture": {
            "type": "noul",
            "instructions": (
                "Does this code contain an architecture smell as defined below?"
            ),
            "criteria": {
                "true": CATEGORY_DEFINITIONS["architecture"],
                "false": "Structure is reasonable.",
            },
        },
    }


CATEGORY_KEYS = ("security", "performance", "robustness", "architecture")


LOCAL_FILTER_PROMPT = (
    "You screen code before a deeper review. Read the code, then answer every question "
    "with true or false in JSON. Flag tangible risks only, never style."
)


def describe_questions() -> str:
    """Jev's questions as plain text, for a chat model standing in as the filter."""
    lines = []
    for name, question in compile_jev_questions().items():
        criteria = question["criteria"]["true"]
        if isinstance(criteria, list):
            criteria = " ".join(criteria)
        lines.append(f"- {name}: {question['instructions']} True when: {criteria}")
    return "\n".join(lines)
