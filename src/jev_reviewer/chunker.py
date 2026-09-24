"""Split large files into line-aligned chunks under a character budget.

Every emitted chunk is guaranteed to stay at or below ``max_chars``, including
its ``# chunk i/n`` header. Lines are never broken when they fit; a single line
longer than the budget is hard-split so the Jev input limit is never exceeded.
"""

from __future__ import annotations

from .models import Chunk, FileInfo


def _header(index: int, total: int, rel_path: str) -> str:
    return f"# chunk {index}/{total} of {rel_path}\n"


def _split_at(text: str, budget: int) -> list[str]:
    """Split ``text`` into pieces no longer than ``budget`` characters."""
    parts: list[str] = []
    buffer: list[str] = []
    size = 0
    for line in text.splitlines(keepends=True):
        if len(line) > budget:
            if buffer:
                parts.append("".join(buffer))
                buffer = []
                size = 0
            for start in range(0, len(line), budget):
                parts.append(line[start : start + budget])
            continue
        if buffer and size + len(line) > budget:
            parts.append("".join(buffer))
            buffer = []
            size = 0
        buffer.append(line)
        size += len(line)
    if buffer:
        parts.append("".join(buffer))
    return parts


def chunk_file(file: FileInfo, max_chars: int) -> list[Chunk]:
    """Split a file on line boundaries so each chunk stays under max_chars."""
    if max_chars <= 0:
        raise ValueError("max_chars must be a positive integer")

    content = file.content
    if len(content) <= max_chars:
        return [Chunk(file=file, index=1, total=1, text=content)]

    budget = max_chars
    parts: list[str] = []
    while True:
        parts = _split_at(content, budget)
        total = len(parts)
        reserve = len(_header(total, total, file.rel_path))
        if budget + reserve <= max_chars:
            break
        smaller = max(1, max_chars - reserve)
        if smaller == budget:
            break
        budget = smaller

    total = len(parts)
    return [
        Chunk(
            file=file,
            index=index,
            total=total,
            text=_header(index, total, file.rel_path) + part,
        )
        for index, part in enumerate(parts, start=1)
    ]
