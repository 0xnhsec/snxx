"""Tests for the configurable default interface (cli vs tui).

Bare interactive ``snxx`` / ``snxx chat`` launches the Ink TUI by default;
users can set ``display.interface: cli`` in config.yaml to restore the classic
prompt_toolkit REPL. Explicit flags always win:

    --cli                forces the classic REPL (highest precedence)
    --tui                forces the TUI
    (no TTY)             forces the classic REPL — ambient prefs don't apply
    SNXX_TUI=1         the env default
    display.interface    the configured default (shipped default: tui)
    (unset)              tui for interactive launches

The no-TTY gate exists because ambient TUI preferences must never hijack
non-interactive invocations: kanban workers / cron / pipelines run
``snxx … chat -q`` on a pipe, and the TUI's no-TTY bail-out exits 0
without doing the work (a kanban worker then dies with "protocol
violation" on every attempt).

These tests pin that precedence at every layer that makes the decision:

  * ``_resolve_use_tui(args)``  — the canonical args-aware resolver used by
    ``cmd_chat`` and the fast-TUI path.
  * ``_wants_tui_early(argv)``  — the dependency-free early resolver used by
    mouse-residue suppression and the fast paths, before argparse and
    ``snxx_cli.config`` are importable.
  * the argument parser   — both ``--cli`` and ``--tui`` parse at the top
    level and under the ``chat`` subcommand and are relaunch-inherited.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from snxx_cli import main as m


@pytest.fixture(autouse=True)
def _reset_early_cache(monkeypatch):
    # The early resolver memoizes the config read; clear it so each test sees
    # a fresh value, and make sure no stray SNXX_TUI leaks in.
    monkeypatch.setattr(m, "_EARLY_INTERFACE_CACHE", None)
    monkeypatch.delenv("SNXX_TUI", raising=False)
    yield
    monkeypatch.setattr(m, "_EARLY_INTERFACE_CACHE", None)


def _args(**kw):
    kw.setdefault("cli", False)
    kw.setdefault("tui", False)
    return SimpleNamespace(**kw)


def _fake_tty(monkeypatch, interactive: bool):
    """Pin stdin/stdout TTY-ness — pytest's capture is never a real TTY."""
    import sys as _sys

    monkeypatch.setattr(_sys.stdin, "isatty", lambda: interactive, raising=False)
    monkeypatch.setattr(_sys.stdout, "isatty", lambda: interactive, raising=False)


def _patch_config(monkeypatch, interface):
    import snxx_cli.config as cfg

    monkeypatch.setattr(
        cfg, "load_config", lambda: {"display": {"interface": interface}}
    )


# ---------------------------------------------------------------------------
# _resolve_use_tui — args-aware resolver
# ---------------------------------------------------------------------------
class TestResolveUseTui:
    def test_cli_flag_beats_config_tui(self, monkeypatch):
        _patch_config(monkeypatch, "tui")
        assert m._resolve_use_tui(_args(cli=True)) is False


    def test_bare_interactive_defaults_to_tui(self, monkeypatch):
        import snxx_cli.config as cfg

        _fake_tty(monkeypatch, True)
        monkeypatch.setattr(cfg, "load_config", dict)
        assert m._resolve_use_tui(_args()) is True


    def test_load_config_failure_falls_back_to_cli(self, monkeypatch):
        import snxx_cli.config as cfg

        def boom():
            raise RuntimeError("config unreadable")

        monkeypatch.setattr(cfg, "load_config", boom)
        _fake_tty(monkeypatch, True)
        assert m._resolve_use_tui(_args()) is False

    # ── the no-TTY gate: ambient prefs never hijack non-interactive runs ────

    def test_non_tty_never_launches_tui_even_with_tui_config(self, monkeypatch):
        _patch_config(monkeypatch, "tui")
        _fake_tty(monkeypatch, False)
        assert m._resolve_use_tui(_args()) is False

    def test_non_tty_overrides_snxx_tui_env(self, monkeypatch):
        _patch_config(monkeypatch, "tui")
        _fake_tty(monkeypatch, False)
        monkeypatch.setenv("SNXX_TUI", "1")
        assert m._resolve_use_tui(_args()) is False


