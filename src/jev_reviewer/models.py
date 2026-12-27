"""Dataclasses shared across ingestion, pipeline, and reporting."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FileInfo:
    path: str
    rel_path: str
    language: str
    content: str
    size: int


@dataclass
class Chunk:
    file: FileInfo
    index: int
    total: int
    text: str
    start_line: int = 1

    @property
    def part(self) -> str:
        return f"{self.index}/{self.total}"

    @property
    def body(self) -> str:
        """The chunk text without its ``# chunk i/n`` header."""
        if self.text.startswith(f"# chunk {self.part} of "):
            return self.text.split("\n", 1)[1]
        return self.text


@dataclass
class JevVerdict:
    rel_path: str
    chunk: Chunk
    needs_review: bool
    probability: float
    categories: dict[str, float] = field(default_factory=dict)
    hints: list[str] = field(default_factory=list)
    cost: float = 0.0
    input_tokens: int = 0
    failed: bool = False


@dataclass
class ReviewResult:
    rel_path: str
    chunk: Chunk
    categories: dict[str, float]
    markdown: str
    reportable: bool = True


@dataclass
class ScanReport:
    root: str
    local_filter: bool = False
    files_scanned: int = 0
    chunks_scanned: int = 0
    files_flagged: int = 0
    chunks_flagged: int = 0
    skipped: list[str] = field(default_factory=list)
    verdicts: list[JevVerdict] = field(default_factory=list)
    jev_failures: int = 0
    failed_files: list[str] = field(default_factory=list)
    reviews: list[ReviewResult] = field(default_factory=list)
    jev_cost: float = 0.0
    jev_input_tokens: int = 0
    jev_seconds: float = 0.0
    review_seconds: float = 0.0
    reviewer_input_tokens: int = 0
    reviewer_output_tokens: int = 0
    reviewer_cost: float = 0.0
    reviewer_cost_known: bool = False

    @property
    def total_seconds(self) -> float:
        return self.jev_seconds + self.review_seconds

    @property
    def tokens_saved(self) -> int:
        """Rough token estimate for chunks never sent to the reviewer."""
        flagged = {(v.rel_path, v.chunk.index) for v in self.verdicts if v.needs_review}
        total = 0
        for verdict in self.verdicts:
            if (verdict.rel_path, verdict.chunk.index) not in flagged:
                total += len(verdict.chunk.text) // 4
        return total
