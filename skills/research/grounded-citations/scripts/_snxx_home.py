"""Resolve SNXX_HOME for standalone skill scripts.

Skill scripts may run outside the Snxx process (system Python, nix env,
CI) where ``snxx_constants`` is not importable.  This module provides the
same ``get_snxx_home()`` contract without requiring it on ``sys.path``.

When ``snxx_constants`` IS available it is used directly so profile
resolution and any future enhancements are picked up automatically.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from snxx_constants import get_snxx_home
except (ModuleNotFoundError, ImportError):

    def get_snxx_home() -> Path:
        """Return the Snxx home directory (default: ``~/.snxx``)."""
        val = os.environ.get("SNXX_HOME", "").strip()
        return Path(val) if val else Path.home() / ".snxx"
