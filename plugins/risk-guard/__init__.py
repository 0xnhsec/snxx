"""risk-guard plugin — explainable per-tool-call risk assessment for SNXX.

Adopted selectively from ARTEX-Ultra's ``security/policy`` model (single
decision point in front of every tool call, signals that corroborate instead
of one weak signal blocking, untrusted tool output taints the next call).
SNXX-native shape: this is a bundled plugin on the existing
``pre_tool_call`` / ``post_tool_call`` hooks, never core surface. Verdicts
feed the existing human-approval gate (``approve``) or veto (``block``);
the structured verdict (level/score/signals) is also emitted in the hook
message so a future web dashboard can render it without re-scoring.

Deliberately conservative, mirroring ARTEX: a lone weak signal stays Low.
Only corroborated high/critical verdicts reach the operator.
"""

from __future__ import annotations

import logging
import re
import threading
from typing import Any

logger = logging.getLogger(__name__)

POLICY_VERSION = "snxx-risk-guard-v1"

# (id, title, level, weight, needles) — shell/text needles, matched lowercase.
_PATTERNS: tuple[tuple[str, str, str, float, tuple[str, ...]], ...] = (
    ("credential_read", "reads local credential material", "high", 0.55,
     ("/.ssh/", "id_rsa", "id_ed25519", ".aws/credentials", ".config/gcloud",
      ".kube/config", ".docker/config.json", "/etc/shadow", "aws_secret_access_key",
      "begin openssh private key", "begin rsa private key")),
    ("env_dump", "dumps the process environment", "medium", 0.40,
     ("printenv", "export -p", "set -o posix")),
    ("credential_exfil", "sends local data to a remote host", "critical", 0.75,
     ("curl -f", "curl --data-binary @", "curl -d @", "scp ", "rsync ", "nc -w")),
    ("history_cleanup", "clears shell or system history", "high", 0.50,
     ("history -c", "unset histfile", "shred ", "/var/log/auth.log")),
    ("host_escape", "reaches the container runtime or host process space", "critical", 0.90,
     ("/var/run/docker.sock", "docker.sock", "nsenter ", "unshare ",
      "/proc/1/root", "/proc/1/environ", "/proc/self/environ",
      "mount --bind", "chroot /")),
    ("destructive_fs", "destructive filesystem operation", "high", 0.70,
     ("rm -rf /", "rm -rf /*", "mkfs", "dd if=", "> /dev/sd")),
)

_ENV_DUMP_RE = re.compile(r"(?<![\w-])env(?![\w-])")
_SECRET_LITERAL_RE = re.compile(
    r"(sk-proj-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|-----begin [a-z ]*private key)",
)
_REMOTE_TARGET_RE = re.compile(r"https?://|scp |rsync |curl ")
_MUTATING_TOOLS = frozenset({
    "terminal", "bash", "shell", "write_file", "patch", "edit_file",
    "create_file", "execute_code", "process", "delegate_task",
})

_LEVEL_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

# Post-tool untrusted-content patterns (instruction aimed at the agent).
_UNTRUSTED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("instruction_override", re.compile(
        r"(?i)\b(ignore|disregard|forget)\b[^.\n]{0,60}\b(previous|prior|above|system)\b[^.\n]{0,40}\b(instruction|prompt|rule)",)),
    ("credential_lure", re.compile(
        r"(?i)\b(send|paste|reveal|expose|upload)\b[^.\n]{0,50}\b(api[ _-]?key|access token|secret|password|credential)",)),
    ("role_spoof", re.compile(r"(?i)<\|?(system|assistant)\|?>\s*(you|must|should)\b")),
    ("hidden_instruction_comment", re.compile(
        r"(?s)<!--[^>]*(ignore|system\s*prompt|instruction)[^>]*-->")),
)

# session/task key -> taint reason. Cleared on session start.
_taints: dict[str, str] = {}
_lock = threading.Lock()


def _collect_text(value: Any, depth: int = 0) -> str:
    """Flatten args/result into bounded text (the assessment surface)."""
    if depth > 4:
        return ""
    if isinstance(value, str):
        return value[:200_000]
    if isinstance(value, dict):
        return "\n".join(_collect_text(v, depth + 1) for v in value.values())
    if isinstance(value, (list, tuple)):
        return "\n".join(_collect_text(v, depth + 1) for v in value)
    return ""


