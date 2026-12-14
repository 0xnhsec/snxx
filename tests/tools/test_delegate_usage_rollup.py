"""Delegation usage rollup: a child's tokens AND API calls land on the parent session
(tools/delegate_tool_results.py).

Child runs keep their own session rows, but parent rows are the only lifetime scope —
so anything the rollup drops (historically ``api_call_count``) is invisible to
``snxx tokens`` and to the live status bar forever.
"""

from types import SimpleNamespace

import pytest

from snxx_state import SessionDB
from tools.delegate_tool_results import _rollup_children_usage


def _parent(db, **overrides):
    parent = SimpleNamespace(
        session_id="parent",
        platform="cli",
        _session_db=db,
        session_input_tokens=0,
        session_output_tokens=0,
        session_cache_read_tokens=0,
        session_cache_write_tokens=0,
        session_reasoning_tokens=0,
        session_api_calls=0,
        session_estimated_cost_usd=0.0,
        session_cost_source="none",
        session_cost_status="unknown",
    )
    for key, value in overrides.items():
        setattr(parent, key, value)
    return parent


def _rows(db, session_id):
    with db._lock:
        return [dict(r) for r in db._conn.execute(
            "SELECT * FROM session_model_usage WHERE session_id = ?", (session_id,)
        ).fetchall()]


def test_rollup_folds_tokens_calls_and_cost_into_parent(tmp_path):
    db = SessionDB(tmp_path / "state.db")
    db.create_session("parent", "cli", model="parent-model")
    parent = _parent(db)
    usage = {"input_tokens": 200, "output_tokens": 100, "cache_read_tokens": 40,
             "cache_write_tokens": 0, "reasoning_tokens": 5, "api_calls": 3}

    _rollup_children_usage(parent, 0.002, usage)
    db.flush_token_counts()

    # In-memory counters: the status bar and the gateway's absolute writer read these.
    assert parent.session_input_tokens == 200
    assert parent.session_output_tokens == 100
    assert parent.session_cache_read_tokens == 40
    assert parent.session_reasoning_tokens == 5
    assert parent.session_api_calls == 3
    assert parent.session_estimated_cost_usd == pytest.approx(0.002)
    assert parent.session_cost_source == "subagent"

    # Durable row: the parent's lifetime totals include the child, calls included.
    row = db.get_session("parent")
    assert row["input_tokens"] == 200
    assert row["output_tokens"] == 100
    assert row["api_call_count"] == 3

    # And the rollup is visible as its own per-task line.
    rows = _rows(db, "parent")
    assert len(rows) == 1
    assert rows[0]["task"] == "subagent"
    assert rows[0]["input_tokens"] == 200
    assert rows[0]["api_call_count"] == 3
    db.close()


def test_rollup_accumulates_across_children(tmp_path):
    db = SessionDB(tmp_path / "state.db")
    db.create_session("parent", "cli")
    parent = _parent(db)
    one = {"input_tokens": 100, "output_tokens": 10, "api_calls": 2}
    two = {"input_tokens": 50, "output_tokens": 5, "api_calls": 1}

    _rollup_children_usage(parent, 0.0, one)
    _rollup_children_usage(parent, 0.0, two)
    db.flush_token_counts()

    assert parent.session_input_tokens == 150
    assert parent.session_api_calls == 3
    rows = _rows(db, "parent")
    assert len(rows) == 1
    assert rows[0]["api_call_count"] == 3
    assert rows[0]["input_tokens"] == 150
    db.close()


def test_rollup_noop_without_usage(tmp_path):
    db = SessionDB(tmp_path / "state.db")
    db.create_session("parent", "cli")
    parent = _parent(db)

    _rollup_children_usage(parent, 0.0, {"input_tokens": 0, "api_calls": 0})
    _rollup_children_usage(parent, 0.0, None)
    db.flush_token_counts()

    assert parent.session_input_tokens == 0
    assert parent.session_api_calls == 0
    assert _rows(db, "parent") == []
    db.close()