# ---------------------------------------------------------------------------
# _wants_tui_early — dependency-free early resolver
# ---------------------------------------------------------------------------
class TestWantsTuiEarly:
    @pytest.fixture
    def home_with_interface(self, tmp_path, monkeypatch):
        def _make(interface):
            (tmp_path / "config.yaml").write_text(
                f"display:\n  interface: {interface}\n"
            )
            monkeypatch.setenv("SNXX_HOME", str(tmp_path))
            monkeypatch.setattr(m, "_EARLY_INTERFACE_CACHE", None)

        return _make


    def test_config_cli_bare_argv(self, home_with_interface, monkeypatch):
        home_with_interface("cli")
        _fake_tty(monkeypatch, True)
        assert m._wants_tui_early([]) is False

    def test_config_tui_bare_argv(self, home_with_interface, monkeypatch):
        home_with_interface("tui")
        _fake_tty(monkeypatch, True)
        assert m._wants_tui_early([]) is True

    def test_missing_config_defaults_to_tui(self, tmp_path, monkeypatch):
        # SNXX_HOME points at an empty dir — no config.yaml: shipped default is tui.
        monkeypatch.setenv("SNXX_HOME", str(tmp_path))
        monkeypatch.setattr(m, "_EARLY_INTERFACE_CACHE", None)
        _fake_tty(monkeypatch, True)
        assert m._wants_tui_early([]) is True

    def test_missing_config_still_classic_without_tty(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SNXX_HOME", str(tmp_path))
        monkeypatch.setattr(m, "_EARLY_INTERFACE_CACHE", None)
        _fake_tty(monkeypatch, False)
        assert m._wants_tui_early([]) is False

    def test_unreadable_config_defaults_to_cli(self, tmp_path, monkeypatch):
        # Garbage YAML must not crash the hot path; falls back to cli.
        (tmp_path / "config.yaml").write_text("this: : : not valid yaml\n")
        monkeypatch.setenv("SNXX_HOME", str(tmp_path))
        monkeypatch.setattr(m, "_EARLY_INTERFACE_CACHE", None)
        _fake_tty(monkeypatch, True)
        assert m._wants_tui_early([]) is False

    # REGRESSION (#116902): mouse-residue suppression reads the interface
    # before `_apply_profile_override()` sets SNXX_HOME, so a cache that
    # ignored the home answered every later caller with the DEFAULT home's
    # interface — `snxx -p <name>` booted the wrong one.
    def test_reread_after_the_profile_rehomes_the_process(self, tmp_path, monkeypatch):
        default_home = tmp_path / "default"
        profile_home = tmp_path / "profiles" / "coder"
        for home, interface in ((default_home, "cli"), (profile_home, "tui")):
            home.mkdir(parents=True)
            (home / "config.yaml").write_text(
                f"display:\n  interface: {interface}\n"
            )

        # The import-time read, on the home the process starts in.
        _fake_tty(monkeypatch, True)
        monkeypatch.setenv("SNXX_HOME", str(default_home))
        m._suppress_mouse_residue_early()
        assert m._config_default_interface_early() == "cli"

        # What `-p coder` does, after that read already happened.
        monkeypatch.setenv("SNXX_HOME", str(profile_home))
        assert m._config_default_interface_early() == "tui"
        assert m._wants_tui_early([]) is True



# ---------------------------------------------------------------------------
# argument parser — flags exist at both levels and are relaunch-inherited
# ---------------------------------------------------------------------------
class TestParserFlags:
    def _parser(self):
        from snxx_cli._parser import build_top_level_parser

        parser, _subparsers, _chat = build_top_level_parser()
        return parser

    def test_top_level_cli_flag(self):
        args = self._parser().parse_args(["--cli"])
        assert args.cli is True and args.tui is False


    def test_chat_subcommand_tui_flag(self):
        args = self._parser().parse_args(["chat", "--tui"])
        assert args.tui is True

    def test_native_flag_at_both_parser_levels(self):
        parser = self._parser()
        assert parser.parse_args(["--native"]).tui_native is True
        assert parser.parse_args(["chat", "--tui-native"]).tui_native is True

    def test_cli_and_tui_are_relaunch_inherited(self):
        from snxx_cli.relaunch import _INHERITED_FLAGS_TABLE

        inherited = {flag for flag, _takes_value in _INHERITED_FLAGS_TABLE}
        assert "--cli" in inherited
        assert "--tui" in inherited

    def test_native_flag_is_relaunch_inherited(self):
        from snxx_cli.relaunch import _INHERITED_FLAGS_TABLE

        inherited = {flag for flag, _takes_value in _INHERITED_FLAGS_TABLE}
        assert "--native" in inherited
        assert "--tui-native" in inherited


# ---------------------------------------------------------------------------
# config default — shipped default is the interactive TUI
# ---------------------------------------------------------------------------
class TestShippedDefault:
    def test_config_defaults_interface_is_tui(self):
        from snxx_cli.config_defaults import DEFAULT_CONFIG

        assert DEFAULT_CONFIG["display"]["interface"] == "tui"