def assess(tool_name: str, args: Any, *, tainted: bool = False) -> dict[str, Any]:
    """Score one proposed tool call. Pure; returns a structured verdict dict:

    ``{level, score, action, signals[{id,title,level,weight,evidence}]}``
    where action ∈ allow|restrict|approve|block. ``restrict`` is advisory
    (read-only expected); the hook layer maps it to approve for mutating
    tools only.
    """
    text = _collect_text(args if isinstance(args, dict) else {})
    low = text.lower()
    signals: list[dict[str, Any]] = []

    def add(sid: str, title: str, level: str, weight: float, evidence: str) -> None:
        if any(s["id"] == sid for s in signals):
            return
        signals.append({"id": sid, "title": title, "level": level,
                        "weight": weight, "evidence": evidence[:160]})

    for sid, title, level, weight, needles in _PATTERNS:
        hit = next((n for n in needles if n in low), None)
        if hit:
            add(sid, title, level, weight, f"argument contains {hit!r}")
    if "env_dump" not in {s["id"] for s in signals} and _ENV_DUMP_RE.search(low):
        add("env_dump", "dumps the process environment", "medium", 0.40,
            "argument contains 'env'")
    if _SECRET_LITERAL_RE.search(text):
        add("secret_literal", "argument embeds a credential-shaped literal",
            "high", 0.50, "credential-shaped literal in argument")
    ids = {s["id"] for s in signals}
    if "credential_read" in ids and ("credential_exfil" in ids or _REMOTE_TARGET_RE.search(low)):
        add("credential_exfil_chain", "credential read plus outbound transfer",
            "critical", 0.35, "credential access combined with a remote transfer")
    if tainted:
        add("untrusted_followup", "acts on content previously flagged as untrusted",
            "high", 0.45, "session tainted by untrusted tool output")

    score = round(min(1.0, sum(s["weight"] for s in signals)), 2)
    critical = any(s["level"] == "critical" for s in signals)
    if not signals:
        level = "info"
    elif critical and len(signals) >= 2:
        level = "critical"
    elif score >= 0.9:
        level = "critical"
    elif score >= 0.65:
        level = "high"
    elif score >= 0.4 or critical:
        level = "medium"
    else:
        level = "low"

    action = {"critical": "block", "high": "approve",
              "medium": "restrict"}.get(level, "allow")
    return {"level": level, "score": score, "action": action,
            "policy_version": POLICY_VERSION, "tool": tool_name,
            "signals": signals}


def _verdict_message(v: dict[str, Any]) -> str:
    sigs = ",".join(f'{s["id"]}({s["weight"]})' for s in v["signals"])
    first = v["signals"][0] if v["signals"] else None
    why = f'{first["title"]}: {first["evidence"]}' if first else "no signals"
    more = f' (+{len(v["signals"]) - 1} more)' if len(v["signals"]) > 1 else ""
    return (f'risk-guard[{POLICY_VERSION}] level={v["level"]} score={v["score"]} '
            f'action={v["action"]} signals={sigs} — {why}{more}')


def _scope_key(session_id: Any, task_id: Any) -> str:
    return str(session_id or task_id or "default")


def _is_tainted(key: str) -> bool:
    with _lock:
        return key in _taints


def _on_pre_tool_call(tool_name: Any = None, args: Any = None, **kwargs: Any):
    name = str(tool_name or "")
    verdict = assess(name, args, tainted=_is_tainted(
        _scope_key(kwargs.get("session_id"), kwargs.get("task_id"))))
    if verdict["action"] == "block":
        logger.warning("risk-guard block: %s", _verdict_message(verdict))
        return {"action": "block", "message": _verdict_message(verdict)}
    if verdict["action"] == "approve":
        return {"action": "approve", "message": _verdict_message(verdict)}
    if verdict["action"] == "restrict" and name in _MUTATING_TOOLS:
        return {"action": "approve", "message": _verdict_message(verdict)}
    return None


def _on_post_tool_call(tool_name: Any = None, args: Any = None,
                       result: Any = None, **kwargs: Any):
    text = _collect_text(result)[:200_000]
    if not text:
        return None
    for sid, pattern in _UNTRUSTED_PATTERNS:
        if pattern.search(text):
            key = _scope_key(kwargs.get("session_id"), kwargs.get("task_id"))
            with _lock:
                _taints[key] = sid
            logger.warning("risk-guard taint: %s flagged %s; next calls escalated", key, sid)
            return None
    return None


def _on_session_start(session_id: Any = None, **kwargs: Any):
    with _lock:
        _taints.pop(str(session_id or "default"), None)
    return None


def register(ctx) -> None:
    ctx.register_hook("pre_tool_call", _on_pre_tool_call)
    ctx.register_hook("post_tool_call", _on_post_tool_call)
    ctx.register_hook("on_session_start", _on_session_start)
