"""``session.most_recent`` scopes to the requested directory's workspace.

The TUI's startup resume asks for "the most recent session"; with a ``cwd``
the answer is that directory's own session (git repo root, else the directory),
so launching in a project never lands on another project's conversation.
"""
from __future__ import annotations

import threading
import types

import pytest


@pytest.fixture
def homes(tmp_path, monkeypatch):
    from tui_gateway import server

    launch = tmp_path / "root"
    launch.mkdir(parents=True)
    monkeypatch.setenv("SNXX_HOME", str(launch))
    monkeypatch.setattr(server, "_snxx_home", launch)
    monkeypatch.setattr(server, "_db", None)

    return server, launch


def _call(server, method, params, monkeypatch):
    from gateway.runtime_bootstrap import _PURPOSE_CAPABILITIES
    from tui_gateway.ws_legacy_fallback import dispatch_legacy

    actor = types.SimpleNamespace(capabilities=frozenset(_PURPOSE_CAPABILITIES["interactive"]),
                                  profile_id="default")
    written, done = [], threading.Event()
    transport = types.SimpleNamespace(write=lambda frame: written.append(frame) or done.set() or True)
    reply = dispatch_legacy(server, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                            transport, actor)

    return reply if reply is not None else (done.wait(10) and written[0])


def _session(server, sid, source, cwd, *, messages=1):
    """A session row; ``messages`` defaults to one real turn because the most_recent
    lookup only answers with actual conversations (trash history is never the answer)."""
    from snxx_state import SessionDB

    with SessionDB(server._snxx_home / "state.db") as db:
        db.create_session(sid, source, cwd=cwd)
        for i in range(messages):
            db.append_message(sid, "user", f"message {i} for {sid}")


def test_cwd_scopes_the_lookup_to_that_workspace(homes, monkeypatch):
    server, _launch = homes
    _session(server, "ws-a", "cli", "/work/project-a")
    _session(server, "ws-b", "cli", "/work/project-b")

    monkeypatch.setattr(
        "snxx_cli.workspace_key.workspace_key_for_cwd",
        lambda cwd: str(cwd) if cwd else None,
    )

    result = _call(server, "session.most_recent", {"cwd": "/work/project-b"}, monkeypatch)["result"]

    assert result["session_id"] == "ws-b", result


def test_most_recent_skips_trash_in_the_workspace(homes, monkeypatch):
    """A zero-message row is not "this directory's chat": opening ``snxx``/the TUI in a
    directory and leaving without a turn leaves trash behind, and the in-place resume must
    not hand it back ("no messages, starting fresh"). A newer trash row in the workspace
    hides nothing; only a real conversation counts."""
    server, _launch = homes
    _session(server, "ws-a", "cli", "/work/project-a")
    _session(server, "ws-empty", "cli", "/work/project-a", messages=0)

    monkeypatch.setattr(
        "snxx_cli.workspace_key.workspace_key_for_cwd",
        lambda cwd: str(cwd) if cwd else None,
    )

    result = _call(server, "session.most_recent", {"cwd": "/work/project-a"}, monkeypatch)["result"]

    assert result["session_id"] == "ws-a", result

    # A workspace holding ONLY trash has no in-place resume at all.
    _session(server, "ws-only-trash", "cli", "/work/only-trash", messages=0)
    result = _call(server, "session.most_recent", {"cwd": "/work/only-trash"}, monkeypatch)["result"]
    assert result["session_id"] is None, result


def test_without_cwd_the_lookup_stays_global(homes, monkeypatch):
    server, _launch = homes
    _session(server, "ws-a", "cli", "/work/project-a")
    _session(server, "ws-b", "cli", "/work/project-b")

    result = _call(server, "session.most_recent", {}, monkeypatch)["result"]

    assert result["session_id"] in {"ws-a", "ws-b"}


def test_no_session_in_the_workspace_reports_none(homes, monkeypatch):
    server, _launch = homes
    _session(server, "ws-a", "cli", "/work/project-a")

    monkeypatch.setattr(
        "snxx_cli.workspace_key.workspace_key_for_cwd",
        lambda cwd: str(cwd) if cwd else None,
    )

    result = _call(server, "session.most_recent", {"cwd": "/work/other"}, monkeypatch)["result"]

    assert result["session_id"] is None
