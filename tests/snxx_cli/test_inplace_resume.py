"""``snxx`` in a directory continues that directory's chat (OpenCode-style).

The classic CLI resumed only on an explicit ``-c`` / ``--resume``; a bare
``snxx`` always started a new session, so a directory's conversation was one
flag away from being lost. Now a bare launch in a workspace that already has a
session continues it — scoped to the workspace (git repo root, else the
directory), never another project's session.

Contract:
- plain ``snxx``          -> the workspace's most recent session (if any)
- ``--new``               -> no resume (a fresh session in this directory)
- ``--resume`` / ``-c``   -> explicit wins
- one-shot (``-z``)       -> its own thing (no implicit resume)
- the TUI                -> unchanged (it owns its session flow)
"""

from __future__ import annotations

import types

import pytest

import snxx_cli.main as main_mod


def _args(**overrides):
    args = types.SimpleNamespace(
        resume=None,
        continue_last=None,
        new_session=False,
        oneshot=None,
        query=None,
        in_dir=None,
        no_restore_cwd=True,
    )
    for key, value in overrides.items():
        setattr(args, key, value)

    return args


@pytest.fixture
def workspace_session(monkeypatch):
    """The workspace's most recent session id (the lookup the launcher does)."""
    seen: list[str] = []

    def _fake(source: str = "cli") -> str:
        seen.append(source)

        return "local-workspace-session"

    monkeypatch.setattr(main_mod, "_latest_workspace_session_id", _fake)

    return seen


def test_plain_launch_resumes_the_workspace_session(workspace_session):
    args = _args()

    main_mod._resolve_chat_session_args(args, use_tui=False)

    assert args.resume == "local-workspace-session"


def test_new_flag_opts_out(workspace_session):
    args = _args(new_session=True)

    main_mod._resolve_chat_session_args(args, use_tui=False)

    assert args.resume is None


def test_explicit_resume_wins(workspace_session):
    args = _args(resume="local-explicit")

    main_mod._resolve_chat_session_args(args, use_tui=False)

    assert args.resume == "local-explicit"


def test_one_shot_run_does_not_implicitly_resume(workspace_session):
    args = _args(oneshot="hello")

    main_mod._resolve_chat_session_args(args, use_tui=False)

    assert args.resume is None


def test_tui_keeps_its_own_session_flow(workspace_session):
    """The TUI resolves its own session (the gateway's session.create/resume)."""
    args = _args()

    main_mod._resolve_chat_session_args(args, use_tui=True)

    assert args.resume is None


def test_workspace_lookup_never_falls_back_to_another_directory(monkeypatch):
    """The in-place resume is workspace-scoped: no global MRU fallback."""
    searched: list[dict] = []

    class _Reader:
        """Stands in for the SurfaceLabelReader the CLI queries."""

        def search_sessions(self, **kwargs):
            searched.append(kwargs)

            return []

    monkeypatch.setattr(main_mod, "_session_db", lambda: _Ctx(_Reader()))
    monkeypatch.setattr(main_mod, "_resolve_workspace_key", lambda: "/work/project")

    assert main_mod._latest_workspace_session_id() is None
    assert searched and searched[0].get("workspace_key") == "/work/project"
    # No unscoped lookup happened.
    assert all("workspace_key" in kwargs for kwargs in searched)


def test_the_new_flag_is_reachable_on_both_entry_points():
    """``snxx --new`` and ``snxx chat --new`` both reach the launcher."""
    from snxx_cli._parser import build_top_level_parser

    parser, _subparsers, _chat_parser = build_top_level_parser()

    assert parser.parse_args(["--new"]).new_session is True
    assert parser.parse_args(["chat", "--new"]).new_session is True
    # Absent: the attribute is simply not set (the chat parser uses SUPPRESS).
    assert getattr(parser.parse_args(["chat"]), "new_session", False) is False


class _Ctx:
    def __init__(self, value):
        self._value = value

    def __enter__(self):
        return self._value

    def __exit__(self, *_exc):
        return False
