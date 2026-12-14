"""Contract for the Git-first source-code BBP skill."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import snxx_yaml as yaml

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "optional-skills/security/appsec/bbp-source-review"
SKILL = MODULE / "SKILL.md"
SCRIPT = MODULE / "scripts/git_evidence.py"
LINT = MODULE / "scripts/report_lint.py"
TEMPLATE = MODULE / "templates/bbp-report.md"

REQUIRED_SECTIONS = (
    "## When to Use",
    "## Prerequisites",
    "## How to Run",
    "## Quick Reference",
    "## Procedure",
    "## Pitfalls",
    "## Verification",
)


def _frontmatter() -> tuple[dict, str]:
    text = SKILL.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    end = text.find("\n---", 3)
    assert end > 0
    meta = yaml.safe_load(text[3:end])
    assert isinstance(meta, dict)
    return meta, text


def test_frontmatter_and_description():
    meta, _ = _frontmatter()
    assert meta["name"] == MODULE.name
    assert len(str(meta["description"])) <= 60
    assert str(meta["description"]).endswith(".")
    assert meta["metadata"]["snxx"]["tags"]


def test_required_sections_and_git_gate():
    _, text = _frontmatter()
    for heading in REQUIRED_SECTIONS:
        assert heading in text, f"missing {heading}"
    for token in ("git show", "git blame", "tag --contains", "negative control", "duplicate"):
        assert token in text.lower() or token in text


def test_assets_and_template_exist():
    assert SCRIPT.is_file()
    assert TEMPLATE.is_file()
    for name in ("00-git-history.md", "01-version-and-release.md", "02-report-gate.md",
                 "03-ops-ledger.md", "03-report-style.md"):
        assert (MODULE / "references" / name).is_file()
    assert (MODULE / "scripts" / "report_lint.py").is_file()
    template = TEMPLATE.read_text(encoding="utf-8")
    for field in ("Audited commit:", "Affected versions", "Git history", "Negative control", "Limitations"):
        assert field in template


def _repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    path = repo / "src" / "auth.c"
    path.parent.mkdir()
    path.write_text("int check(void) {\n  return 0;\n}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "initial"], check=True)
    first = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    subprocess.run(["git", "-C", str(repo), "tag", "v1.0.0"], check=True)
    path.write_text("int check(void) {\n  return 1;\n}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "change"], check=True)
    second = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    subprocess.run(["git", "-C", str(repo), "tag", "v1.1.0"], check=True)
    return repo, first, second


def test_git_evidence_collects_commit_content_and_history(tmp_path):
    repo, first, second = _repo(tmp_path)
    out = tmp_path / "evidence.json"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), "--commit", second,
         "--path", "src/auth.c", "--line", "2", "--tag", "v1.0.0", "--out", str(out)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["repo"]["commit"] == second
    assert payload["file"]["sha256"]
    assert payload["file"]["excerpt"]
    assert payload["blame"]["returncode"] == 0
    assert payload["history"]["returncode"] == 0
    assert "v1.1.0" in payload["tags_containing"]
    assert payload["explicit_tags"]["v1.0.0"]["file_sha256"] != payload["file"]["sha256"]
    assert first != second


def test_report_lint_accepts_evidence_first_draft(tmp_path):
    report = tmp_path / "report.md"
    report.write_text(
        "# Finding\n\n## F-1 - tenant check skipped\n\n"
        "Status: proven\n\nEvidence: E1 `git show`, sha256:abc123, chain=deadbeef\n\n"
        "One authenticated request to `/api/items?id=2` returned another tenant's record.\n\n"
        "## Limitations\n\n- Live target not tested.\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(LINT), str(report)], capture_output=True, text=True,
        timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_report_lint_rejects_slop(tmp_path):
    report = tmp_path / "slop.md"
    report.write_text(
        "# Report\n\nIt is important to note that this is a robust finding.\n\n"
        "## F-1 - maybe issue\n\nStatus: probably vulnerable 🥇\n\nNo evidence here.\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(LINT), str(report)], capture_output=True, text=True,
        timeout=30, check=False,
    )
    assert result.returncode != 0
    assert "filler/unsupported phrase" in result.stdout
    assert "hedged status" in result.stdout
    assert "emoji/score theater" in result.stdout
    assert "no evidence pointer" in result.stdout
    assert "Limitations" in result.stdout


def test_git_evidence_rejects_traversal(tmp_path):
    repo, _, _ = _repo(tmp_path)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), "--path", "../secret"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 2
    assert "relative" in result.stderr.lower()
