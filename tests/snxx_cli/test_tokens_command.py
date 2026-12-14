"""``snxx tokens`` merges the session store with the sessionless ledger
(snxx_cli/subcommands/tokens.py).

The command is the user-visible proof of the "every token is recorded" contract, so the merge
and the missing-store path are pinned here.
"""

import argparse
import json

import pytest

from snxx_state import SessionDB




def test_tokens_document_without_state_db_reports_ledger_only():
    """A fresh install has no state.db yet; the ledger half must still be reported."""
    from agent.aux_accounting import record_usage_ledger
    from snxx_cli.subcommands.tokens import tokens_document

    record_usage_ledger({"task": "title_generation", "model": "m", "input_tokens": 9, "output_tokens": 1})

    doc = tokens_document(session_id=None, since=None, top=5)
    assert doc["totals"]["input_tokens"] == 9
    assert doc["totals"]["session_count"] == 0
    assert doc["ledger"]["events"] == 1


def test_cmd_tokens_json_prints_document_and_exits_zero(capsys):
    from snxx_cli.subcommands.tokens import cmd_tokens

    db = SessionDB()
    db.create_session("s1", "cli", model="m")
    db.update_token_counts("s1", input_tokens=5, output_tokens=5, model="m", api_call_count=1)
    db.close()

    args = argparse.Namespace(session=None, days=None, top=10, json=True)
    assert cmd_tokens(args) == 0

    doc = json.loads(capsys.readouterr().out)
    assert doc["totals"]["input_tokens"] == 5
    assert "ledger" in doc


def test_cmd_tokens_human_output_mentions_ledger(capsys):
    from snxx_cli.subcommands.tokens import cmd_tokens

    args = argparse.Namespace(session=None, days=None, top=10, json=False)
    assert cmd_tokens(args) == 0

    out = capsys.readouterr().out
    assert "sessionless ledger" in out


def test_render_report_matches_print_report(capsys):
    """The gateway relays ``render_report``; the CLI prints the same text, so labels and
    numbers can never drift between surfaces."""
    from snxx_cli.subcommands.tokens import _print_report, render_report, tokens_document

    db = SessionDB()
    db.create_session("s1", "cli", model="m")
    db.update_token_counts("s1", input_tokens=5, output_tokens=5, model="m", api_call_count=1)
    db.close()

    document = tokens_document(session_id=None, since=None, top=5)
    report = render_report(document)
    assert "Tokens — all sessions" in report and "By model" in report

    _print_report(document)
    assert capsys.readouterr().out == report + "\n"


def _slash_cli():
    from snxx_cli.cli_info_mixin import CLIInfoMixin

    class _Cli(CLIInfoMixin):
        session_id = "s1"

    return _Cli()


def test_slash_tokens_session_scope(capsys):
    db = SessionDB()
    db.create_session("s1", "cli", model="m")
    db.update_token_counts("s1", input_tokens=5, output_tokens=5, model="m", api_call_count=1)
    db.create_session("s2", "cli", model="m")
    db.update_token_counts("s2", input_tokens=700, output_tokens=300, model="m", api_call_count=1)
    db.close()

    _slash_cli()._handle_tokens_command("/tokens session")

    out = capsys.readouterr().out
    assert "Tokens — session s1" in out
    assert "total 10 tokens" in out  # s2's 1k stayed out of the scoped report


def test_slash_tokens_rejects_bad_args(capsys):
    cli = _slash_cli()
    cli._handle_tokens_command("/tokens --days")
    cli._handle_tokens_command("/tokens nope")

    from agent.i18n import t
    expected = f"  {t('cli.tokens.usage')}\n"
    assert capsys.readouterr().out == expected * 2


def test_tokens_command_is_registered():
    """/tokens resolves through the shared registry (CLI dispatch, TUI catalog, completions)."""
    from snxx_cli.commands import resolve_command

    cmd = resolve_command("tokens")
    assert cmd is not None and cmd.name == "tokens" and cmd.category == "Info"
