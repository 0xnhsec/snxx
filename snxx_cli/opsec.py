"""Operator surface for execution profiles (``snxx opsec`` / ``/opsec``).

Kept CLI-side so the agent package stays free of config-writing imports. The
runtime reads the same ``agent.execution_profile`` mapping at session init.
"""

from __future__ import annotations

import dataclasses
import json
import shlex
from typing import Any

from agent.execution_profile import (
    CLEANUP_MODES,
    EGRESS_MODES,
    REDACTION_MODES,
    ExecutionProfile,
    load_execution_profile,
)

LIST_KEYS = frozenset({"scope", "out_of_scope", "allowed_hosts", "deny_tools"})
BOOL_KEYS = frozenset({"dry_run", "require_authorization"})
TEXT_KEYS = frozenset({"name", "authorization", "notes"})
CHOICE_KEYS = {"egress": EGRESS_MODES, "redaction": REDACTION_MODES, "cleanup": CLEANUP_MODES}
PROFILE_KEYS = LIST_KEYS | BOOL_KEYS | TEXT_KEYS | frozenset(CHOICE_KEYS)

NOTICE = "Execution-profile changes apply to the next session — run /new to activate them."


def _config_path():
    from snxx_constants import get_snxx_home

    return get_snxx_home() / "config.yaml"


def load_profile() -> ExecutionProfile:
    """Active profile from the merged config, with defaults for missing keys."""
    try:
        from snxx_cli.config import load_config_readonly

        return load_execution_profile(load_config_readonly())
    except Exception:
        return ExecutionProfile()


def _defaults() -> dict[str, Any]:
    return {
        "name": "default",
        "authorization": "",
        "scope": [],
        "out_of_scope": [],
        "allowed_hosts": [],
        "egress": "inherit",
        "redaction": "off",
        "cleanup": "none",
        "dry_run": False,
        "require_authorization": False,
        "deny_tools": [],
        "notes": "",
    }


def _as_json(profile: ExecutionProfile) -> dict[str, Any]:
    raw = dataclasses.asdict(profile)
    for key in LIST_KEYS:
        raw[key] = list(raw[key])
    raw["deny_tools"] = sorted(raw["deny_tools"])
    return raw


def format_profile(profile: ExecutionProfile) -> str:
    """Human-readable profile, stable across CLI and gateway decoration."""
    lines = [
        f"Execution profile: {profile.name}",
        f"Authorization: {profile.authorization or '(not recorded)'}",
        "In scope: " + (", ".join(profile.scope) or "(not recorded)"),
        "Out of scope: " + (", ".join(profile.out_of_scope) or "(none recorded)"),
        f"Egress: {profile.egress}",
    ]
    if profile.egress == "allowlist":
        lines.append("Allowed hosts: " + (", ".join(profile.allowed_hosts) or "(none)"))
    lines.extend([
        f"Redaction: {profile.redaction}",
        f"Cleanup: {profile.cleanup}",
        f"Dry run: {'on' if profile.dry_run else 'off'}",
        f"Require authorization: {'on' if profile.require_authorization else 'off'}",
        "Denied tools: " + (", ".join(sorted(profile.deny_tools)) or "(none)"),
    ])
    if profile.notes:
        lines.append(f"Notes: {profile.notes}")
    errors = profile.validation_errors()
    if errors:
        lines.append("")
        lines.extend(f"! {error}" for error in errors)
    blocked = profile.authorization_blocked()
    if blocked:
        lines.append("")
        lines.append("! Authorization is required but missing: mutating tools are disabled for the next session.")
    lines.append("")
    lines.append(NOTICE)
    return "\n".join(lines)


def format_validation(profile: ExecutionProfile) -> str:
    errors = profile.validation_errors()
    if not errors:
        return f"✓ Execution profile '{profile.name}' is valid."
    return "\n".join(f"✗ {error}" for error in errors)


def _unquote(value: str) -> str:
    value = value.strip()
    try:
        parts = shlex.split(value)
    except ValueError:
        return value.strip("'\"")
    return " ".join(parts).strip() if parts else ""


def _parse_value(key: str, raw: str) -> Any:
    value = _unquote(raw)
    if key in LIST_KEYS:
        return [part.strip() for part in value.replace("\n", ",").split(",") if part.strip()]
    if key in BOOL_KEYS:
        lowered = value.lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
        raise ValueError(f"{key} needs true/false")
    if key in CHOICE_KEYS:
        lowered = value.lower()
        if lowered not in CHOICE_KEYS[key]:
            raise ValueError(f"{key} must be one of: {', '.join(CHOICE_KEYS[key])}")
        return lowered
    if key == "name" and not value:
        raise ValueError("name cannot be empty")
    return value


def _persist(key: str, value: Any) -> None:
    from utils import atomic_roundtrip_yaml_update

    path = _config_path()
    atomic_roundtrip_yaml_update(path, f"agent.execution_profile.{key}", value)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _reset() -> None:
    from utils import atomic_roundtrip_yaml_update

    path = _config_path()
    atomic_roundtrip_yaml_update(path, "agent.execution_profile", _defaults())
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _set(arg_text: str) -> str:
    key, _, raw = arg_text.partition(" ")
    if not key or not _:
        return "Usage: /opsec set <key> <value>\nKeys: " + ", ".join(sorted(PROFILE_KEYS))
    key = key.strip().lower()
    if key not in PROFILE_KEYS:
        return f"Unknown execution-profile key '{key}'. Keys: " + ", ".join(sorted(PROFILE_KEYS))
    try:
        value = _parse_value(key, raw)
    except ValueError as exc:
        return f"✗ {exc}"
    try:
        _persist(key, value)
    except Exception as exc:
        return f"✗ Failed to save agent.execution_profile.{key}: {exc}"
    rendered = ", ".join(value) if isinstance(value, list) else value
    return f"✓ agent.execution_profile.{key} = {rendered}\n{NOTICE}"


def handle_command(args: str = "") -> str:
    """Dispatch ``show|json|validate|set|reset``; a bare command shows the profile."""
    text = (args or "").strip()
    sub, _, rest = text.partition(" ")
    sub = sub.lower()
    if not sub or sub == "show":
        return format_profile(load_profile())
    if sub in {"json", "--json"}:
        return json.dumps(_as_json(load_profile()), indent=2, sort_keys=True)
    if sub in {"validate", "check"}:
        return format_validation(load_profile())
    if sub == "set":
        return _set(rest.strip())
    if sub == "reset":
        try:
            _reset()
        except Exception as exc:
            return f"✗ Failed to reset the execution profile: {exc}"
        return f"✓ Execution profile reset to defaults.\n{NOTICE}"
    if sub in {"help", "usage"}:
        return (
            "Usage: /opsec [show|json|validate|reset|set <key> <value>]\n"
            "Keys: " + ", ".join(sorted(PROFILE_KEYS))
        )
    return f"Unknown /opsec subcommand '{sub}'. Try /opsec help."


def exit_code(args: str = "") -> int:
    """Non-zero when ``validate`` finds contradictions (CLI only)."""
    if (args or "").strip().lower() in {"validate", "check"}:
        return 1 if load_profile().validation_errors() else 0
    return 0


__all__ = ["exit_code", "format_profile", "handle_command", "load_profile"]
