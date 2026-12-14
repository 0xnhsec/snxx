"""The workspace identity of a directory: its git repo root, else the directory.

One helper so every surface agrees on "which project is this?": the classic
CLI's in-place resume, the gateway's session lookup, and the TUI's startup
resume. Sessions are grouped by this key (``git_repo_root`` when known, else
``cwd``), so a directory and its subdirectories share one conversation.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


def workspace_key_for_cwd(cwd: str | os.PathLike[str] | None) -> str | None:
    """The workspace key of *cwd*: its git repo root, else the directory itself.

    None when the directory cannot be determined. Never raises: a missing git
    or an unreadable directory just means "no workspace".
    """
    try:
        base = Path(cwd).expanduser() if cwd else Path.cwd()
        base = Path(os.path.realpath(base))
    except (OSError, ValueError):
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(base), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return os.path.abspath(result.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        return str(base)
    except (OSError, ValueError):
        return None
