import os
import subprocess

import pytest

from jev_reviewer.ingest import changed_files, discover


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


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def test_changed_files_since_ref(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "old.py").write_text("x = 1\n")
    (tmp_path / "gone.py").write_text("y = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base")
    (tmp_path / "old.py").write_text("x = 2\n")
    (tmp_path / "gone.py").unlink()
    (tmp_path / "new.py").write_text("z = 1\n")

    changed = changed_files(str(tmp_path), "HEAD")
    files, _ = discover(str(tmp_path), only=changed)

    assert changed == {"old.py", "new.py"}
    assert [f.rel_path for f in files] == ["new.py", "old.py"]


def test_changed_files_bad_ref(tmp_path):
    _git(tmp_path, "init", "-q")
    with pytest.raises(ValueError):
        changed_files(str(tmp_path), "nope")


def test_discover_scans_templates_and_skips_bundled_libraries(tmp_path):
    root = str(tmp_path)
    _write(os.path.join(root, "templates", "page.jinja2"), "{{ name|safe }}\n")
    _write(
        os.path.join(root, "static", "materialize.js"),
        "/*!\n * Materialize v1.0.0 (http://materializecss.com)\n */\nvar M = {};\n",
    )
    _write(os.path.join(root, "static", "app.js"), "/*! keep me */\nconst a = 1;\n")
    _write(os.path.join(root, "static", "loader.js"), "var a=1;" * 100 + "\n")

    files, skipped = discover(root)

    assert {f.rel_path for f in files} == {"static/app.js", "templates/page.jinja2"}
    assert "static/materialize.js (bundled library)" in skipped
    assert "static/loader.js (bundled library)" in skipped
