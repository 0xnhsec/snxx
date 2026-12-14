"""Sessionless aux accounting: calls with no bound session land in ``$SNXX_HOME/usage/ledger.jsonl``
(agent/aux_accounting.py).

The "no token goes unrecorded" contract for surfaces that have no session row to bill to —
cron one-shots, curator forks, gateway hygiene compaction — and the ``accounting_scope`` binder
that keeps off-turn work on a copied context billed to its session instead of the ledger.
"""

from types import SimpleNamespace

from snxx_state import SessionDB


def _mk_response(model="aux-model", prompt=100, completion=20):
    return SimpleNamespace(
        model=model,
        usage=SimpleNamespace(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion,
        ),
        choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
    )


def _ledger_entries():
    from agent.aux_accounting import read_usage_ledger

    return read_usage_ledger()


def _unbound():
    """Force the no-session context, so the test cannot depend on per-file process state."""
    from agent.aux_accounting import set_accounting_context

    return set_accounting_context(None, None)


class TestLedgerFallback:
    def test_unbound_aux_usage_lands_in_ledger(self):
        from agent.aux_accounting import record_aux_usage, reset_accounting_context

        token = _unbound()
        try:
            record_aux_usage(_mk_response(), "title_generation", provider="openai")
        finally:
            reset_accounting_context(token)

        entries = _ledger_entries()
        assert len(entries) == 1
        entry = entries[0]
        assert entry["task"] == "title_generation"
        assert entry["model"] == "aux-model"
        assert entry["provider"] == "openai"
        assert entry["input_tokens"] == 100
        assert entry["output_tokens"] == 20
        assert entry["session_id"] is None
        assert entry["source"] == "auxiliary"
        assert "ts" in entry

    def test_bound_aux_usage_stays_out_of_ledger(self, tmp_path):
        from agent.aux_accounting import record_aux_usage, reset_accounting_context, set_accounting_context

        db = SessionDB(tmp_path / "state.db")
        db.create_session("s1", "cli")
        token = set_accounting_context(db, "s1")
        try:
            record_aux_usage(_mk_response(), "vision", provider="gemini")
        finally:
            reset_accounting_context(token)

        assert _ledger_entries() == []
        with db._lock:
            rows = db._conn.execute(
                "SELECT task, input_tokens FROM session_model_usage WHERE session_id = 's1'"
            ).fetchall()
        assert [(r["task"], r["input_tokens"]) for r in rows] == [("vision", 100)]
        db.close()

    def test_moa_tasks_stay_excluded_from_ledger(self):
        """MoA advisor/aggregator usage is folded by the main loop; the ledger must not double it."""
        from agent.aux_accounting import record_aux_usage, reset_accounting_context

        token = _unbound()
        try:
            record_aux_usage(_mk_response(), "moa_reference")
            record_aux_usage(_mk_response(), "moa_aggregator")
        finally:
            reset_accounting_context(token)

        assert _ledger_entries() == []


class TestAccountingScope:

    def test_scope_with_no_session_is_a_noop_binder(self):
        from agent.aux_accounting import accounting_scope, record_aux_usage

        with accounting_scope(None, None):
            record_aux_usage(_mk_response(), "session_search")
        assert len(_ledger_entries()) == 1


def test_ledger_write_never_raises(monkeypatch):
    """Accounting is best-effort: a broken ledger path must not break the aux call it measures."""
    from agent import aux_accounting

    def _boom():
        raise RuntimeError("ledger unavailable")

    monkeypatch.setattr(aux_accounting, "ledger_path", _boom)
    aux_accounting.record_usage_ledger({"task": "x"})  # must not raise
