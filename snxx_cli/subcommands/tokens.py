"""``snxx tokens`` — the complete token/cost ledger, one command.

Merges the two places spend lands: per-session rows in ``state.db``
(``SessionDB.tokens_report()`` — parents already carry their delegated children's
rolled-up tokens) and the sessionless JSONL ledger at
``$SNXX_HOME/usage/ledger.jsonl`` (cron one-shots, curator forks, gateway hygiene
compaction — work that has no session row to bill to). ``--json`` keeps the same
document shape the other script-facing subcommands use.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

_COUNTERS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "reasoning_tokens")

# Same headline scope as SessionDB.tokens_report(): parent rows only, because child
# rows' usage is already rolled into the parent by tools/delegate_tool_results.
_SELF_SCOPE_KEYS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
                    "reasoning_tokens", "cost_usd", "api_calls", "session_count")


def _blank_usage() -> dict:
    return {**{k: 0 for k in _COUNTERS}, "cost_usd": 0.0, "api_calls": 0}


def _ledger_usage(entries: list[dict]) -> dict:
    """Sum ledger entries into the same field shape as a ``tokens_report`` table row."""
    usage = _blank_usage()
    for entry in entries:
        for key in _COUNTERS:
            usage[key] += int(entry.get(key) or 0)
        cost = entry.get("estimated_cost_usd")
        if cost is not None:
            usage["cost_usd"] += float(cost)
        usage["api_calls"] += 1
    usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
    return usage


def _ledger_breakdown(entries: list[dict], key: str) -> list[dict]:
    """Group ledger entries by ``model`` or ``task``, biggest first."""
    groups: dict[str, dict] = {}
    for entry in entries:
        name = str(entry.get(key) or "unknown")
        if key == "task" and name == "":
            name = "main loop"
        bucket = groups.setdefault(name, {key: name, **_blank_usage()})
        for counter in _COUNTERS:
            bucket[counter] += int(entry.get(counter) or 0)
        cost = entry.get("estimated_cost_usd")
        if cost is not None:
            bucket["cost_usd"] += float(cost)
        bucket["api_calls"] += 1
    for bucket in groups.values():
        bucket["cost_usd"] = round(bucket["cost_usd"], 6)
    return sorted(groups.values(), key=lambda row: row["input_tokens"] + row["output_tokens"], reverse=True)


def _merge_rows(rows: list[dict], extra: list[dict], key: str) -> list[dict]:
    """Add ledger rows onto DB rows keyed by ``model``/``task``; returns biggest-first."""
    name_key = "model" if key == "model" else "task"
    merged: dict[str, dict] = {str(row.get(name_key) or "unknown"): dict(row) for row in rows}
    for row in extra:
        target = merged.setdefault(str(row.get(name_key) or "unknown"), {name_key: row.get(name_key), **_blank_usage()})
        for field in _COUNTERS:
            target[field] = int(target.get(field) or 0) + int(row.get(field) or 0)
        target["cost_usd"] = float(target.get("cost_usd") or 0.0) + float(row.get("cost_usd") or 0.0)
        target["api_calls"] = int(target.get("api_calls") or 0) + int(row.get("api_calls") or 0)
    rows = sorted(merged.values(), key=lambda row: int(row.get("input_tokens") or 0) + int(row.get("output_tokens") or 0),
                  reverse=True)
    for row in rows:
        row["total_tokens"] = int(row.get("input_tokens") or 0) + int(row.get("output_tokens") or 0)
        row["cost_usd"] = round(float(row.get("cost_usd") or 0.0), 6)
    return rows


def _empty_report() -> dict:
    return {"totals": {key: 0 for key in _SELF_SCOPE_KEYS}, "by_model": [], "by_task": [], "top_sessions": []}


def _session_report(*, session_id: str | None, since: float | None, top: int) -> dict:
    """The state.db half. A missing or unreadable store warns and yields an empty report
    rather than failing the ledger half — accounting stays visible even before first use."""
    from snxx_state import SessionDB, _default_db_path

    if not _default_db_path().exists():
        return _empty_report()
    try:
        db = SessionDB(read_only=True)
    except Exception as exc:
        print(f"warning: state.db unreadable ({exc}); reporting the sessionless ledger only", file=sys.stderr)
        return _empty_report()
    try:
        return db.tokens_report(session_id=session_id, since=since, top_sessions=top)
    finally:
        try:
            db.close()
        except Exception:
            pass


def tokens_document(*, session_id: str | None, since: float | None, top: int) -> dict:
    """Build the ``--json`` document: session rows + the sessionless ledger, already merged
    for the headline numbers and broken out for anyone who needs to split them."""
    from agent.aux_accounting import read_usage_ledger

    report = _session_report(session_id=session_id, since=since, top=top)

    # One session's ledger slice when narrowed; the whole sessionless ledger otherwise.
    entries = read_usage_ledger(since=since)
    if session_id:
        entries = [entry for entry in entries if entry.get("session_id") == session_id]
    ledger = _ledger_usage(entries)

    totals = report["totals"]
    merged_totals = {key: totals.get(key, 0) for key in _SELF_SCOPE_KEYS}
    for field in _COUNTERS:
        merged_totals[field] = int(merged_totals.get(field, 0)) + ledger[field]
    merged_totals["cost_usd"] = round(float(merged_totals.get("cost_usd", 0.0)) + ledger["cost_usd"], 6)
    merged_totals["api_calls"] = int(merged_totals.get("api_calls", 0)) + ledger["api_calls"]
    merged_totals["total_tokens"] = merged_totals["input_tokens"] + merged_totals["output_tokens"]

    return {
        "generated_at": time.time(),
        "scope": {
            "session_id": session_id,
            "since": since,
            "top_sessions": top,
            "parents_only": session_id is None,
        },
        "totals": merged_totals,
        "by_model": _merge_rows(report["by_model"], _ledger_breakdown(entries, "model"), "model"),
        "by_task": _merge_rows(report["by_task"], _ledger_breakdown(entries, "task"), "task"),
        "top_sessions": report["top_sessions"],
        "ledger": {
            "events": len(entries),
            "totals": ledger,
            "by_model": _ledger_breakdown(entries, "model"),
            "by_task": _ledger_breakdown(entries, "task"),
        },
    }


def _fmt_count(value) -> str:
    value = int(value or 0)
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)


def _fmt_cost(value) -> str:
    return f"${float(value or 0.0):.4f}"


def _fmt_when(value) -> str:
    if not value:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(value)))


def _table(rows: list[dict], columns: tuple[tuple[str, str, str], ...]) -> list[str]:
    """Render simple left-aligned columns, sized to the content."""
    cells = [[label for label, _, _ in columns]]
    for row in rows:
        cells.append([fmt(row.get(key)) for _, key, fmt in columns])
    widths = [max(len(line[i]) for line in cells) for i in range(len(columns))]
    lines = ["  " + "  ".join(label.ljust(widths[i]) for i, (label, _, _) in enumerate(columns))]
    for row in cells[1:]:
        lines.append("  " + "  ".join(value.ljust(widths[i]) for i, value in enumerate(row)))
    return lines


def render_report(document: dict) -> str:
    """Plain-text report shared by ``snxx tokens`` and the messaging gateway's ``/tokens``
    (one renderer, so the numbers and their labels can never drift between surfaces)."""
    totals = document["totals"]
    scope = document["scope"]
    ledger = document["ledger"]
    lines = [
        "Tokens — all sessions" if scope["parents_only"] else f"Tokens — session {scope['session_id']}",
        f"  total {_fmt_count(totals['total_tokens'])} tokens "
        f"(in {_fmt_count(totals['input_tokens'])} · out {_fmt_count(totals['output_tokens'])} · "
        f"cache read {_fmt_count(totals['cache_read_tokens'])} · cache write {_fmt_count(totals['cache_write_tokens'])} · "
        f"reasoning {_fmt_count(totals['reasoning_tokens'])})",
        f"  cost {_fmt_cost(totals['cost_usd'])} · {_fmt_count(totals['api_calls'])} API calls · "
        f"{totals.get('session_count', 0)} sessions",
        f"  sessionless ledger {_fmt_count(ledger['totals']['total_tokens'])} tokens "
        f"({_fmt_cost(ledger['totals']['cost_usd'])}, {ledger['events']} calls: cron, curator, hygiene)",
    ]
    for title, rows, columns in (
        ("By model", document["by_model"], (
            ("model", "model", str),
            ("tokens", "total_tokens", _fmt_count),
            ("cost", "cost_usd", _fmt_cost),
            ("calls", "api_calls", _fmt_count),
        )),
        ("By task", document["by_task"], (
            ("task", "task", str),
            ("tokens", "total_tokens", _fmt_count),
            ("cost", "cost_usd", _fmt_cost),
            ("calls", "api_calls", _fmt_count),
        )),
        ("Top sessions", document["top_sessions"], (
            ("title", "title", lambda v: (str(v) or "(untitled)")[:48]),
            ("tokens", "tokens", _fmt_count),
            ("cost", "cost_usd", _fmt_cost),
            ("calls", "api_calls", _fmt_count),
            ("last activity", "last_activity_at", _fmt_when),
        )),
    ):
        if rows:
            lines += ["", title, *_table(rows, columns)]
    return "\n".join(lines)


def _print_report(document: dict) -> None:
    print(render_report(document))


def cmd_tokens(args: argparse.Namespace) -> int:
    """Print lifetime (or windowed / per-session) token and spend accounting; 0 on success."""
    days = getattr(args, "days", None)
    since = time.time() - days * 86400 if days else None
    document = tokens_document(
        session_id=getattr(args, "session", None),
        since=since,
        top=max(1, int(getattr(args, "top", 10))),
    )
    if getattr(args, "json", False):
        print(json.dumps(document, indent=2, default=str))
    else:
        _print_report(document)
    return 0


def build_tokens_parser(subparsers) -> None:
    """Attach the ``tokens`` subcommand to ``subparsers``."""
    tokens_parser = subparsers.add_parser(
        "tokens", help="Show complete token and cost accounting (sessions + sessionless ledger)",
        description="Merge the per-session usage rows of state.db with the sessionless "
                    "usage ledger ($SNXX_HOME/usage/ledger.jsonl: cron one-shots, curator forks, "
                    "gateway hygiene compaction) into one totals view with per-model, per-task and "
                    "top-session breakdowns. Delegated children are already rolled into their parent.",
    )
    tokens_parser.add_argument(
        "--session", default=None, metavar="ID", help="Narrow the report to one session row (it already includes its subagents)")
    tokens_parser.add_argument(
        "--days", type=int, default=None, metavar="N", help="Only count activity from the last N days")
    tokens_parser.add_argument(
        "--top", type=int, default=10, metavar="N", help="How many top sessions to list (default: 10)")
    tokens_parser.add_argument(
        "--json", action="store_true", help="Print one JSON document instead of tables")
    tokens_parser.set_defaults(func=cmd_tokens)
