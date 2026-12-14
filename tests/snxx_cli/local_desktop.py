"""Shared test helpers for the local-desktop surface.

The desktop spawns a backend on this machine; a test that needs that shape
(a local spawn's credential, the dashboard session token) sets it here instead of
copying the env contract into every file.
"""

from __future__ import annotations


def as_local_desktop_backend(monkeypatch) -> None:
    """This process is the backend the desktop spawned on this machine (the local spawn's credential)."""
    monkeypatch.setenv("SNXX_DESKTOP", "1")
    monkeypatch.setenv("SNXX_DASHBOARD_SESSION_TOKEN", "test-spawn-token")
