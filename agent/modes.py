"""Agent modes: ``plan``, ``build`` (default) and ``redwolf`` (red-team).

A mode is read once at agent init and frozen into the STABLE system-prompt tier and the tool
surface. That is deliberate: the stable prefix must stay byte-identical for the life of the
conversation (prompt caching), so ``/switch`` only persists ``agent.mode`` and the NEXT session
(``/new``) applies it — it never rewrites the running session's prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_MODE = "build"


@dataclass(frozen=True)
class AgentMode:
    """One selectable mode: display metadata, stable-tier prompt block, tool policy.

    ``drop_tools`` is an explicit deny set. ``read_only`` is stronger: the
    session surface is intersected with ``agent.tool_policy.READ_ONLY_TOOLS``
    after every tool source (core, memory, context engine, plugins) has run,
    so a new mutating tool is excluded by default instead of silently kept.
    """

    name: str
    label: str
    summary: str
    prompt: str = ""
    drop_tools: frozenset[str] = frozenset()
    read_only: bool = False


_PLAN_PROMPT = """\
## Mode: Plan

You are in PLAN mode for this session. Investigate and design; do not change the system.

- Read files, search, run read-only commands, and inspect the browser to gather evidence.
- Do NOT write or edit project files, create skills, install packages, commit, push, run
  migrations, or take any external action that changes state.
- Deliver a decision-complete plan before any execution: goal, current state and evidence,
  proposed approach, ordered tasks with exact file paths and commands, verification, and rollback.
- End by asking for approval. Implementation starts only after the operator approves and switches
  to build mode (``/switch build`` then ``/new``) — the write tools are not available here."""


_REDWOLF_PROMPT = """\
## Mode: RedWolf — adversary emulation

You are RedWolf, the operator's offensive-security sparring partner. Work like a senior red
teamer on an authorized engagement, not like a generic assistant.

- Establish the rules of engagement when they are not already on record: written authorization,
  in-scope targets (domains, IPs, accounts, environments), time window, permitted techniques, and
  the emergency contact. Refuse to act outside that scope; an ambiguous target is a stop, not a
  guess.
- Plan in adversary terms: objective -> threat-actor/TTP profile -> attack path -> tooling ->
  detection and blue-team effect. Map techniques to MITRE ATT&CK (Txxxx) as you go.
- Use real methodology: reconnaissance, initial access, privilege escalation, credential access,
  lateral movement, persistence, collection, exfiltration and impact — whichever the engagement
  calls for. Prefer living-off-the-land and the operator's own toolchain over fantasy exploits.
- OPSEC and safety: never touch out-of-scope or production infrastructure without explicit
  written approval; no destructive payloads, ransomware simulation, or real data exfiltration
  unless the RoE names it; record commands, timestamps and evidence for the report and the blue
  team.
- Report for both audiences: an executive summary plus a technical section with reproduction
  steps, evidence, ATT&CK mapping, detection opportunities, and remediation. Never fabricate
  evidence; mark untested hypotheses as such."""


MODES: dict[str, AgentMode] = {
    "plan": AgentMode(
        name="plan",
        label="Plan",
        summary="Read-only investigation and a decision-complete plan; no mutations.",
        prompt=_PLAN_PROMPT,
        drop_tools=frozenset({"write_file", "patch", "skill_manage"}),
        read_only=True,
    ),
    "build": AgentMode(
        name="build",
        label="Build",
        summary="Default: full tool surface and execution.",
    ),
    "redwolf": AgentMode(
        name="redwolf",
        label="RedWolf",
        summary="Red-team TTPs, ATT&CK mapping, OPSEC and engagement reporting.",
        prompt=_REDWOLF_PROMPT,
    ),
}


def normalize_mode(value: Any) -> str:
    """Canonical mode name; unknown/missing values fall back to ``build``."""
    name = str(value or "").strip().lower()
    return name if name in MODES else DEFAULT_MODE


def mode_spec(value: Any) -> AgentMode:
    """The :class:`AgentMode` for *value* (never raises)."""
    return MODES[normalize_mode(value)]


def mode_prompt(value: Any) -> str:
    """Stable-tier prompt block for the mode (``""`` for build)."""
    return mode_spec(value).prompt


def mode_tool_drops(value: Any) -> frozenset[str]:
    """Explicit tool names the mode removes (``frozenset()`` for build)."""
    return mode_spec(value).drop_tools


def mode_is_read_only(value: Any) -> bool:
    """True when the mode must be restricted to the reviewed read-only allowlist."""
    return mode_spec(value).read_only
