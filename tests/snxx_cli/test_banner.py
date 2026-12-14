"""Tests for banner toolset name normalization and skin color usage."""

from unittest.mock import patch

from rich.console import Console

from snxx_cli import banner
import model_tools
import tools.mcp_tool_discovery

def test_banner_snapshot_accepts_bom_without_weakening_freshness(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("SNXX_HOME", str(tmp_path))
    monkeypatch.setattr(banner, "get_available_skills", lambda: {"notes": ["café"]})
    tools = [{"function": {"name": "read_file"}}]
    banner.save_banner_snapshot(tools, ["file"], {}, {"read_file": "file"})
    path = banner._banner_snapshot_path()
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    expected = json.loads(raw)
    path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8-sig")
    assert banner.load_banner_snapshot(["file"]) == expected
    assert banner.load_banner_snapshot(["web"]) is None
    (tmp_path / "config.yaml").write_text("display: {skin: mono}", encoding="utf-8")
    assert banner.load_banner_snapshot(["file"]) is None

def test_cprint_falls_back_to_plain_print_when_prompt_toolkit_has_no_console(capsys):
    with patch(
        "prompt_toolkit.print_formatted_text",
        side_effect=RuntimeError("no console screen buffer"),
    ):
        banner.cprint("fallback text")

    assert capsys.readouterr().out == "fallback text\n"

def test_empty_model_shows_no_model_configured(tmp_path, monkeypatch):
    """The banner prints before credentials resolve; with no model it says so rather than guessing."""
    monkeypatch.setenv("SNXX_HOME", str(tmp_path / ".snxx"))
    (tmp_path / ".snxx").mkdir()
    with (
        patch.object(model_tools, "check_tool_availability", return_value=([], [])),
        patch.object(banner, "get_available_skills", return_value={}),
        patch.object(tools.mcp_tool_discovery, "get_mcp_status", return_value=[]),
    ):
        console = Console(record=True, force_terminal=False, color_system=None, width=160)
        banner.build_welcome_banner(console=console, model="", cwd="/tmp/project", tools=[],
                                    enabled_toolsets=[], provider="auto")
    assert "no model configured" in console.export_text()


def test_build_welcome_banner_does_not_center_pad_hero_art():
    """A braille hero relies on its own U+2800 padding for symmetry; Rich centering inserts
    ASCII spaces around the left column and distorts the silhouette (#9879). The hero line
    must start flush at the column start."""
    import io
    from types import SimpleNamespace

    # The real SkinConfig answers color lookups; the fake skin needs the same seam
    # now that the wordmark prints in any terminal wide enough for it.
    skin = SimpleNamespace(
        banner_hero="[green]\u2800X[/]", banner_logo="",
        get_color=lambda key, default="": default)
    buf = io.StringIO()
    with (
        patch.object(model_tools, "check_tool_availability", return_value=([], [])),
        patch.object(banner, "get_available_skills", return_value={}),
        patch.object(tools.mcp_tool_discovery, "get_mcp_status", return_value=[]),
        patch.object(banner, "_active_skin", return_value=skin),
    ):
        console = Console(file=buf, force_terminal=False, color_system=None, width=80)
        banner.build_welcome_banner(console=console, model="m", cwd="/tmp", tools=[],
                                    get_toolset_for_tool=lambda _: None)

    hero_line = next(line for line in buf.getvalue().splitlines() if "\u2800X" in line)
    assert hero_line.startswith("\u2502  \u2800X"), repr(hero_line)


def test_banner_version_label_reads_local_identity_live(tmp_path, monkeypatch):
    """Standalone regression for the removed GitHub update banner: the title names the install
    channel and the checkout's own HEAD, read live from a local ``git rev-parse`` — never a
    baked-in upstream comparison and never the network. The plain base stays for ``main``."""
    from snxx_cli import banner, config, source_check, steward, update_channel

    monkeypatch.setattr(steward, "read_install_stamp", lambda _root: {})
    monkeypatch.setattr(config, "get_project_root", lambda: tmp_path)
    monkeypatch.setattr(config, "load_config", dict)
    calls = []
    monkeypatch.setattr(
        source_check, "_git_stdout",
        lambda args, *, cwd, **kw: calls.append(args) or "a1b2c3d4e5f60718293a4b5c6d7e8f90",
    )
    base = f"Snxx Agent v{banner.get_version_info().derived_version} ({banner.RELEASE_DATE})"

    monkeypatch.setattr(update_channel, "resolve_update_channel", lambda _cfg, _root: "stable")
    assert banner.format_banner_version_label() == f"{base} · stable · local a1b2c3d4e5f6"
    assert calls == [["rev-parse", "HEAD"]]

    calls.clear()
    monkeypatch.setattr(update_channel, "resolve_update_channel", lambda _cfg, _root: "main")
    assert banner.format_banner_version_label() == base
    assert calls == []
