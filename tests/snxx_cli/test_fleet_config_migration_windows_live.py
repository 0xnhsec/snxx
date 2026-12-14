"""LIVE Windows E2E for the fleet-wide config migration (wine2e lane).

Real profile homes on the Windows filesystem, real migration pipeline,
fresh-process semantics via SNXX_HOME env — mirrors the Linux live E2E.
"""
import sys
from pathlib import Path

import pytest
import snxx_yaml as yaml

WORKTREE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKTREE))

pytestmark = pytest.mark.platforms("windows")


