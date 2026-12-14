"""Gateway ``/tokens``: the complete token/cost ledger over a messaging surface.

The report itself is the shared ``snxx tokens`` document; what this file pins is the gateway
edges — arg parsing, the per-chat ``session`` scope, and (the invariant that matters under
multiplex) that the report is built against the profile serving the chat, never the launch home.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from gateway.config import Platform
from snxx_state import SessionDB


def _runner(*, multiplex=False):
    from gateway.run import GatewayRunner

    runner = object.__new__(GatewayRunner)
    runner.config = SimpleNamespace(multiplex_profiles=multiplex)
    # ``async_session_store`` is a property over ``session_store``; a facade whose ``_store``
    # matches the runner's ``None`` store is returned as-is.
    runner.session_store = None
    runner._async_session_store = SimpleNamespace(
        _store=None,
        get_or_create_session=AsyncMock(return_value=SimpleNamespace(session_id="sess-1")))
    runner._resolve_profile_home_for_source = lambda source: None

    async def _run(fn, *args):
        return fn(*args)
    runner._run_in_executor_with_context = _run
    return runner


def _event(args=""):
    event = SimpleNamespace(source=SimpleNamespace(platform=Platform.TELEGRAM, chat_id="c"))
    event.get_command_args = lambda: args
    return event


def _seed(db_path, session_id, *, input_tokens, output_tokens):
    db = SessionDB(db_path)
    db.create_session(session_id, "telegram", model="m")
    db.update_token_counts(session_id, input_tokens=input_tokens, output_tokens=output_tokens,
                           model="m", api_call_count=1)
    db.close()


def _launch_db():
    from snxx_constants import get_snxx_home
    return get_snxx_home() / "state.db"


def test_tokens_command_prints_the_shared_report(tmp_path):
    _seed(_launch_db(), "s1", input_tokens=100, output_tokens=50)
    runner = _runner()

    result = asyncio.run(runner._handle_tokens_command(_event()))

    assert "Tokens — all sessions" in result
    assert "150" in result and "sessionless ledger" in result


def test_tokens_command_session_scope_uses_this_chats_session(tmp_path):
    _seed(_launch_db(), "sess-1", input_tokens=700, output_tokens=300)
    runner = _runner()

    result = asyncio.run(runner._handle_tokens_command(_event("session --top 3")))

    assert "Tokens — session sess-1" in result
    assert "1.0k" in result


def test_tokens_command_rejects_unknown_args():
    runner = _runner()
    result = asyncio.run(runner._handle_tokens_command(_event("--top 0")))
    assert "Unknown /tokens argument" in result


def test_tokens_command_reads_the_profile_serving_the_chat(tmp_path, monkeypatch):
    """Multiplex: the report must come from the routed profile's state.db, not the launch home."""
    import snxx_state
    # The hermetic conftest pins DEFAULT_DB_PATH to the fixture home; un-pin it so the
    # contextvar resolution chain (the thing under test) decides the database.
    monkeypatch.setattr(snxx_state, "DEFAULT_DB_PATH", snxx_state._IMPORT_DEFAULT_DB_PATH)
    secondary = tmp_path / "profiles" / "second"
    secondary.mkdir(parents=True)
    _seed(_launch_db(), "launch-session", input_tokens=10, output_tokens=5)
    _seed(secondary / "state.db", "second-session", input_tokens=777, output_tokens=3)

    runner = _runner(multiplex=True)
    runner._resolve_profile_home_for_source = lambda source: secondary

    result = asyncio.run(runner._handle_tokens_command(_event()))

    assert "780" in result
    assert "15 tokens" not in result  # the launch home's numbers never leak in


def test_tokens_command_reports_ledger_read_failures():
    runner = _runner()
    import snxx_cli.subcommands.tokens as tokens_module
    original = tokens_module.tokens_document

    def _boom(**kwargs):
        raise RuntimeError("state.db locked")

    tokens_module.tokens_document = _boom
    try:
        result = asyncio.run(runner._handle_tokens_command(_event()))
    finally:
        tokens_module.tokens_document = original
    assert "Could not read the token ledger" in result
