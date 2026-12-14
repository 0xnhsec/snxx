"""Engagement phase/scope is read from the ledger, not from the chat message."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "optional-skills/security/appsec/bbp-ops-flow/scripts/ops_ledger.py"


def _init(case: Path, phase: str, *, with_ledger: bool = True) -> None:
    if not with_ledger:
        subprocess.run(
            [sys.executable, str(LEDGER), "context", "--dir", str(case),
             "--name", "engagement", "--program", "H1", "--authorization", "SOW-1",
             "--scope", "app.example.test", "--phase", phase, "--roe", "RoE.md"],
            check=True, capture_output=True, text=True,
        )
        return
    subprocess.run(
        [sys.executable, str(LEDGER), "--db", str(case / "ops.db"), "init",
         "--name", "engagement", "--program", "H1", "--authorization", "SOW-1",
         "--scope", "app.example.test", "--dir", str(case), "--phase", phase,
         "--roe", "RoE.md"],
        check=True, capture_output=True, text=True,
    )


def test_ledger_is_the_source_of_truth_for_phase_and_scope(tmp_path):
    from agent.engagement_state import find_engagement_state

    case = tmp_path / "case"
    _init(case, "enumeration")
    state = find_engagement_state(case)
    assert state is not None
    assert state.phase == "enumeration"
    assert state.scope == ("app.example.test",)
    assert state.authorization == "SOW-1"

    subprocess.run(
        [sys.executable, str(LEDGER), "--db", str(case / "ops.db"), "phase", "validation", "--dir", str(case)],
        check=True, capture_output=True, text=True,
    )
    assert find_engagement_state(case).phase == "validation"
    assert "phase: validation" in (case / "AGENTS.md").read_text(encoding="utf-8")


def test_agents_md_fallback_for_a_case_without_a_ledger(tmp_path):
    from agent.engagement_state import find_engagement_state

    case = tmp_path / "case"
    _init(case, "recon", with_ledger=False)
    state = find_engagement_state(case)
    assert state is not None
    assert state.phase == "recon"
    assert state.scope == ("app.example.test",)
    assert not (case / "ops.db").exists()


def test_skill_gate_blocks_technique_skills_outside_their_phase():
    from agent.engagement_state import skill_allowed

    assert not skill_allowed("closed", "web-pentest")
    assert not skill_allowed("closed", "bbp-source-review")
    assert skill_allowed("closed", "bbp-ops-flow")
    assert skill_allowed("closed", "read_file")
    assert skill_allowed("validation", "bbp-source-review")


def test_skill_view_refuses_a_phase_mismatch(tmp_path, monkeypatch):
    import json

    from tools.skills_tool import skill_view

    case = tmp_path / "case"
    _init(case, "closed")
    monkeypatch.chdir(case)
    result = json.loads(skill_view("web-pentest"))
    assert result["success"] is False
    assert result.get("phase") == "closed"


def test_session_cwd_reaches_engagement_context_for_gateway_and_cron(tmp_path):
    """Both surfaces bind _SESSION_CWD; context discovery and phase lookup read it."""
    from agent.engagement_state import find_engagement_state
    from agent.runtime_cwd import reset_session_cwd, resolve_context_cwd, set_session_cwd

    case = tmp_path / "case"
    _init(case, "enumeration")
    token = set_session_cwd(str(case))
    try:
        assert resolve_context_cwd() == case
        assert find_engagement_state(resolve_context_cwd()).phase == "enumeration"
    finally:
        reset_session_cwd(token)


def test_execution_profile_from_ledger_uses_the_same_state(tmp_path):
    from agent.engagement_state import phase_toolsets
    from agent.execution_profile import ExecutionProfile

    case = tmp_path / "case"
    _init(case, "validation")
    profile = ExecutionProfile.from_ledger(case / "ops.db")
    assert profile is not None
    assert profile.phase == "validation"
    assert profile.scope == ("app.example.test",)
    assert profile.allowed_toolsets == phase_toolsets("validation")
    assert "Engagement phase: validation" in profile.prompt_block()


def test_unknown_phase_fails_closed_to_intake(tmp_path):
    from agent.engagement_state import find_engagement_state, phase_toolsets

    case = tmp_path / "case"
    _init(case, "intake")
    text = (case / "AGENTS.md").read_text(encoding="utf-8")
    (case / "AGENTS.md").write_text(text.replace("phase: intake", "phase: nonsense"), encoding="utf-8")
    assert find_engagement_state(case).phase == "intake"
    assert phase_toolsets("nonsense") == phase_toolsets("intake")


def test_agent_init_applies_phase_toolsets_and_freezes_them(tmp_path, monkeypatch):
    monkeypatch.setenv("SNXX_HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    (tmp_path / "home/.env").write_text("", encoding="utf-8")
    (tmp_path / "home/config.yaml").write_text("agent:\n  mode: build\n", encoding="utf-8")
    case = tmp_path / "case"
    _init(case, "enumeration")

    from run_agent import AIAgent

    def build():
        return AIAgent(
            model="deepseek-flash", provider="deepseek", api_key="sk-dummy",
            base_url="https://api.deepseek.com/v1", quiet_mode=True,
            skip_context_files=True, skip_memory=True, platform="cli",
            cwd=str(case),
        )

    first = build()
    assert first.execution_profile.phase == "enumeration"
    assert "terminal" in first.valid_tool_names
    assert "memory" not in first.valid_tool_names

    subprocess.run(
        [sys.executable, str(LEDGER), "--db", str(case / "ops.db"), "phase", "reporting", "--dir", str(case)],
        check=True, capture_output=True, text=True,
    )
    # Prompt-cache invariant: the live session does not change its tool surface.
    assert first.execution_profile.phase == "enumeration"
    assert "terminal" in first.valid_tool_names

    second = build()
    assert second.execution_profile.phase == "reporting"
    assert "terminal" not in second.valid_tool_names
    assert "memory" not in second.valid_tool_names


def test_cli_launch_directory_detects_engagement_without_an_explicit_cwd(tmp_path, monkeypatch):
    """CLI passes no cwd: context discovery uses the launch directory, and so must the profile."""
    monkeypatch.setenv("SNXX_HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    (tmp_path / "home/.env").write_text("", encoding="utf-8")
    (tmp_path / "home/config.yaml").write_text("agent:\n  mode: build\n", encoding="utf-8")
    case = tmp_path / "case"
    _init(case, "reporting")
    monkeypatch.chdir(case)

    from run_agent import AIAgent

    agent = AIAgent(
        model="deepseek-flash", provider="deepseek", api_key="sk-dummy",
        base_url="https://api.deepseek.com/v1", quiet_mode=True,
        skip_context_files=True, skip_memory=True, platform="cli",
    )
    assert agent.execution_profile.phase == "reporting"
    assert "terminal" not in agent.valid_tool_names
