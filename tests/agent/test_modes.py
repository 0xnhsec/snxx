"""Agent modes (`/switch`): plan removes mutating write tools, build is the untouched default,
redwolf adds the red-team stable block. The mode is frozen at init; the next session applies it."""

from agent.modes import (
    DEFAULT_MODE,
    MODES,
    mode_is_read_only,
    mode_prompt,
    mode_tool_drops,
    normalize_mode,
)
from agent.tool_policy import READ_ONLY_TOOLS, filter_read_only_tools


class TestModeRegistry:
    def test_unknown_and_empty_fall_back_to_build(self):
        assert DEFAULT_MODE == "build"
        assert normalize_mode("nope") == "build"
        assert normalize_mode(None) == "build"

    def test_names_are_case_insensitive(self):
        assert normalize_mode("PLAN") == "plan"
        assert normalize_mode(" RedWolf ") == "redwolf"

    def test_build_carries_no_prompt_no_drops_and_is_not_read_only(self):
        assert mode_prompt("build") == ""
        assert mode_tool_drops("build") == frozenset()
        assert not mode_is_read_only("build")

    def test_plan_is_read_only_and_keeps_explicit_write_drops(self):
        drops = mode_tool_drops("plan")
        assert {"write_file", "patch", "skill_manage"} <= drops
        assert "read_file" not in drops
        assert "terminal" not in drops
        assert mode_is_read_only("plan")

    def test_redwolf_keeps_the_full_tool_surface(self):
        assert mode_tool_drops("redwolf") == frozenset()
        assert not mode_is_read_only("redwolf")
        assert mode_prompt("redwolf").strip()

    def test_every_mode_has_display_metadata(self):
        for name, spec in MODES.items():
            assert spec.name == name and spec.label and spec.summary

    def test_read_only_allowlist_excludes_known_mutators_and_bridge_execution(self):
        assert {"read_file", "search_files", "web_search", "browser_snapshot"} <= READ_ONLY_TOOLS
        assert {
            "terminal",
            "execute_code",
            "write_file",
            "patch",
            "skill_manage",
            "browser_exec",
            "browser_click",
            "browser_type",
            "browser_console",
            "delegate_task",
            "memory",
            "tool_call",
            "cronjob_manage",
            "process_manage",
        }.isdisjoint(READ_ONLY_TOOLS)

        tools = [
            {"type": "function", "function": {"name": name}}
            for name in ("read_file", "terminal", "browser_exec", "tool_call")
        ]
        assert [t["function"]["name"] for t in filter_read_only_tools(tools)] == ["read_file"]


class TestModeAppliesAtAgentInit:
    def _agent(self, tmp_path, monkeypatch, mode: str, *, dry_run: bool = False):
        monkeypatch.setenv("SNXX_HOME", str(tmp_path))
        (tmp_path / ".env").write_text("", encoding="utf-8")
        lines = ["agent:", f"  mode: {mode}"]
        if dry_run:
            lines += ["  execution_profile:", "    dry_run: true"]
        (tmp_path / "config.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        from run_agent import AIAgent

        return AIAgent(
            model="deepseek-flash", provider="deepseek", api_key="sk-dummy",
            base_url="https://api.deepseek.com/v1", quiet_mode=True,
            skip_context_files=True, skip_memory=True, platform="cli",
        )

    def test_plan_mode_freezes_a_read_only_tool_surface_and_adds_prompt(self, tmp_path, monkeypatch):
        agent = self._agent(tmp_path, monkeypatch, "plan")
        assert agent.mode == "plan"
        assert {
            "terminal",
            "execute_code",
            "browser_exec",
            "browser_click",
            "delegate_task",
            "memory",
            "tool_call",
            "write_file",
            "patch",
        }.isdisjoint(agent.valid_tool_names)
        assert "read_file" in agent.valid_tool_names
        assert "Mode: Plan" in agent._build_system_prompt()

    def test_dry_run_profile_freezes_a_read_only_tool_surface(self, tmp_path, monkeypatch):
        agent = self._agent(tmp_path, monkeypatch, "build", dry_run=True)
        assert agent.execution_profile.dry_run
        assert {
            "terminal",
            "execute_code",
            "browser_exec",
            "browser_click",
            "delegate_task",
            "memory",
            "tool_call",
            "write_file",
            "patch",
        }.isdisjoint(agent.valid_tool_names)
        assert "read_file" in agent.valid_tool_names

    def test_build_mode_keeps_write_tools_and_no_mode_block(self, tmp_path, monkeypatch):
        agent = self._agent(tmp_path, monkeypatch, "build")
        assert agent.mode == "build"
        assert "write_file" in agent.valid_tool_names
        assert "Mode: Plan" not in agent._build_system_prompt()
