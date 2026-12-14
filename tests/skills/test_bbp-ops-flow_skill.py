"""Contract for the stateful BBP ops-flow ledger."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import snxx_yaml as yaml

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "optional-skills/security/appsec/bbp-ops-flow"
SKILL = MODULE / "SKILL.md"
SCRIPT = MODULE / "scripts/ops_ledger.py"


def _meta() -> tuple[dict, str]:
    text = SKILL.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    end = text.find("\n---", 3)
    meta = yaml.safe_load(text[3:end])
    assert isinstance(meta, dict)
    return meta, text


def _run(db: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(db), *args],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if check:
        assert result.returncode == 0, result.stderr
    return result


def test_frontmatter_and_required_sections():
    meta, text = _meta()
    assert meta["name"] == MODULE.name
    assert len(str(meta["description"])) <= 60
    assert str(meta["description"]).endswith(".")
    for heading in ("## When to Use", "## Prerequisites", "## How to Run",
                    "## Quick Reference", "## Procedure", "## Pitfalls", "## Verification"):
        assert heading in text, f"missing {heading}"


def test_no_machine_local_path():
    _, text = _meta()
    assert "/home/" not in text


def test_ledger_lifecycle_refuses_unproven_confirmation(tmp_path):
    db = tmp_path / "ops.db"
    _run(db, "init", "--name", "test", "--program", "H1", "--authorization", "SOW-1",
         "--scope", "github.com/acme/api")
    _run(db, "scope", "add", "github.com/acme/api")
    _run(db, "asset", "add", "--type", "repo", "--value", "acme/api")
    _run(db, "intent", "add", "--title", "audit auth", "--goal", "find boundary")
    _run(db, "finding", "add", "--title", "missing tenant check", "--class", "authorization",
         "--severity", "high", "--affected", "v1.0", "--fixed-in", "v1.1")
    _run(db, "finding", "add", "--title", "second candidate", "--severity", "low")

    refused = _run(db, "finding", "status", "2", "confirmed", check=False)
    assert refused.returncode != 0
    assert "no evidence" in refused.stderr

    evidence = tmp_path / "git.json"
    evidence.write_text('{"repo":{"commit":"abc"},"file":{"sha256":"def"}}\n', encoding="utf-8")
    _run(db, "evidence", "add", "--finding", "1", "--kind", "git", "--file", str(evidence),
         "--commit", "abc", "--note", "history")
    _run(db, "finding", "status", "1", "confirmed")

    report = tmp_path / "report.md"
    _run(db, "report", "--out", str(report))
    text = report.read_text(encoding="utf-8")
    assert "missing tenant check" in text
    assert "confirmed" in text
    assert "abc" in text
    assert "Evidence" in text

    status = _run(db, "status")
    assert "findings" in status.stdout


def test_init_writes_phase_context_and_phase_transition(tmp_path):
    db = tmp_path / "ops.db"
    case = tmp_path / "case"
    _run(db, "init", "--name", "phase-eng", "--program", "H1",
         "--authorization", "SOW-3", "--scope", "app.example.test",
         "--dir", str(case), "--phase", "enumeration", "--roe", "RoE.md")

    context = (case / "AGENTS.md").read_text(encoding="utf-8")
    assert "phase: enumeration" in context
    assert "app.example.test" in context
    assert "`web-pentest`" in context and "`red-web`" in context
    assert "bbp-source-review" in context

    _run(db, "phase", "validation", "--dir", str(case))
    assert "phase: validation" in (case / "AGENTS.md").read_text(encoding="utf-8")

    refused = _run(db, "phase", "bogus", "--dir", str(case), check=False)
    assert refused.returncode != 0


def test_evidence_chain_detects_tampering(tmp_path):
    db = tmp_path / "ops.db"
    _run(db, "init", "--name", "chain", "--program", "H1", "--authorization", "SOW-5",
         "--scope", "app.example.test")
    _run(db, "finding", "add", "--title", "tamper", "--severity", "medium")
    evidence = tmp_path / "e.txt"
    evidence.write_text("proof\n", encoding="utf-8")
    _run(db, "evidence", "add", "--finding", "1", "--kind", "file", "--file", str(evidence))

    _run(db, "evidence", "verify")
    import sqlite3
    conn = sqlite3.connect(db)
    conn.execute("UPDATE evidence SET sha256 = 'tampered' WHERE id = 1")
    conn.commit()
    conn.close()
    broken = _run(db, "evidence", "verify", check=False)
    assert broken.returncode != 0
    assert "chain broken" in broken.stderr

    report = tmp_path / "report.md"
    refused = _run(db, "report", "--out", str(report), check=False)
    assert refused.returncode != 0
    assert not report.exists()


def test_intent_worker_and_dependency_surface(tmp_path):
    db = tmp_path / "ops.db"
    _run(db, "init", "--name", "coord", "--program", "H1", "--authorization", "SOW-6",
         "--scope", "app.example.test")
    _run(db, "intent", "add", "--title", "recon", "--goal", "map")
    _run(db, "intent", "add", "--title", "authz", "--assigned-worker", "worker-1",
         "--depends-on", "1")
    listed = _run(db, "intent", "list")
    assert "worker-1" in listed.stdout
    assert "authz" in listed.stdout

    missing = _run(db, "intent", "add", "--title", "bad", "--depends-on", "99", check=False)
    assert missing.returncode != 0
    assert "does not exist" in missing.stderr


def test_context_command_writes_without_creating_a_ledger(tmp_path):
    db = tmp_path / "absent.db"
    case = tmp_path / "case"
    _run(db, "context", "--dir", str(case), "--name", "existing-eng",
         "--program", "YWH", "--authorization", "RoE-1",
         "--scope", "bounty.example.test", "--phase", "recon", "--roe", "RoE.md")
    assert "phase: recon" in (case / "AGENTS.md").read_text(encoding="utf-8")
    _run(db, "phase", "enumeration", "--dir", str(case))
    assert "phase: enumeration" in (case / "AGENTS.md").read_text(encoding="utf-8")
    assert not db.exists()


def test_init_refuses_to_clobber_existing_phase_context(tmp_path):
    db = tmp_path / "ops.db"
    case = tmp_path / "case"
    case.mkdir()
    context = case / "AGENTS.md"
    context.write_text("operator-owned context\n", encoding="utf-8")

    refused = _run(db, "init", "--name", "x", "--program", "H1",
                   "--authorization", "SOW-4", "--dir", str(case), check=False)
    assert refused.returncode != 0
    assert "already exists" in refused.stderr
    assert context.read_text(encoding="utf-8") == "operator-owned context\n"


def test_har_import_filters_to_scope(tmp_path):
    db = tmp_path / "ops.db"
    _run(db, "init", "--name", "har", "--program", "H1", "--authorization", "SOW-2",
         "--scope", "github.com")
    _run(db, "finding", "add", "--title", "http finding", "--severity", "medium")
    har = tmp_path / "capture.har"
    har.write_text(json.dumps({"log": {"entries": [
        {"request": {"method": "GET", "url": "https://github.com/acme/api"},
         "response": {"status": 200}},
        {"request": {"method": "GET", "url": "https://out-of-scope.example/x"},
         "response": {"status": 200}},
    ]}}), encoding="utf-8")
    _run(db, "traffic", "import-har", "--finding", "1", "--file", str(har))
    rows = _run(db, "traffic", "list")
    assert "github.com/acme/api" in rows.stdout
    assert "out-of-scope.example" not in rows.stdout
