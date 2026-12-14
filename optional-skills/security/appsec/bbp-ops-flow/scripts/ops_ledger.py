#!/usr/bin/env python3
"""Small, stateful BBP/ops ledger for SNXX.

This is deliberately a *flow* aid, not a second agent server: one SQLite database
per engagement, CLI-driven, no network, no background process. The agent uses it
through the terminal tool; a future UI can read the same schema.

Objects:
  engagement -> scope -> assets -> intents -> facts
                                      -> findings -> evidence -> traffic

A finding cannot be marked confirmed without at least one evidence row. Source
findings should attach Git evidence from ``git_evidence.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCHEMA = """
CREATE TABLE IF NOT EXISTS engagement (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  name TEXT NOT NULL,
  program TEXT NOT NULL,
  authorization TEXT NOT NULL,
  phase TEXT NOT NULL DEFAULT 'intake',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scope (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK (kind IN ('in', 'out')),
  value TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  UNIQUE(kind, value)
);
CREATE TABLE IF NOT EXISTS assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  value TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT '',
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  UNIQUE(type, value)
);
CREATE TABLE IF NOT EXISTS intents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  goal TEXT NOT NULL DEFAULT '',
  parent_id INTEGER,
  assigned_worker TEXT NOT NULL DEFAULT '',
  depends_on INTEGER,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS facts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intent_id INTEGER,
  asset_id INTEGER,
  statement TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT '',
  confidence TEXT NOT NULL DEFAULT 'medium',
  evidence_id INTEGER,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  vuln_class TEXT NOT NULL DEFAULT '',
  severity TEXT NOT NULL DEFAULT 'info',
  status TEXT NOT NULL DEFAULT 'proposed',
  cwe TEXT NOT NULL DEFAULT '',
  affected_versions TEXT NOT NULL DEFAULT '',
  fixed_in TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  finding_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT '',
  command TEXT NOT NULL DEFAULT '',
  sha256 TEXT NOT NULL DEFAULT '',
  commit_ref TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  prev_chain TEXT NOT NULL DEFAULT '',
  chain TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS traffic (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  finding_id INTEGER NOT NULL,
  method TEXT NOT NULL,
  url TEXT NOT NULL,
  status INTEGER,
  request_sha256 TEXT NOT NULL DEFAULT '',
  response_sha256 TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT '',
  captured_at TEXT NOT NULL
);
"""

FINDING_STATUSES = {"proposed", "confirmed", "dormant", "retracted", "submitted"}
SEVERITIES = {"critical", "high", "medium", "low", "info"}
PHASES = ("intake", "recon", "enumeration", "validation", "reporting", "closed")
_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "engagement-AGENTS.md"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _db_path(value: str | None) -> Path:
    if value:
        return Path(value).expanduser().resolve()
    env = os.environ.get("SNXX_OPS_DB", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    from snxx_constants import get_snxx_home

    return get_snxx_home() / "ops" / "ops.db"


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    migrations = {
        "engagement": {"phase": "TEXT NOT NULL DEFAULT 'intake'"},
        "intents": {
            "assigned_worker": "TEXT NOT NULL DEFAULT ''",
            "depends_on": "INTEGER",
        },
        "evidence": {
            "prev_chain": "TEXT NOT NULL DEFAULT ''",
            "chain": "TEXT NOT NULL DEFAULT ''",
        },
    }
    for table, wanted in migrations.items():
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in wanted.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
    return conn


def _engagement(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM engagement WHERE id = 1").fetchone()
    if row is None:
        raise SystemExit("no engagement: run `init` first")
    return row


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scope_hosts(values: list[str]) -> set[str]:
    hosts: set[str] = set()
    for value in values:
        raw = value.strip().lower()
        host = (urlparse(raw).hostname or raw.split("/", 1)[0]).strip(".")
        if host:
            hosts.add(host)
    return hosts


def _url_in_scope(url: str, hosts: set[str]) -> bool:
    host = (urlparse(url).hostname or "").lower().strip(".")
    return bool(host) and any(host == allowed or host.endswith("." + allowed) for allowed in hosts)


def _rows(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def _print_rows(rows: list[dict[str, Any]], columns: tuple[str, ...]) -> None:
    if not rows:
        print("(none)")
        return
    widths = {key: max(len(key), *(len(str(row.get(key, ""))) for row in rows)) for key in columns}
    print("  ".join(key.ljust(widths[key]) for key in columns))
    print("  ".join("-" * widths[key] for key in columns))
    for row in rows:
        print("  ".join(str(row.get(key, "")).ljust(widths[key]) for key in columns))


def _phase_context(args: argparse.Namespace) -> Path:
    target = Path(args.dir).expanduser().resolve() if args.dir else _db_path(args.db).parent
    path = target / "AGENTS.md"
    if path.exists() and not args.force:
        raise SystemExit(f"{path} already exists; use --force to replace")
    target.mkdir(parents=True, exist_ok=True)
    return path


def _render_phase_context(
    *, name: str, program: str, authorization: str, scope: list[str],
    out_of_scope: list[str], phase: str, roe: str,
) -> str:
    def bullets(values: list[str]) -> str:
        return "\n".join(f"  - `{value}`" for value in values) if values else "  - (none recorded)"

    text = _TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "{{ENGAGEMENT}}": name,
        "{{PROGRAM}}": program,
        "{{AUTHORIZATION}}": authorization,
        "{{ROE}}": roe or "(not recorded)",
        "{{SCOPE}}": bullets(scope),
        "{{OUT_OF_SCOPE}}": bullets(out_of_scope),
        "{{PHASE}}": phase,
        "{{UPDATED}}": _now(),
    }
    for marker, value in replacements.items():
        text = text.replace(marker, value)
    return text


def cmd_init(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    context = _phase_context(args) if args.dir else None
    existing = conn.execute("SELECT id FROM engagement WHERE id = 1").fetchone()
    if existing and not args.force:
        raise SystemExit("engagement already initialized; use --force to replace")
    if args.force:
        conn.execute("DELETE FROM engagement")
    conn.execute(
        "INSERT INTO engagement (id, name, program, authorization, phase, created_at) "
        "VALUES (1, ?, ?, ?, ?, ?)",
        (args.name, args.program, args.authorization, args.phase, _now()),
    )
    for item in args.scope:
        conn.execute("INSERT OR IGNORE INTO scope (kind, value) VALUES ('in', ?)", (item,))
    for item in args.out_of_scope:
        conn.execute("INSERT OR IGNORE INTO scope (kind, value) VALUES ('out', ?)", (item,))
    conn.commit()
    print(f"initialized {args.name} ({args.program})")
    if context is not None:
        context.write_text(_render_phase_context(
            name=args.name, program=args.program, authorization=args.authorization,
            scope=args.scope, out_of_scope=args.out_of_scope, phase=args.phase,
            roe=args.roe,
        ), encoding="utf-8")
        print(f"wrote {context} (phase: {args.phase})")


def cmd_context(args: argparse.Namespace, conn: sqlite3.Connection | None) -> None:
    """Write AGENTS.md for an existing engagement without creating a ledger."""
    path = _phase_context(args)
    path.write_text(_render_phase_context(
        name=args.name, program=args.program, authorization=args.authorization,
        scope=args.scope, out_of_scope=args.out_of_scope, phase=args.phase,
        roe=args.roe,
    ), encoding="utf-8")
    print(f"wrote {path} (phase: {args.phase})")


def cmd_phase(args: argparse.Namespace, conn: sqlite3.Connection | None) -> None:
    path = Path(args.dir).expanduser().resolve() / "AGENTS.md" if args.dir else _db_path(args.db).parent / "AGENTS.md"
    if not path.is_file():
        raise SystemExit(f"{path} does not exist; initialize the engagement with --dir first")
    text = path.read_text(encoding="utf-8")
    text, phase_hits = re.subn(r"(?m)^phase: .*$", f"phase: {args.phase}", text)
    text, updated_hits = re.subn(r"(?m)^updated: .*$", f"updated: {_now()}", text)
    if phase_hits != 1 or updated_hits != 1:
        raise SystemExit(f"{path} is missing a single phase/updated state block")
    if conn is not None and conn.execute("SELECT id FROM engagement WHERE id = 1").fetchone():
        conn.execute("UPDATE engagement SET phase = ? WHERE id = 1", (args.phase,))
        conn.commit()
    path.write_text(text, encoding="utf-8")
    print(f"{path}: phase -> {args.phase}")


def cmd_status(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    eng = _engagement(conn)
    print(f"{eng['name']} · {eng['program']} · {eng['authorization']} · phase={eng['phase']}")
    for table in ("scope", "assets", "intents", "facts", "findings", "evidence", "traffic"):
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table:10} {count}")


def cmd_scope(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.scope_action == "add":
        conn.execute("INSERT OR IGNORE INTO scope (kind, value, note) VALUES (?, ?, ?)", (args.kind, args.value, args.note))
        conn.commit()
        print(f"scope {args.kind}: {args.value}")
        return
    _print_rows(_rows(conn, "SELECT id, kind, value, note FROM scope ORDER BY kind, value"), ("id", "kind", "value", "note"))


def cmd_asset(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.asset_action == "add":
        now = _now()
        conn.execute(
            "INSERT INTO assets (type, value, source, first_seen, last_seen) VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(type, value) DO UPDATE SET last_seen = excluded.last_seen, source = excluded.source",
            (args.type, args.value, args.source, now, now),
        )
        conn.commit()
        print(f"asset: {args.type} {args.value}")
        return
    _print_rows(_rows(conn, "SELECT id, type, value, source, last_seen FROM assets ORDER BY id"), ("id", "type", "value", "source", "last_seen"))


def cmd_intent(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.intent_action == "add":
        if args.depends_on is not None and not conn.execute(
                "SELECT 1 FROM intents WHERE id = ?", (args.depends_on,)).fetchone():
            raise SystemExit(f"depends_on intent does not exist: {args.depends_on}")
        now = _now()
        cur = conn.execute(
            "INSERT INTO intents (title, goal, parent_id, assigned_worker, depends_on, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (args.title, args.goal, args.parent, args.assigned_worker, args.depends_on, now, now),
        )
        conn.commit()
        print(f"intent {cur.lastrowid}: {args.title}")
        return
    if args.intent_action == "status":
        conn.execute("UPDATE intents SET status = ?, updated_at = ? WHERE id = ?", (args.status, _now(), args.id))
        conn.commit()
        print(f"intent {args.id} -> {args.status}")
        return
    _print_rows(
        _rows(conn, "SELECT id, title, parent_id, assigned_worker, depends_on, status, updated_at"
                    " FROM intents ORDER BY id"),
        ("id", "title", "parent_id", "assigned_worker", "depends_on", "status", "updated_at"),
    )


def cmd_fact(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.fact_action == "add":
        cur = conn.execute(
            "INSERT INTO facts (intent_id, asset_id, statement, source, confidence, evidence_id, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (args.intent, args.asset, args.statement, args.source, args.confidence, args.evidence, _now()),
        )
        conn.commit()
        print(f"fact {cur.lastrowid}: {args.statement}")
        return
    _print_rows(_rows(conn, "SELECT id, intent_id, asset_id, confidence, statement FROM facts ORDER BY id"), ("id", "intent_id", "asset_id", "confidence", "statement"))


def cmd_finding(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.finding_action == "add":
        if args.severity not in SEVERITIES:
            raise SystemExit(f"severity must be one of {sorted(SEVERITIES)}")
        now = _now()
        cur = conn.execute(
            "INSERT INTO findings (title, vuln_class, severity, status, cwe, affected_versions, fixed_in, summary, created_at, updated_at)"
            " VALUES (?, ?, ?, 'proposed', ?, ?, ?, ?, ?, ?)",
            (args.title, args.vuln_class, args.severity, args.cwe, args.affected, args.fixed_in, args.summary, now, now),
        )
        conn.commit()
        print(f"finding {cur.lastrowid}: {args.title}")
        return
    if args.finding_action == "status":
        status = args.status.lower()
        if status not in FINDING_STATUSES:
            raise SystemExit(f"status must be one of {sorted(FINDING_STATUSES)}")
        if status == "confirmed" and not conn.execute("SELECT 1 FROM evidence WHERE finding_id = ? LIMIT 1", (args.id,)).fetchone():
            raise SystemExit("refusing confirmed: finding has no evidence; add evidence first")
        conn.execute("UPDATE findings SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), args.id))
        conn.commit()
        print(f"finding {args.id} -> {status}")
        return
    _print_rows(_rows(conn, "SELECT id, title, severity, status, affected_versions, fixed_in FROM findings ORDER BY id"), ("id", "title", "severity", "status", "affected_versions", "fixed_in"))


def _evidence_payload(row: dict[str, Any]) -> str:
    """Canonical bytes covered by the evidence chain hash."""
    keys = ("finding_id", "kind", "source", "command", "sha256", "commit_ref", "note", "created_at")
    return json.dumps({key: row.get(key, "") for key in keys}, sort_keys=True, separators=(",", ":"))


def _evidence_chain(prev_chain: str, payload: str) -> str:
    return hashlib.sha256(f"{prev_chain}\n{payload}".encode()).hexdigest()


def _broken_evidence(conn: sqlite3.Connection, finding_id: int | None = None) -> list[str]:
    sql = "SELECT * FROM evidence"
    params: tuple[Any, ...] = ()
    if finding_id is not None:
        sql += " WHERE finding_id = ?"
        params = (finding_id,)
    sql += " ORDER BY id"
    problems: list[str] = []
    for row in conn.execute(sql, params):
        if not row["chain"]:
            continue
        payload = _evidence_payload(dict(row))
        expected = _evidence_chain(row["prev_chain"] or "", payload)
        if expected != row["chain"]:
            problems.append(f"evidence {row['id']} (finding {row['finding_id']})")
    return problems


def cmd_evidence(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.evidence_action == "add":
        if not conn.execute("SELECT 1 FROM findings WHERE id = ?", (args.finding,)).fetchone():
            raise SystemExit(f"unknown finding: {args.finding}")
        digest = ""
        source = args.source or ""
        if args.file:
            path = Path(args.file).expanduser().resolve()
            if not path.is_file():
                raise SystemExit(f"evidence file not found: {path}")
            digest = _sha(path)
            source = source or str(path)
        created_at = _now()
        payload = _evidence_payload({
            "finding_id": args.finding, "kind": args.kind, "source": source,
            "command": args.command, "sha256": digest, "commit_ref": args.commit,
            "note": args.note, "created_at": created_at,
        })
        previous = conn.execute(
            "SELECT chain FROM evidence WHERE finding_id = ? ORDER BY id DESC LIMIT 1",
            (args.finding,),
        ).fetchone()
        prev_chain = previous["chain"] if previous else ""
        chain = _evidence_chain(prev_chain, payload)
        cur = conn.execute(
            "INSERT INTO evidence (finding_id, kind, source, command, sha256, commit_ref, note,"
            " prev_chain, chain, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (args.finding, args.kind, source, args.command, digest, args.commit, args.note,
             prev_chain, chain, created_at),
        )
        conn.commit()
        print(f"evidence {cur.lastrowid}: {args.kind} for finding {args.finding} chain={chain[:12]}")
        return
    if args.evidence_action == "verify":
        problems = _broken_evidence(conn, args.finding)
        if problems:
            raise SystemExit("evidence chain broken: " + ", ".join(problems))
        print("evidence chain ok (legacy rows without a chain are left unchanged)")
        return
    _print_rows(
        _rows(conn, "SELECT id, finding_id, kind, source, sha256, commit_ref, chain, note FROM evidence ORDER BY id"),
        ("id", "finding_id", "kind", "source", "sha256", "commit_ref", "chain", "note"),
    )


def cmd_traffic(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    _engagement(conn)
    if args.traffic_action == "add":
        if not conn.execute("SELECT 1 FROM findings WHERE id = ?", (args.finding,)).fetchone():
            raise SystemExit(f"unknown finding: {args.finding}")
        req = hashlib.sha256((args.request or "").encode("utf-8")).hexdigest()
        resp = hashlib.sha256((args.response or "").encode("utf-8")).hexdigest()
        conn.execute(
            "INSERT INTO traffic (finding_id, method, url, status, request_sha256, response_sha256, source, captured_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (args.finding, args.method.upper(), args.url, args.status, req, resp, args.source, _now()),
        )
        conn.commit()
        print(f"traffic for finding {args.finding}: {args.method.upper()} {args.url}")
        return
    if args.traffic_action == "import-har":
        raw = json.loads(Path(args.file).expanduser().read_text(encoding="utf-8-sig"))
        entries = raw.get("log", {}).get("entries", [])
        hosts = _scope_hosts([row["value"] for row in conn.execute("SELECT value FROM scope WHERE kind = 'in'")])
        added = 0
        for entry in entries:
            req = entry.get("request", {})
            url = str(req.get("url", ""))
            if not url or not _url_in_scope(url, hosts):
                continue
            response = entry.get("response", {})
            req_hash = hashlib.sha256(json.dumps(req, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            resp_hash = hashlib.sha256(json.dumps(response, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            conn.execute(
                "INSERT INTO traffic (finding_id, method, url, status, request_sha256, response_sha256, source, captured_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (args.finding, str(req.get("method", "GET")).upper(), url, response.get("status"), req_hash, resp_hash, str(Path(args.file)), _now()),
            )
            added += 1
        conn.commit()
        print(f"traffic imported: {added}")
        return
    _print_rows(_rows(conn, "SELECT id, finding_id, method, url, status, captured_at FROM traffic ORDER BY id"), ("id", "finding_id", "method", "url", "status", "captured_at"))


def cmd_report(args: argparse.Namespace, conn: sqlite3.Connection) -> None:
    eng = _engagement(conn)
    broken = _broken_evidence(conn)
    if broken:
        raise SystemExit("Refusing to report: evidence chain broken at " + ", ".join(broken))
    lines = [
        f"# BBP engagement — {eng['name']}",
        "",
        f"- Program: {eng['program']}",
        f"- Authorization: {eng['authorization']}",
        f"- Generated: {_now()}",
        "",
        "## Scope",
    ]
    for row in conn.execute("SELECT kind, value, note FROM scope ORDER BY kind, value"):
        lines.append(f"- {row['kind']}: `{row['value']}`" + (f" — {row['note']}" if row["note"] else ""))
    lines.extend(["", "## Assets"])
    for row in conn.execute("SELECT type, value, source FROM assets ORDER BY id"):
        lines.append(f"- `{row['type']}` {row['value']} ({row['source'] or 'no source'})")
    lines.extend(["", "## Findings"])
    findings = conn.execute("SELECT * FROM findings ORDER BY id").fetchall()
    if not findings:
        lines.append("_No findings recorded._")
    for finding in findings:
        lines.extend([
            "",
            f"### F{finding['id']} — {finding['title']}",
            "",
            f"- Severity: **{finding['severity']}**",
            f"- Status: **{finding['status']}**",
            f"- Class: {finding['vuln_class'] or '—'}",
            f"- CWE: {finding['cwe'] or '—'}",
            f"- Affected: {finding['affected_versions'] or 'not recorded'}",
            f"- Fixed in: {finding['fixed_in'] or 'not recorded'}",
            f"- Summary: {finding['summary'] or '—'}",
        ])
        evidence = conn.execute("SELECT * FROM evidence WHERE finding_id = ? ORDER BY id", (finding["id"],)).fetchall()
        if evidence:
            lines.append("")
            lines.append("**Evidence:**")
            for item in evidence:
                reference = item["source"] or "—"
                if item["commit_ref"]:
                    reference += f" @ {item['commit_ref']}"
                lines.append(
                    f"- `{item['kind']}` {reference} sha256={item['sha256'] or '—'}"
                    + (f" chain={item['chain'][:12]}" if item["chain"] else " (legacy: no chain)")
                )
        else:
            lines.extend(["", "**Evidence:** _missing — cannot be confirmed._"])
        traffic = conn.execute("SELECT * FROM traffic WHERE finding_id = ? ORDER BY id", (finding["id"],)).fetchall()
        if traffic:
            lines.append("")
            lines.append("**Traffic:**")
            for item in traffic:
                lines.append(f"- {item['method']} `{item['url']}` → {item['status']} (req {item['request_sha256'][:12]}, resp {item['response_sha256'][:12]})")
    text = "\n".join(lines) + "\n"
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(text, end="")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", help="SQLite path (default: $SNXX_OPS_DB or SNXX_HOME/ops/ops.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init")
    init.add_argument("--name", required=True)
    init.add_argument("--program", required=True)
    init.add_argument("--authorization", required=True)
    init.add_argument("--scope", action="append", default=[])
    init.add_argument("--out-of-scope", action="append", default=[])
    init.add_argument("--dir", help="engagement directory; writes AGENTS.md phase context there")
    init.add_argument("--phase", choices=PHASES, default="intake")
    init.add_argument("--roe", default="", help="path or reference to the rules of engagement")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init)

    phase = sub.add_parser("phase", help="change the phase in AGENTS.md")
    phase.add_argument("phase", choices=PHASES)
    phase.add_argument("--dir", help="engagement directory (default: the ledger's directory)")
    phase.set_defaults(func=cmd_phase)

    context = sub.add_parser("context", help="write AGENTS.md without creating a ledger")
    context.add_argument("--dir", required=True)
    context.add_argument("--name", required=True)
    context.add_argument("--program", required=True)
    context.add_argument("--authorization", required=True)
    context.add_argument("--scope", action="append", default=[])
    context.add_argument("--out-of-scope", action="append", default=[])
    context.add_argument("--phase", choices=PHASES, default="intake")
    context.add_argument("--roe", default="")
    context.add_argument("--force", action="store_true")
    context.set_defaults(func=cmd_context)

    status = sub.add_parser("status")
    status.set_defaults(func=cmd_status)

    scope = sub.add_parser("scope")
    scope_sub = scope.add_subparsers(dest="scope_action", required=True)
    scope_add = scope_sub.add_parser("add")
    scope_add.add_argument("--kind", choices=("in", "out"), default="in")
    scope_add.add_argument("value")
    scope_add.add_argument("--note", default="")
    scope_add.set_defaults(func=cmd_scope)
    scope_list = scope_sub.add_parser("list")
    scope_list.set_defaults(func=cmd_scope)

    asset = sub.add_parser("asset")
    asset_sub = asset.add_subparsers(dest="asset_action", required=True)
    asset_add = asset_sub.add_parser("add")
    asset_add.add_argument("--type", required=True)
    asset_add.add_argument("--value", required=True)
    asset_add.add_argument("--source", default="")
    asset_add.set_defaults(func=cmd_asset)
    asset_sub.add_parser("list").set_defaults(func=cmd_asset)

    intent = sub.add_parser("intent")
    intent_sub = intent.add_subparsers(dest="intent_action", required=True)
    intent_add = intent_sub.add_parser("add")
    intent_add.add_argument("--title", required=True)
    intent_add.add_argument("--goal", default="")
    intent_add.add_argument("--parent", type=int)
    intent_add.add_argument("--assigned-worker", default="", help="delegate/kanban worker identity")
    intent_add.add_argument("--depends-on", type=int, help="intent that must finish first")
    intent_add.set_defaults(func=cmd_intent)
    intent_list = intent_sub.add_parser("list")
    intent_list.set_defaults(func=cmd_intent)
    intent_status = intent_sub.add_parser("status")
    intent_status.add_argument("id", type=int)
    intent_status.add_argument("status", choices=("open", "running", "done", "blocked", "cancelled"))
    intent_status.set_defaults(func=cmd_intent)

    fact = sub.add_parser("fact")
    fact_sub = fact.add_subparsers(dest="fact_action", required=True)
    fact_add = fact_sub.add_parser("add")
    fact_add.add_argument("--statement", required=True)
    fact_add.add_argument("--intent", type=int)
    fact_add.add_argument("--asset", type=int)
    fact_add.add_argument("--source", default="")
    fact_add.add_argument("--confidence", choices=("low", "medium", "high"), default="medium")
    fact_add.add_argument("--evidence", type=int)
    fact_add.set_defaults(func=cmd_fact)
    fact_sub.add_parser("list").set_defaults(func=cmd_fact)

    finding = sub.add_parser("finding")
    finding_sub = finding.add_subparsers(dest="finding_action", required=True)
    finding_add = finding_sub.add_parser("add")
    finding_add.add_argument("--title", required=True)
    finding_add.add_argument("--class", dest="vuln_class", default="")
    finding_add.add_argument("--severity", choices=tuple(sorted(SEVERITIES)), default="info")
    finding_add.add_argument("--cwe", default="")
    finding_add.add_argument("--affected", default="")
    finding_add.add_argument("--fixed-in", default="")
    finding_add.add_argument("--summary", default="")
    finding_add.set_defaults(func=cmd_finding)
    finding_sub.add_parser("list").set_defaults(func=cmd_finding)
    finding_status = finding_sub.add_parser("status")
    finding_status.add_argument("id", type=int)
    finding_status.add_argument("status", choices=tuple(sorted(FINDING_STATUSES)))
    finding_status.set_defaults(func=cmd_finding)

    evidence = sub.add_parser("evidence")
    evidence_sub = evidence.add_subparsers(dest="evidence_action", required=True)
    evidence_add = evidence_sub.add_parser("add")
    evidence_add.add_argument("--finding", type=int, required=True)
    evidence_add.add_argument("--kind", choices=("git", "http", "file", "command", "traffic"), required=True)
    evidence_add.add_argument("--source", default="")
    evidence_add.add_argument("--file")
    evidence_add.add_argument("--command", default="")
    evidence_add.add_argument("--commit", default="")
    evidence_add.add_argument("--note", default="")
    evidence_add.set_defaults(func=cmd_evidence)
    evidence_verify = evidence_sub.add_parser("verify")
    evidence_verify.add_argument("--finding", type=int)
    evidence_verify.set_defaults(func=cmd_evidence)
    evidence_sub.add_parser("list").set_defaults(func=cmd_evidence)

    traffic = sub.add_parser("traffic")
    traffic_sub = traffic.add_subparsers(dest="traffic_action", required=True)
    traffic_add = traffic_sub.add_parser("add")
    traffic_add.add_argument("--finding", type=int, required=True)
    traffic_add.add_argument("--method", default="GET")
    traffic_add.add_argument("--url", required=True)
    traffic_add.add_argument("--status", type=int)
    traffic_add.add_argument("--request", default="")
    traffic_add.add_argument("--response", default="")
    traffic_add.add_argument("--source", default="")
    traffic_add.set_defaults(func=cmd_traffic)
    traffic_import = traffic_sub.add_parser("import-har")
    traffic_import.add_argument("--finding", type=int, required=True)
    traffic_import.add_argument("--file", required=True)
    traffic_import.set_defaults(func=cmd_traffic)
    traffic_sub.add_parser("list").set_defaults(func=cmd_traffic)

    report = sub.add_parser("report")
    report.add_argument("--out")
    report.set_defaults(func=cmd_report)
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "context":
        args.func(args, None)
        return 0
    if args.command == "phase":
        if args.db:
            db = _db_path(args.db)
        elif args.dir:
            candidate = Path(args.dir).expanduser().resolve() / "ops.db"
            db = candidate
        else:
            db = _db_path(None)
        conn = _connect(db) if db.is_file() else None
        try:
            args.func(args, conn)
        finally:
            if conn is not None:
                conn.close()
        return 0
    conn = _connect(_db_path(args.db))
    try:
        args.func(args, conn)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
