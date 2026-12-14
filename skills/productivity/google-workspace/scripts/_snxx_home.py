"""Resolve SNXX_HOME for standalone skill scripts.

Skill scripts may run outside the Snxx process (e.g. system Python,
nix env, CI) where ``snxx_constants`` is not importable.  This module
provides the same ``get_snxx_home()`` and ``display_snxx_home()``
contracts as ``snxx_constants`` without requiring it on ``sys.path``.

When ``snxx_constants`` IS available it is used directly so that any
future enhancements (profile resolution, Docker detection, etc.) are
picked up automatically.  The fallback path replicates the core logic
from ``snxx_constants.py`` using only the stdlib.

All scripts under ``google-workspace/scripts/`` should import from here
instead of duplicating the ``SNXX_HOME = Path(os.getenv(...))`` pattern.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from snxx_constants import display_snxx_home
    from snxx_constants import get_snxx_home
except (ModuleNotFoundError, ImportError):

    def get_snxx_home() -> Path:
        """Return the Snxx home directory (default: ~/.snxx).

        Mirrors ``snxx_constants.get_snxx_home()``."""
        val = os.environ.get("SNXX_HOME", "").strip()
        return Path(val) if val else Path.home() / ".snxx"

    def display_snxx_home() -> str:
        """Return a user-friendly ``~/``-shortened display string.

        Mirrors ``snxx_constants.display_snxx_home()``."""
        home = get_snxx_home()
        try:
            return "~/" + home.relative_to(Path.home()).as_posix()
        except ValueError:
            return str(home)
