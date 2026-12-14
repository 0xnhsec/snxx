"""Engagement state: the phase and scope owned by an engagement directory.

The ledger (``ops.db``) is the source of truth when it exists; ``AGENTS.md`` is the
human/context projection written by the same ``ops_ledger.py`` command. This reader
never writes. It exists so the tool surface and the prompt read one state instead of
two copies drifting apart.

``phase_toolsets`` is product policy, not engagement state: it maps a phase to the
toolsets a session may carry. The mapping lives in code so it can be reviewed and
tested; it is not stored in the ledger.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

PHASES = ("intake", "recon", "enumeration", "validation", "reporting", "closed")
_MARKER = re.compile(r"<!--\s*snxx-engagement-state\s*(.*?)-->", re.DOTALL)
_FIELD = re.compile(r"^[-*]\s+\*\*(Program|Instrument|Rules of engagement):\*\*\s*(.+?)\s*$", re.MULTILINE)
_SCOPE_HEAD = re.compile(r"^[-*]\s+\*\*In scope:\*\*\s*$")
_OUT_HEAD = re.compile(r"^[-*]\s+\*\*Out of scope:\*\*\s*$")

# Product policy: what a session may reach in a phase. Keep the read/observe phases
# narrow; validation gets the execution surface. ``context_engine`` stays present so
# the session's context plugins are not silently disabled by the phase gate.
# Security skills are phase-owned. A skill outside this family (read, search, a user's
# own skill) is never blocked by the engagement gate.
SKILLS_BY_PHASE: dict[str, frozenset[str]] = {
    "intake": frozenset({"red-opsec", "bbp-ops-flow"}),
    "recon": frozenset({
        "red-opsec", "bbp-ops-flow", "web-pentest", "red-web",
        "external-attack-surface-recon"}),
    "enumeration": frozenset({
        "red-opsec", "bbp-ops-flow", "web-pentest", "red-web",
        "external-attack-surface-recon", "red-offensive", "red-reverse",
        "windows-exploitation", "red-hardware"}),
    "validation": frozenset({
        "red-opsec", "bbp-ops-flow", "web-pentest", "red-web",
        "external-attack-surface-recon", "red-offensive", "red-reverse",
        "windows-exploitation", "red-hardware", "bbp-source-review"}),
    "reporting": frozenset({
        "red-opsec", "bbp-ops-flow", "bbp-source-review", "red-forensics"}),
    "closed": frozenset({"red-opsec", "bbp-ops-flow"}),
}
SECURITY_SKILLS = frozenset().union(*SKILLS_BY_PHASE.values())

TOOLSET_BY_PHASE: dict[str, tuple[str, ...]] = {
    "intake": ("web", "file", "skills", "todo", "clarify", "context_engine"),
    "recon": ("web", "browser", "file", "skills", "session_search", "todo", "clarify", "context_engine"),
    "enumeration": ("web", "browser", "file", "skills", "session_search", "todo", "clarify", "terminal", "context_engine"),
    "validation": ("web", "browser", "file", "skills", "session_search", "todo", "clarify", "terminal", "memory", "context_engine"),
    "reporting": ("web", "file", "skills", "session_search", "todo", "clarify", "context_engine"),
    "closed": ("web", "file", "skills", "clarify", "context_engine"),
}


@dataclass(frozen=True)
class EngagementState:
    root: Path
    name: str
    program: str = ""
    authorization: str = ""
    phase: str = "intake"
    scope: tuple[str, ...] = ()
    out_of_scope: tuple[str, ...] = ()
    roe: str = ""


def normalize_phase(value: str | None) -> str:
    """Unknown/missing phases fail closed to the least-capable phase."""
    phase = str(value or "").strip().lower()
    return phase if phase in PHASES else "intake"


def phase_toolsets(phase: str | None) -> tuple[str, ...]:
    return TOOLSET_BY_PHASE[normalize_phase(phase)]


def skill_allowed(phase: str | None, name: str | None) -> bool:
    """True when *name* may load in *phase*; non-security skills always pass."""
    clean = str(name or "").rsplit(":", 1)[-1].rsplit("/", 1)[-1].strip()
    if clean not in SECURITY_SKILLS:
        return True
    return clean in SKILLS_BY_PHASE[normalize_phase(phase)]


def _bullets_after(lines: list[str], head: re.Pattern[str]) -> tuple[str, ...]:
    values: list[str] = []
    collecting = False
    for line in lines:
        if head.match(line):
            collecting = True
            continue
        if collecting:
            if re.match(r"^[-*]\s+\*\*", line):
                break
            match = re.match(r"^\s+[-*]\s+`?(.+?)`?\s*$", line)
            if match:
                values.append(match.group(1).strip())
            elif line.strip():
                break
    return tuple(values)


def _from_agents_md(path: Path) -> EngagementState | None:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return None
    block = _MARKER.search(text)
    if block is None:
        return None
    phase_match = re.search(r"^phase:\s*(\S+)", block.group(1), re.MULTILINE)
    fields = {key.lower(): value for key, value in _FIELD.findall(text)}
    lines = text.splitlines()
    return EngagementState(
        root=path.parent,
        name=path.parent.name,
        program=fields.get("program", ""),
        authorization=fields.get("instrument", ""),
        phase=normalize_phase(phase_match.group(1) if phase_match else None),
        scope=_bullets_after(lines, _SCOPE_HEAD),
        out_of_scope=_bullets_after(lines, _OUT_HEAD),
        roe=fields.get("rules of engagement", ""),
    )


def _from_ledger(path: Path) -> EngagementState | None:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        conn.row_factory = sqlite3.Row
        engagement = conn.execute("SELECT * FROM engagement WHERE id = 1").fetchone()
        if engagement is None:
            return None
        scope = tuple(
            row["value"] for row in conn.execute("SELECT value FROM scope WHERE kind = 'in' ORDER BY id")
        )
        out = tuple(
            row["value"] for row in conn.execute("SELECT value FROM scope WHERE kind = 'out' ORDER BY id")
        )
        keys = set(engagement.keys())
        return EngagementState(
            root=path.parent,
            name=str(engagement["name"]),
            program=str(engagement["program"]),
            authorization=str(engagement["authorization"]),
            phase=normalize_phase(engagement["phase"] if "phase" in keys else None),
            scope=scope,
            out_of_scope=out,
        )
    except sqlite3.Error as exc:
        logger.debug("engagement ledger unreadable: %s", exc)
        return None
    finally:
        conn.close()


def find_engagement_state(cwd: Path | str | None) -> EngagementState | None:
    """State for the engagement directory *cwd* (exact directory, not ancestors).

    Context files load from the session cwd, so the state must describe that same
    directory. A subdirectory of an engagement is not silently promoted; the operator
    starts the session at the engagement root or binds the cwd explicitly.
    """
    if cwd is None:
        return None
    root = Path(cwd).expanduser().resolve()
    ledger = root / "ops.db"
    if ledger.is_file():
        state = _from_ledger(ledger)
        if state is not None:
            return state
    return _from_agents_md(root / "AGENTS.md")


__all__ = [
    "PHASES",
    "SECURITY_SKILLS",
    "SKILLS_BY_PHASE",
    "TOOLSET_BY_PHASE",
    "EngagementState",
    "find_engagement_state",
    "normalize_phase",
    "phase_toolsets",
    "skill_allowed",
]
