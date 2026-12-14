"""Execution profiles: the authorization and operating envelope for a session.

A profile is frozen at agent init together with the mode, so it can contribute
a stable prompt block and hard tool drops without ever rewriting a live
conversation (the prompt-cache invariant). Persistence belongs to the CLI
surface (``snxx opsec`` / ``/opsec``); this module only parses, validates and
renders.

The profile is deliberately declarative. Scope, egress, redaction and cleanup
are instructions the model must follow. ``dry_run`` and missing authorization
are enforced structurally: the session surface is intersected with the reviewed
read-only allowlist in :mod:`agent.tool_policy`, never a denylist of tools that
happen to be known today.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from agent.engagement_state import EngagementState, find_engagement_state, phase_toolsets

DEFAULT_EXECUTION_PROFILE = "default"
EGRESS_MODES = ("inherit", "deny", "allowlist")
REDACTION_MODES = ("off", "secrets", "pii", "strict")
CLEANUP_MODES = ("none", "artifacts", "session")


def _text(value: Any) -> str:
    return str(value or "").strip()


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return _text(value).lower() in {"1", "true", "yes", "on", "y"}


def _as_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        items: Iterable[Any] = value.replace("\n", ",").split(",")
    elif isinstance(value, (list, tuple, set, frozenset)):
        items = value
    else:
        items = (value,)
    return tuple(item for raw in items if (item := _text(raw)))


def _choice(value: Any, choices: tuple[str, ...], default: str) -> str:
    name = _text(value).lower()
    return name if name in choices else default


def _normalize_scope_entry(value: str) -> tuple[str, Any]:
    """Normalize one scope entry to ``("network", ip_network)`` or ``("domain", str)``.

    Scope is a host/CIDR list, not a free-form label. URL schemes, ports and
    trailing dots are accepted so a pasted target still validates. Wildcards
    are reduced to their base domain: overlap checks are conservative, so
    ``*.app.test`` and ``app.test`` are reported as an overlap rather than
    silently treated as disjoint.
    """
    raw = _text(value)
    if "://" in raw:
        raw = urlsplit(raw).hostname or raw
    raw = raw.strip()
    if raw.startswith("[") and "]" in raw:
        raw = raw[1:raw.index("]")]
    elif raw.count(":") == 1 and raw.rsplit(":", 1)[1].isdigit():
        raw = raw.rsplit(":", 1)[0]
    raw = raw.rstrip(".").lower()
    raw = raw.removeprefix("*.")
    if not raw:
        return ("empty", "")
    try:
        return ("network", ipaddress.ip_network(raw, strict=False))
    except ValueError:
        pass
    # A bare host with a path is still a host; an invalid CIDR remains a
    # domain-shaped token and simply cannot overlap a network entry.
    return ("domain", raw.split("/", 1)[0].lstrip("."))


def _scope_entries_overlap(left: tuple[str, Any], right: tuple[str, Any]) -> bool:
    if left[0] == "network" and right[0] == "network":
        return left[1].overlaps(right[1])
    if left[0] == "domain" and right[0] == "domain":
        a, b = left[1], right[1]
        return bool(a) and bool(b) and (
            a == b or a.endswith("." + b) or b.endswith("." + a)
        )
    return False


@dataclass(frozen=True)
class ExecutionProfile:
    """One parsed execution profile. Unknown keys are ignored for forward compatibility."""

    name: str = DEFAULT_EXECUTION_PROFILE
    authorization: str = ""
    scope: tuple[str, ...] = ()
    out_of_scope: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ()
    egress: str = "inherit"
    redaction: str = "off"
    cleanup: str = "none"
    dry_run: bool = False
    require_authorization: bool = False
    deny_tools: frozenset[str] = frozenset()
    notes: str = ""
    phase: str = ""
    allowed_toolsets: tuple[str, ...] = ()

    @classmethod
    def from_config(cls, value: Mapping[str, Any] | None) -> ExecutionProfile:
        raw = value if isinstance(value, Mapping) else {}
        return cls(
            name=_text(raw.get("name")) or DEFAULT_EXECUTION_PROFILE,
            authorization=_text(raw.get("authorization")),
            scope=_as_tuple(raw.get("scope")),
            out_of_scope=_as_tuple(raw.get("out_of_scope")),
            allowed_hosts=_as_tuple(raw.get("allowed_hosts")),
            egress=_choice(raw.get("egress"), EGRESS_MODES, "inherit"),
            redaction=_choice(raw.get("redaction"), REDACTION_MODES, "off"),
            cleanup=_choice(raw.get("cleanup"), CLEANUP_MODES, "none"),
            dry_run=_as_bool(raw.get("dry_run")),
            require_authorization=_as_bool(raw.get("require_authorization")),
            deny_tools=frozenset(_as_tuple(raw.get("deny_tools"))),
            notes=_text(raw.get("notes")),
            phase=_text(raw.get("phase")),
            allowed_toolsets=_as_tuple(raw.get("allowed_toolsets")),
        )

    @classmethod
    def from_engagement(
        cls, state: EngagementState, *, base: ExecutionProfile | None = None,
    ) -> ExecutionProfile:
        """Project ledger-owned phase/scope onto a session profile.

        The engagement values win over the static config profile; an explicit
        ``dry_run``/``require_authorization`` in the base profile still applies.
        ``allowed_toolsets`` is product policy derived from the phase, never read
        from the ledger.
        """
        base = base or cls()
        return replace(
            base,
            name=state.name or base.name,
            authorization=state.authorization or base.authorization,
            scope=state.scope or base.scope,
            out_of_scope=state.out_of_scope or base.out_of_scope,
            phase=state.phase,
            allowed_toolsets=phase_toolsets(state.phase),
        )

    @classmethod
    def from_ledger(
        cls, ledger_path: Path | str, *, base: ExecutionProfile | None = None,
    ) -> ExecutionProfile | None:
        """Read the engagement owning *ledger_path*; None when it is not an engagement."""
        path = Path(ledger_path).expanduser().resolve()
        root = path.parent if path.name == "ops.db" else path
        state = find_engagement_state(root)
        if state is None:
            return None
        return cls.from_engagement(state, base=base)

    def scope_overlaps(self) -> list[tuple[str, str]]:
        """Pairs of in-scope/out-of-scope entries that describe the same target.

        CIDRs are compared as networks (so ``10.0.0.0/8`` overlaps
        ``10.1.2.3``), and domains are compared with subdomain containment
        (so ``app.test`` overlaps ``*.app.test`` and ``api.app.test``). The
        check is intentionally conservative: a false positive is a prompt to
        fix the profile, while a false negative silently leaves a hole.
        """
        overlaps: list[tuple[str, str]] = []
        for scope_entry in self.scope:
            left = _normalize_scope_entry(scope_entry)
            for out_entry in self.out_of_scope:
                right = _normalize_scope_entry(out_entry)
                if _scope_entries_overlap(left, right):
                    overlaps.append((scope_entry, out_entry))
        return overlaps

    def validation_errors(self) -> list[str]:
        """Profile contradictions that would make the stated rules unusable."""
        errors: list[str] = []
        if self.require_authorization and not self.authorization:
            errors.append("require_authorization is on but authorization is empty")
        if self.require_authorization and not self.scope:
            errors.append("require_authorization is on but scope is empty")
        if self.egress == "allowlist" and not self.allowed_hosts:
            errors.append("egress=allowlist needs at least one allowed_hosts entry")
        overlaps = self.scope_overlaps()
        if overlaps:
            rendered = ", ".join(f"{scope} <> {out}" for scope, out in overlaps)
            errors.append("scope and out_of_scope overlap: " + rendered)
        return errors

    def authorization_blocked(self) -> bool:
        """True when the profile demands authorization the operator has not recorded."""
        return self.require_authorization and not self.authorization

    @property
    def read_only(self) -> bool:
        """True when this session must use the positive read-only allowlist."""
        return self.dry_run or self.authorization_blocked()

    def tool_drops(self) -> frozenset[str]:
        """Explicit deny-list entries; read-only enforcement is an allowlist."""
        return frozenset(self.deny_tools)

    def prompt_block(self) -> str:
        """Stable-tier prompt block. Empty for a fully default profile to save tokens."""
        if self.is_default:
            return ""
        lines = [f"## Execution profile: {self.name}"]
        lines.append(
            "Treat this profile as the engagement envelope. A target outside the recorded scope, "
            "or an unrecorded authorization requirement, is a stop — report it instead of guessing."
        )
        if self.authorization:
            lines.append(f"- Authorization: {self.authorization}")
        elif self.require_authorization:
            lines.append("- Authorization: NOT RECORDED — mutating tools are disabled for this session.")
        else:
            lines.append("- Authorization: not recorded (advisory; mutating tools remain available).")
        if self.phase:
            lines.append(f"- Engagement phase: {self.phase}")
        if self.allowed_toolsets:
            lines.append("- Allowed toolsets: " + ", ".join(self.allowed_toolsets))
        lines.append("- In scope: " + (", ".join(self.scope) if self.scope else "not recorded"))
        lines.append("- Out of scope: " + (", ".join(self.out_of_scope) if self.out_of_scope else "none recorded"))
        if self.egress == "allowlist":
            lines.append("- Egress: allowlist — " + ", ".join(self.allowed_hosts))
        elif self.egress == "deny":
            lines.append("- Egress: deny — do not initiate external connections.")
        else:
            lines.append("- Egress: inherit the host/tool policy.")
        lines.append(f"- Redaction: {self.redaction}")
        lines.append(f"- Cleanup: {self.cleanup}")
        if self.dry_run:
            lines.append("- Dry run: ON — do not mutate local or remote state.")
        if self.deny_tools:
            lines.append("- Explicitly denied tools: " + ", ".join(sorted(self.deny_tools)))
        if self.notes:
            lines.append(f"- Operator notes: {self.notes}")
        return "\n".join(lines)

    @property
    def is_default(self) -> bool:
        return (
            self.name == DEFAULT_EXECUTION_PROFILE
            and not self.authorization
            and not self.scope
            and not self.out_of_scope
            and not self.allowed_hosts
            and self.egress == "inherit"
            and self.redaction == "off"
            and self.cleanup == "none"
            and not self.dry_run
            and not self.require_authorization
            and not self.deny_tools
            and not self.notes
            and not self.phase
            and not self.allowed_toolsets
        )


def load_execution_profile(cfg: Mapping[str, Any] | None) -> ExecutionProfile:
    """Read ``agent.execution_profile`` from a loaded config mapping (never raises)."""
    agent_cfg = cfg.get("agent") if isinstance(cfg, Mapping) else None
    raw = agent_cfg.get("execution_profile") if isinstance(agent_cfg, Mapping) else None
    return ExecutionProfile.from_config(raw if isinstance(raw, Mapping) else None)


def execution_profile_tool_drops(agent: Any) -> frozenset[str]:
    """Drops for *agent*; a missing profile means no profile drops."""
    profile = getattr(agent, "execution_profile", None)
    return profile.tool_drops() if isinstance(profile, ExecutionProfile) else frozenset()


__all__ = [
    "CLEANUP_MODES",
    "DEFAULT_EXECUTION_PROFILE",
    "EGRESS_MODES",
    "REDACTION_MODES",
    "ExecutionProfile",
    "execution_profile_tool_drops",
    "load_execution_profile",
]
