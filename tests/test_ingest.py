import os

from jev_reviewer.ingest import discover


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def test_discover_filters_junk_gitignore_binary_and_extensions(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "src", "app.py"), "print('hi')\n")
    _write(os.path.join(root, "src", "notes.txt"), "not scanned\n")
    _write(os.path.join(root, "ignored.py"), "x = 1\n")
    _write(os.path.join(root, ".gitignore"), "ignored.py\n")
    with open(os.path.join(root, "blob.py"), "wb") as handle:
        handle.write(b"\x00\x01\x02")
    _write(os.path.join(root, "node_modules", "dep", "index.js"), "module.exports = {};\n")

    files, skipped = discover(root)
    rels = {f.rel_path for f in files}

    assert rels == {"src/app.py"}
    assert any("blob.py" in item for item in skipped)


def test_discover_skips_lockfiles_and_minified_by_default(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "package-lock.json"), "{}\n")
    _write(os.path.join(root, "app.min.js"), "var a=1;\n")
    _write(os.path.join(root, "real.js"), "const a = 1;\n")

    files, _ = discover(root)
    assert {f.rel_path for f in files} == {"real.js"}


def test_discover_respects_include_and_exclude(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "a.py"), "a = 1\n")
    _write(os.path.join(root, "b.js"), "b = 2\n")

    files, _ = discover(root, include=["*.py"])
    assert {f.rel_path for f in files} == {"a.py"}

    files, _ = discover(root, exclude=["a.py"])
    assert {f.rel_path for f in files} == {"b.js"}
