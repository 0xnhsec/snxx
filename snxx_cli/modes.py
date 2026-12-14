"""Single owner for the persisted agent mode (``agent.mode``).

A mode is read when a session starts (``agent/agent_init.py``) and frozen into that session's
stable prompt prefix and tool surface. Writing a new mode therefore never rewrites a live
conversation — ``/switch`` persists it and the next session (``/new``) applies it.
"""

from __future__ import annotations

import os
from typing import Any, Optional

from agent.modes import DEFAULT_MODE, MODES, normalize_mode


def _get(cfg: Optional[dict[str, Any]], *keys: str, default: Any = None) -> Any:
    node: Any = cfg
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node


def active_mode(cfg: Optional[dict[str, Any]] = None) -> str:
    """The configured mode; ``build`` when unset, unknown or unreadable."""
    try:
        if cfg is None:
            from snxx_cli.config import load_config_readonly

            cfg = load_config_readonly()
        return normalize_mode(_get(cfg, "agent", "mode", default=DEFAULT_MODE))
    except Exception:
        return DEFAULT_MODE


def persist_mode(value: Any) -> bool:
    """Persist ``agent.mode`` — the only sanctioned write path. False on any failure."""
    name = str(value or "").strip().lower()
    if name not in MODES:
        return False
    try:
        from snxx_constants import get_snxx_home, mkdir_under_snxx_home
        from utils import atomic_roundtrip_yaml_update

        config_path = get_snxx_home() / "config.yaml"
        mkdir_under_snxx_home(config_path.parent)
        atomic_roundtrip_yaml_update(config_path, "agent.mode", name)
        try:  # owner-only: config files contain API keys
            os.chmod(config_path, 0o600)
        except (OSError, NotImplementedError):
            pass
        return True
    except Exception:
        return False
