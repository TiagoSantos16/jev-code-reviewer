"""Split large files into line-aligned chunks under a character budget.

Every emitted chunk is guaranteed to stay at or below ``max_chars``, including
its ``# chunk i/n`` header. Lines are never broken when they fit; a single line
longer than the budget is hard-split so the Jev input limit is never exceeded.
"""

from __future__ import annotations

from .models import Chunk, FileInfo


def _header(index: int, total: int, rel_path: str) -> str:
    return f"# chunk {index}/{total} of {rel_path}\n"


def _split_at(text: str, budget: int) -> list[tuple[str, int]]:
    """Split ``text`` into (piece, first line number) pairs under ``budget`` characters."""
    parts: list[tuple[str, int]] = []
    buffer: list[str] = []
    size = 0
    start_line = 1
    for number, line in enumerate(text.splitlines(keepends=True), start=1):
        if len(line) > budget:
            if buffer:
                parts.append(("".join(buffer), start_line))
                buffer = []
                size = 0
            for start in range(0, len(line), budget):
                parts.append((line[start : start + budget], number))
            continue
        if buffer and size + len(line) > budget:
            parts.append(("".join(buffer), start_line))
            buffer = []
            size = 0
        if not buffer:
            start_line = number
        buffer.append(line)
        size += len(line)
    if buffer:
        parts.append(("".join(buffer), start_line))
    return parts


def chunk_file(file: FileInfo, max_chars: int) -> list[Chunk]:
    """Split a file on line boundaries so each chunk stays under max_chars."""
    if max_chars <= 0:
        raise ValueError("max_chars must be a positive integer")

    content = file.content
    if len(content) <= max_chars:
        return [Chunk(file=file, index=1, total=1, text=content)]

    budget = max_chars
    parts: list[tuple[str, int]] = []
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
            start_line=start_line,
        )
        for index, (part, start_line) in enumerate(parts, start=1)
    ]


def numbered(chunk: Chunk) -> str:
    """Prefix each line with its line number in the file, so the reviewer can cite it."""
    lines = chunk.body.splitlines()
    width = len(str(chunk.start_line + len(lines)))
    return "\n".join(
        f"{number:>{width}} | {line}"
        for number, line in enumerate(lines, start=chunk.start_line)
    )
