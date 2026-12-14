"""``SessionDB.tokens_report()`` — the store-side half of ``snxx tokens``.

Scope contract: parent rows are the only lifetime total (delegated children are folded in by
the rollup), so the report must never add child rows on top; a ``session_id`` narrows to that
one row. Costs prefer the billed figure but fall back to the estimate — the per-model rows
store ``actual_cost_usd = 0.0`` when no billed figure is known, which a bare COALESCE reads
as a real $0.
"""

import pytest

from snxx_state import SessionDB


def _seed(tmp_path):
    """Parent + delegated child, with the child's spend rolled up onto the parent (as
    tools/delegate_tool_results does at spawn teardown)."""
    db = SessionDB(tmp_path / "state.db")
    db.create_session("parent", "cli", model="main-model")
    db.create_session("child", "cli", model="child-model", parent_session_id="parent")
    db.update_token_counts(
        "parent", input_tokens=1000, output_tokens=500, model="main-model",
        billing_provider="nous", estimated_cost_usd=0.03, api_call_count=2,
    )
    db.update_token_counts(
        "child", input_tokens=200, output_tokens=100, model="child-model",
        billing_provider="nous", estimated_cost_usd=0.002, api_call_count=1,
    )
    db.update_token_counts(
        "parent", input_tokens=200, output_tokens=100, model="child-model",
        billing_provider="nous", estimated_cost_usd=0.002, api_call_count=1, task="subagent",
    )
    return db


def test_parents_only_scope_does_not_double_count_children(tmp_path):
    db = _seed(tmp_path)
    report = db.tokens_report(top_sessions=5)

    assert report["totals"]["session_count"] == 1
    # Parent row (1000 own + 200 rolled up), NOT +200 for the child's own row.
    assert report["totals"]["input_tokens"] == 1200
    assert report["totals"]["output_tokens"] == 600
    # Calls too: parent's own 2 + rollup 1.
    assert report["totals"]["api_calls"] == 3
    # The rollup shows up as its own task line...
    tasks = {row["task"]: row for row in report["by_task"]}
    assert tasks["subagent"]["input_tokens"] == 200
    # ...and the child session never appears in the top list.
    assert [row["session_id"] for row in report["top_sessions"]] == ["parent"]
    db.close()


def test_session_scope_is_one_row(tmp_path):
    db = _seed(tmp_path)
    parent = db.tokens_report(session_id="parent")
    assert parent["totals"]["session_count"] == 1
    assert parent["totals"]["input_tokens"] == 1200

    child = db.tokens_report(session_id="child")
    assert child["totals"]["session_count"] == 1
    assert child["totals"]["input_tokens"] == 200
    db.close()


def test_breakdown_prefers_estimate_over_zero_actual(tmp_path):
    db = _seed(tmp_path)
    report = db.tokens_report(top_sessions=5)

    models = {row["model"]: row for row in report["by_model"]}
    assert models["main-model"]["cost_usd"] == pytest.approx(0.03)
    assert models["child-model"]["cost_usd"] == pytest.approx(0.002)
    db.close()


def test_report_shrinks_with_since(tmp_path):
    db = _seed(tmp_path)
    future = db.tokens_report(since=9_999_999_999.0)
    assert future["totals"]["session_count"] == 0
    assert future["totals"]["input_tokens"] == 0
    db.close()
