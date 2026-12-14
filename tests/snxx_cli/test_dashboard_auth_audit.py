"""Audit log for dashboard-auth events.

Profile-aware location: ``$SNXX_HOME/logs/dashboard-auth.log``.
Format: one JSON object per line. Token-like kwargs are dropped before
serialisation so we never leak refresh tokens or JWTs to disk.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from snxx_cli.dashboard_auth.audit import audit_log, AuditEvent


@pytest.fixture
def profile_home(tmp_path, monkeypatch):
    """Redirect $SNXX_HOME and ~ to a tmp dir for the duration of the test."""
    home = tmp_path / ".snxx"
    home.mkdir()
    monkeypatch.setenv("SNXX_HOME", str(home))
    # Some code paths fall back to Path.home() — patch that too.
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    return home


@pytest.mark.parametrize("non_native", [False, True])
def test_audit_bounds_string_values(profile_home: Path, non_native: bool) -> None:
    oversized = 'value"\n' * 1000
    audit_log(
        AuditEvent.LOGIN_FAILURE, provider=oversized,
        details={"values": [oversized]}, extra=Path(oversized) if non_native else oversized,
        reason="invalid_credentials", attempts=3, allowed=False,
        access_token=oversized,
    )
    lines = (profile_home / "logs" / "dashboard-auth.log").read_text().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    for value in (entry["provider"], entry["details"]["values"][0], entry["extra"]):
        assert len(value) <= 256
        assert value.endswith("...[truncated]")
    assert oversized.startswith(entry["provider"].removesuffix("...[truncated]"))
    assert entry["reason"] == "invalid_credentials"
    assert entry["attempts"] == 3
    assert entry["allowed"] is False
    assert "access_token" not in entry




def test_audit_rotates_when_over_max_bytes(profile_home, monkeypatch):
    """Rotation is bounded: at most ``_BACKUP_COUNT`` ``.N`` files, current log under the cap."""
    import snxx_cli.dashboard_auth.audit as audit_module

    monkeypatch.setattr(audit_module, "_MAX_BYTES", 2000)
    monkeypatch.setattr(audit_module, "_BACKUP_COUNT", 3)

    for i in range(500):
        audit_log(AuditEvent.LOGIN_START, provider="x" * 50, i=i)

    logs = profile_home / "logs"
    assert (logs / "dashboard-auth.log").exists()
    for i in (1, 2, 3):
        assert (logs / f"dashboard-auth.log.{i}").exists()
    assert not (logs / "dashboard-auth.log.4").exists()
    assert (logs / "dashboard-auth.log").stat().st_size < 2000








