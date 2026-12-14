"""``/resume`` lists REAL conversations, not trash history.

The user's shape: open ``snxx`` in a directory, close it, repeat, never say anything. Every
run leaves a zero-message row behind, and those rows are the NEWEST rows in the store — so a
resume picker that sorts by recency fills up with untitled, empty-preview trash and the real
conversations never show. On this deployment the real ones are gateway-local rows that carry no
creator stamp at all, which the surface filter used to hide completely: the picker could only
ever offer rows that had nothing to resume ("no messages, starting fresh").

Contract:
- a row without a turn is trash: it never appears, and no number selects it;
- a real conversation appears whatever created it (this deployment stamps no creator);
- the row shows the conversation's own text, so the list can be skimmed before resuming;
- a numbered ``/resume <n>`` resolves inside the list the user just saw;
- a compressed conversation stays resumable: compression moves the transcript into the
  continuation, so the parent carries no count of its own yet is not trash.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from snxx_cli.gateway_session_store import SurfaceLabelReader
from snxx_state import SessionDB


def _conversation(db: SessionDB, sid: str, source: str, *, text: str | None = None,
                  started: float = 0.0, title: str | None = None,
                  created_source: str | None = None) -> None:
    """A session row with an explicit timeline so the MRU order is deterministic.

    ``created_source`` overrides the creator stamp: this deployment writes none, so its rows
    carry the storage label or the guard's 'unknown' placeholder."""
    db.create_session(sid, source=source)
    if text is not None:
        db.append_message(sid, "user", text)
    if title:
        db.set_session_title(sid, title)
    with db._lock:
        db._conn.execute("UPDATE sessions SET started_at=? WHERE id=?", (started, sid))
        if created_source is not None:
            db._conn.execute(
                "UPDATE sessions SET created_source=? WHERE id=?", (created_source, sid))
        db._conn.commit()


def _host(db: SessionDB):
    """The in-chat surface's view of the store: the CLI reads through ``SurfaceLabelReader``.

    Both mixins live on one object in production (``SnxxCLI``); the numbered pick resolves
    through the very listing the table was rendered from, so both are bound here."""
    from snxx_cli.cli_commands_mixin import CLICommandsMixin
    from snxx_cli.cli_session_mixin import CLISessionMixin

    reader = SurfaceLabelReader(db)
    host = SimpleNamespace(_session_db=reader, session_id="current-session")
    host._list_recent_sessions = (
        lambda limit=10: CLISessionMixin._list_recent_sessions(host, limit=limit))
    return host


def _listed(db: SessionDB) -> list[dict]:
    from snxx_cli.cli_session_mixin import CLISessionMixin

    return CLISessionMixin._list_recent_sessions(_host(db), limit=10)


@pytest.fixture
def store(tmp_path):
    db = SessionDB(db_path=tmp_path / "state.db")
    try:
        yield db
    finally:
        db.close()


def test_trash_history_never_appears_in_the_resume_list(store):
    """Zero-message rows are the newest rows in a store whose user opens and closes chats.

    They are not conversations, so they must not be offered — neither the CLI-labelled ones
    nor the gateway-local ones this deployment writes (no creator stamp)."""
    _conversation(store, "trash_cli", "cli", started=9_000.0)
    _conversation(store, "trash_local", "local", started=9_500.0)
    _conversation(store, "trash_unknown", "local", started=9_600.0, created_source="unknown")
    _conversation(store, "real_cli", "cli", text="ping", started=1_000.0)
    _conversation(store, "real_local", "local", text="solve the fib pwn", started=2_000.0)
    _conversation(store, "real_unknown", "local", text="the writeup", started=3_000.0,
                  created_source="unknown")

    listed = _listed(store)

    assert [row["id"] for row in listed] == ["real_unknown", "real_local", "real_cli"]
    assert all((row.get("message_count") or 0) > 0 for row in listed)


def test_the_list_shows_the_conversation_itself(store):
    """The list is skimmed before resuming: it must carry the title and the dialog text."""
    _conversation(store, "real_local", "local", text="solve the fib pwn and write it up",
                  started=2_000.0, title="Solve CTF fib bin writeup")

    listed = _listed(store)

    assert len(listed) == 1
    row = listed[0]
    assert row["title"] == "Solve CTF fib bin writeup"
    assert "solve the fib pwn" in (row.get("preview") or "")


def test_a_numbered_resume_resolves_inside_the_shown_list(store):
    """``/resume 1`` must be the first row of the table the user just saw — not a trash row
    that used to sit above it."""
    from snxx_cli.cli_commands_mixin import CLICommandsMixin
    from snxx_cli.cli_session_mixin import CLISessionMixin

    _conversation(store, "trash_cli", "cli", started=9_000.0)
    _conversation(store, "real_cli", "cli", text="the real conversation", started=1_000.0)

    host = _host(store)
    shown = [row["id"] for row in CLISessionMixin._list_recent_sessions(host, limit=10)]
    assert shown == ["real_cli"]

    target_id, meta = CLICommandsMixin._resolve_resume_target(host, "1")

    assert target_id == "real_cli"
    assert meta["id"] == "real_cli"


def test_a_compressed_conversation_is_not_trash(store):
    """Compression forks the transcript into a continuation; the parent keeps no count of its
    own, but the conversation is real and must stay resumable (the picker shows its tip)."""
    _conversation(store, "compressed", "local", started=1_000.0)
    store.create_session("compressed_child", source="local")
    store.append_message("compressed_child", "user", "the compressed transcript")
    with store._lock:
        store._conn.execute(
            "UPDATE sessions SET ended_at=?, end_reason='compression', message_count=0 WHERE id=?",
            (2_000.0, "compressed"))
        store._conn.execute(
            "UPDATE sessions SET parent_session_id=? WHERE id=?",
            ("compressed", "compressed_child"))
        store._conn.commit()

    listed = _listed(store)

    # The chain is listed as its live tip — the row that holds the transcript.
    assert [row["id"] for row in listed] == ["compressed_child"]


def test_internal_runs_stay_out_of_the_list(store):
    """A worker's own transcript is not a conversation the user chats with."""
    _conversation(store, "worker", "kanban", text="worker turn", started=5_000.0)
    _conversation(store, "real_cli", "cli", text="mine", started=1_000.0)

    listed = _listed(store)

    assert [row["id"] for row in listed] == ["real_cli"]
