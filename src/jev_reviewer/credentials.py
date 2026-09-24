"""Tool-scoped credential storage.

The API key is kept in a per-user config directory, not in the project:

- Windows: ``%APPDATA%/jev-reviewer/config.json``
- Unix/macOS: ``$XDG_CONFIG_HOME/jev-reviewer/config.json`` or
  ``~/.config/jev-reviewer/config.json``
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_DIR_NAME = "jev-reviewer"
FILE_NAME = "config.json"


def config_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / APP_DIR_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / APP_DIR_NAME
    return Path.home() / ".config" / APP_DIR_NAME


def config_file() -> Path:
    return config_dir() / FILE_NAME


def load_api_key() -> str | None:
    path = config_file()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    key = data.get("api_key")
    return key if isinstance(key, str) and key.strip() else None


def save_api_key(key: str) -> Path:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"api_key": key.strip()}, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def clear_api_key() -> bool:
    path = config_file()
    if path.is_file():
        path.unlink()
        return True
    return False
