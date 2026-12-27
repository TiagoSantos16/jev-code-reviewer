"""Recursively discover code files, honoring .gitignore and skipping junk."""

from __future__ import annotations

import os
import re
import subprocess
from fnmatch import fnmatch

import pathspec

from .models import FileInfo

JUNK_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "venv",
    ".venv",
    "env",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    ".turbo",
    ".cache",
    ".parcel-cache",
    ".svelte-kit",
    ".nx",
    ".idea",
    ".vscode",
    "target",
    "vendor",
    "coverage",
    "htmlcov",
    "out",
    "bower_components",
}

DEFAULT_EXCLUDES = [
    "*package-lock.json",
    "*yarn.lock",
    "*pnpm-lock.yaml",
    "*Cargo.lock",
    "*poetry.lock",
    "*composer.lock",
    "*Gemfile.lock",
    "*go.sum",
    "*.min.js",
    "*.min.css",
    "*.map",
]

EXTENSIONS = {
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte",
    ".java", ".kt", ".kts", ".scala", ".go", ".rs", ".rb", ".php", ".cs", ".swift",
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hxx", ".m", ".mm",
    ".sql", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".pl", ".lua", ".r",
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".jinja", ".jinja2", ".j2", ".twig", ".erb", ".ejs", ".hbs", ".njk", ".liquid",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".tf", ".proto", ".graphql",
}

_BINARY_SNIFF_BYTES = 8192

# Bundled libraries open with a "/*! Name v1.2.3" banner
_BUNDLE_BANNER = re.compile(r"^\s*/\*!.{0,300}?\bv?\d+\.\d+", re.DOTALL)


def _load_gitignore(root: str) -> pathspec.PathSpec:
    patterns: list[str] = []
    gitignore = os.path.join(root, ".gitignore")
    if os.path.isfile(gitignore):
        with open(gitignore, encoding="utf-8", errors="replace") as handle:
            patterns = handle.read().splitlines()
    return pathspec.GitIgnoreSpec.from_lines(patterns)


def _is_bundled(content: str) -> bool:
    """Bundled or minified code: a library banner, or very long lines."""
    lines = content.splitlines() or [""]
    return bool(_BUNDLE_BANNER.match(content)) or len(content) / len(lines) > 300


def _is_binary(path: str) -> bool:
    try:
        with open(path, "rb") as handle:
            return b"\x00" in handle.read(_BINARY_SNIFF_BYTES)
    except OSError:
        return True


def _matches(rel_path: str, patterns: list[str]) -> bool:
    return any(fnmatch(rel_path, pattern) for pattern in patterns)


def _git_lines(root: str, *args: str) -> set[str]:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(result.stderr.strip() or f"git {args[0]} failed")
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def changed_files(root: str, ref: str) -> set[str]:
    """Paths under root that differ from a git ref, including uncommitted and new files."""
    changed = _git_lines(root, "diff", "--name-only", "--relative", "--diff-filter=d", ref)
    return changed | _git_lines(root, "ls-files", "--others", "--exclude-standard")


def discover(
    root: str,
    extensions: set[str] | None = None,
    include: list[str] | None = None,
    exclude: list[str] | None = None,
    only: set[str] | None = None,
) -> tuple[list[FileInfo], list[str]]:
    """Return (files, skipped) for the given root directory."""
    extensions = extensions or EXTENSIONS
    include = include or []
    exclude = DEFAULT_EXCLUDES + (exclude or [])
    root = os.path.abspath(root)
    spec = _load_gitignore(root)
    files: list[FileInfo] = []
    skipped: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in JUNK_DIRS]
        for filename in filenames:
            absolute = os.path.join(dirpath, filename)
            rel_path = os.path.relpath(absolute, root).replace(os.sep, "/")
            ext = os.path.splitext(filename)[1].lower()

            if only is not None and rel_path not in only:
                continue
            if spec.match_file(rel_path):
                continue
            if include and not _matches(rel_path, include):
                continue
            if exclude and _matches(rel_path, exclude):
                continue
            if ext not in extensions:
                continue
            if _is_binary(absolute):
                skipped.append(f"{rel_path} (binary)")
                continue

            try:
                with open(absolute, encoding="utf-8", errors="replace") as handle:
                    content = handle.read()
            except OSError:
                skipped.append(f"{rel_path} (unreadable)")
                continue

            if ext in (".js", ".css") and _is_bundled(content):
                skipped.append(f"{rel_path} (bundled library)")
                continue

            files.append(
                FileInfo(
                    path=absolute,
                    rel_path=rel_path,
                    language=ext.lstrip(".") or "text",
                    content=content,
                    size=len(content.encode("utf-8")),
                )
            )

    files.sort(key=lambda f: f.rel_path)
    return files, skipped
