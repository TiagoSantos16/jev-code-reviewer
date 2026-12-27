import pytest

from jev_reviewer.chunker import chunk_file
from jev_reviewer.models import FileInfo


def _file(content: str) -> FileInfo:
    return FileInfo(path="x.py", rel_path="x.py", language="py", content=content, size=len(content))


def test_small_file_is_single_chunk():
    chunks = chunk_file(_file("a = 1\nb = 2\n"), max_chars=1000)
    assert len(chunks) == 1
    assert chunks[0].part == "1/1"
    assert chunks[0].text == "a = 1\nb = 2\n"


def test_large_file_splits_on_line_boundaries():
    content = "".join(f"line {i}\n" for i in range(100))
    chunks = chunk_file(_file(content), max_chars=60)

    assert len(chunks) > 1
    assert chunks[0].part == f"1/{len(chunks)}"
    for chunk in chunks:
        assert chunk.text.startswith(f"# chunk {chunk.index}/{chunk.total} of x.py")
    rebuilt = "".join(chunk.text.split("\n", 1)[1] for chunk in chunks)
    assert rebuilt == content


def test_every_chunk_respects_max_chars_including_header():
    content = "".join(f"line {i}\n" for i in range(500))
    max_chars = 80
    chunks = chunk_file(_file(content), max_chars=max_chars)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= max_chars for chunk in chunks)


def test_single_oversized_line_is_hard_split():
    content = "x" * 1000
    max_chars = 100
    chunks = chunk_file(_file(content), max_chars=max_chars)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= max_chars for chunk in chunks)
    joined = "".join(chunk.text.split("\n", 1)[1] for chunk in chunks)
    assert joined.startswith("x")


def test_max_chars_must_be_positive():
    with pytest.raises(ValueError):
        chunk_file(_file("x = 1\n"), max_chars=0)


def test_chunks_know_their_first_line():
    content = "".join(f"line {i}\n" for i in range(1, 101))
    chunks = chunk_file(_file(content), max_chars=80)

    for chunk in chunks:
        first = chunk.body.splitlines()[0]
        assert first == f"line {chunk.start_line}"
